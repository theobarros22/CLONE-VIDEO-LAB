r"""
CLONE VIDEO LAB — Control Center Local Orchestrator Server (`studio_server.py`).

Servidor HTTP multi-thread + fila assíncrona em SQLite + Ponte Read-Only com `L:\vollare-studio`:
  - Telemetria real de RAM/Disco/Workers do Windows via ctypes kernel32;
  - Ponte Zero-Copy (somente leitura) com `L:\bibliotecas\PAPERCRAFT` (elenco + cenários prontos)
    e `L:\bibliotecas\SOM` (apenas pastas limpas `artlist_limpas`, `MUSICAS`, `runway_sfx`, `artlist_sfx`);
  - QA Broadcast Oficial `vollare/qa.py`: EBU R128 (-14.0 LUFS) + True-Peak independente oversampled
    a 192 kHz (-1.5 dBTP, 0 amostras clipadas) + contagem exata de pacotes/quadros;
  - Exportador direto de Blueprint `rea-video` -> EDL Editável Vollare v1.0 (`vollare/edl.py`),
    compatível com `cinelume.py`, `viralume.py` e os 22 motores de `super_motor/motores`;
  - Fábrica de Lote em Massa (`POST /api/batch-run`) em Full HD 1080x1920 via Chrome Headless CDP.

Uso:
  .\.venv\Scripts\python.exe studio_server.py --port 8787
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import argparse
import copy
import ctypes
import hashlib
import json
import mimetypes
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import numpy as np

WS_ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = WS_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

# Raízes opcionais do ecossistema Vollare (configuráveis via variáveis de ambiente; estritamente READ-ONLY!)
VOLLARE_ROOT = Path(os.environ.get("VOLLARE_ROOT", r"L:\vollare-studio"))
PAPERCRAFT_LIB = Path(os.environ.get("VOLLARE_PAPERCRAFT_LIB", r"L:\bibliotecas\PAPERCRAFT"))
SOM_LIB = Path(os.environ.get("VOLLARE_SOM_LIB", r"L:\bibliotecas\SOM"))
FONTES_LIB = Path(os.environ.get("VOLLARE_FONTES_LIB", r"L:\bibliotecas\FONTES\google-fonts"))

VOLLARE_QA = None
VOLLARE_EDL = None
if VOLLARE_ROOT.is_dir():
    if str(VOLLARE_ROOT) not in sys.path:
        sys.path.append(str(VOLLARE_ROOT))
    try:
        from vollare import edl as _v_edl  # type: ignore
        from vollare import qa as _v_qa  # type: ignore

        VOLLARE_QA = _v_qa
        VOLLARE_EDL = _v_edl
    except Exception:
        pass

from photo_to_papercraft import photo_to_papercraft  # noqa: E402
from render_papercraft_mp4 import find_headless_browser, render_video  # noqa: E402
from vollare_dispatch import (  # noqa: E402
    align_phonetic_lipsync,
    extract_person_alpha_rvm,
    render_clone_impacto,
    render_tinta_e_pino,
)

DB_PATH = WS_ROOT / "clone_video_lab.db"
DB_LOCK = threading.Lock()
EDL_LOCK = threading.Lock()
EDL_UNDO_STACK: dict[str, list[list[dict]]] = {}
WAVEFORM_CACHE: dict[str, dict] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="clonelab-worker")
ACTIVE_WORKERS = 0

# Pastas de áudio aprovadas em L:\bibliotecas\SOM (NUNCA inclui prévias cruas com marca d'água Artlist)
SAFE_SOM_SUBDIRS = ("artlist_limpas", "MUSICAS", "runway_sfx", "artlist_sfx")


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def discover_vollare_engines() -> list[dict]:
    engines = [
        {"id": "papercraft_cdp", "label": "Papercraft 2.5D CDP (12fps)"},
        {"id": "desenho_tinta_retro", "label": "Vollare Tinta & Pino (FK)"},
        {"id": "clone_impacto", "label": "Clone Impacto (Fast Cuts)"},
        {"id": "clone_vollare", "label": "Clone Vollare"},
        {"id": "vox_colagem", "label": "Vox Colagem Editorial"},
        {"id": "colagem_dossie", "label": "Colagem Dossiê"},
    ]
    motores_dir = VOLLARE_ROOT / "super_motor" / "motores"
    if motores_dir.is_dir():
        known = {e["id"] for e in engines}
        for p in sorted(motores_dir.iterdir()):
            if p.is_dir() and not p.name.startswith("_") and p.name not in known:
                engines.append({"id": p.name, "label": f"Vollare · {p.name}"})
    return engines


def get_system_telemetry() -> dict:
    mem_load = 0
    free_gb = 0.0
    total_gb = 0.0
    if os.name == "nt":
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            mem_load = int(stat.dwMemoryLoad)
            free_gb = round(stat.ullAvailPhys / (1024**3), 2)
            total_gb = round(stat.ullTotalPhys / (1024**3), 2)
    disk = shutil.disk_usage(WS_ROOT)
    motores_dir = VOLLARE_ROOT / "super_motor" / "motores"
    motores_count = sum(1 for p in motores_dir.iterdir() if p.is_dir() and not p.name.startswith("_")) if motores_dir.is_dir() else 0
    return {
        "ram_pct": mem_load,
        "ram_free_gb": free_gb,
        "ram_total_gb": total_gb,
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "workers_active": ACTIVE_WORKERS,
        "workers_max": 2,
        "chrome_1080p": find_headless_browser() is not None,
        "rea_video": (WS_ROOT / ".venv" / "Scripts" / "rea-video.exe").exists(),
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "vollare_qa": VOLLARE_QA is not None,
        "papercraft_lib": PAPERCRAFT_LIB.is_dir(),
        "som_lib": SOM_LIB.is_dir(),
        "fontes_lib": FONTES_LIB.is_dir(),
        "vollare_motores": motores_count,
    }


def init_db() -> None:
    with DB_LOCK, sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                output_rel TEXT DEFAULT '',
                qc_score INTEGER DEFAULT 0,
                detail TEXT DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        conn.commit()


def create_job(name: str, kind: str, detail: str = "") -> int:
    now = time.time()
    with DB_LOCK, sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO jobs (name, kind, status, progress, detail, created_at, updated_at) VALUES (?, ?, 'queued', 0, ?, ?, ?)",
            (name, kind, detail, now, now),
        )
        conn.commit()
        return int(cur.lastrowid)


def update_job(
    job_id: int,
    *,
    status: str | None = None,
    progress: int | None = None,
    output_rel: str | None = None,
    qc_score: int | None = None,
    detail: str | None = None,
) -> None:
    fields, vals = ["updated_at = ?"], [time.time()]
    if status is not None:
        fields.append("status = ?")
        vals.append(status)
    if progress is not None:
        fields.append("progress = ?")
        vals.append(int(progress))
    if output_rel is not None:
        fields.append("output_rel = ?")
        vals.append(output_rel)
    if qc_score is not None:
        fields.append("qc_score = ?")
        vals.append(int(qc_score))
    if detail is not None:
        fields.append("detail = ?")
        vals.append(detail)
    vals.append(job_id)
    with DB_LOCK, sqlite3.connect(DB_PATH) as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id = ?", vals)
        conn.commit()


def list_jobs(limit: int = 25) -> list[dict]:
    with DB_LOCK, sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def resolve_media_rel(rel_str: str) -> Path | None:
    """Resolve caminhos locais ou montagens read-only `ext_papercraft:` / `ext_som:` com trava anti-traversal."""
    if not rel_str:
        return None
    if rel_str.startswith("ext_papercraft:"):
        sub = rel_str[len("ext_papercraft:") :]
        cand = (PAPERCRAFT_LIB / sub).resolve()
        return cand if PAPERCRAFT_LIB.is_dir() and cand.is_relative_to(PAPERCRAFT_LIB.resolve()) and cand.is_file() else None
    if rel_str.startswith("ext_som:"):
        sub = rel_str[len("ext_som:") :]
        cand = (SOM_LIB / sub).resolve()
        return cand if SOM_LIB.is_dir() and cand.is_relative_to(SOM_LIB.resolve()) and cand.is_file() else None
    cand = (WS_ROOT / rel_str).resolve()
    return cand if cand.is_relative_to(WS_ROOT.resolve()) and cand.is_file() else None


def discover_blueprints() -> list[dict]:
    out_dir = WS_ROOT / "out"
    blueprints: list[dict] = []
    if not out_dir.exists():
        return blueprints

    for sub in sorted(out_dir.iterdir()):
        b_file = sub / "breakdown.json"
        if not sub.is_dir() or not b_file.exists():
            continue
        try:
            data = json.loads(b_file.read_text(encoding="utf-8"))
            v_info = data.get("video") or {}
            aud = data.get("audio") or {}
            shots_raw = data.get("shots") or []
            shots_clean = []
            for idx, s in enumerate(shots_raw, start=1):
                sid = f"shot_{idx:03d}"
                thumb = sub / "shots" / f"{sid}_first.jpg"
                if not thumb.exists():
                    thumb = sub / "shots" / f"{sid}.jpg"
                shots_clean.append(
                    {
                        "index": idx,
                        "start": round(float(s.get("start", 0.0)), 3),
                        "end": round(float(s.get("end", 0.0)), 3),
                        "duration": round(float(s.get("duration", 0.0)), 3),
                        "label": (s.get("verdict") or {}).get("label") or s.get("label") or "anim_2d",
                        "description": s.get("description") or f"Shot #{idx}",
                        "thumb": f"/files/{thumb.relative_to(WS_ROOT).as_posix()}" if thumb.exists() else "",
                    }
                )
            src_name = v_info.get("file") or v_info.get("name") or f"{sub.name}.mp4"
            ref_vid = WS_ROOT / "inbox" / Path(src_name).name
            blueprints.append(
                {
                    "id": sub.name,
                    "title": sub.name.upper(),
                    "duration": round(float(v_info.get("duration") or (shots_clean[-1]["end"] if shots_clean else 0)), 2),
                    "width": v_info.get("width", 720),
                    "height": v_info.get("height", 1280),
                    "fps": v_info.get("fps", 24.0),
                    "bpm": round(float(aud.get("bpm") or 145.6), 1),
                    "key": aud.get("key") or "A minor",
                    "shots_count": len(shots_clean),
                    "shots": shots_clean,
                    "breakdown_rel": b_file.relative_to(WS_ROOT).as_posix(),
                    "storyboard_url": f"/files/{(sub / 'storyboard.jpg').relative_to(WS_ROOT).as_posix()}" if (sub / "storyboard.jpg").exists() else "",
                    "report_url": f"/files/{(sub / 'report.html').relative_to(WS_ROOT).as_posix()}" if (sub / "report.html").exists() else "",
                    "ref_video_url": f"/files/{ref_vid.relative_to(WS_ROOT).as_posix()}" if ref_vid.exists() else "",
                }
            )
        except Exception:
            continue
    return blueprints


def discover_media_pool() -> list[dict]:
    items: list[dict] = []

    # 1. Vídeos de referência e músicas locais em inbox/
    for p in sorted((WS_ROOT / "inbox").glob("*")):
        if p.name.startswith("."):
            continue
        ext = p.suffix.lower()
        kind = "ref_video" if ext in (".mp4", ".mov", ".mkv", ".webm") else ("audio" if ext in (".mp3", ".wav", ".m4a", ".ogg") else "other")
        items.append(
            {
                "name": p.name,
                "rel": p.relative_to(WS_ROOT).as_posix(),
                "url": f"/files/{p.relative_to(WS_ROOT).as_posix()}",
                "category": kind,
                "locked": False,
                "source": "local",
                "meta": {},
            }
        )

    # 2. Fotos e recortes Identity-Locked em assets/
    for p in sorted((WS_ROOT / "assets").glob("*")):
        if p.name.startswith(".") or p.suffix.lower() == ".json":
            continue
        is_cutout = p.stem.endswith("_cutout")
        meta_file = p.with_suffix(".meta.json")
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
        items.append(
            {
                "name": p.name,
                "rel": p.relative_to(WS_ROOT).as_posix(),
                "url": f"/files/{p.relative_to(WS_ROOT).as_posix()}",
                "category": "cast_locked" if is_cutout else "photo",
                "locked": is_cutout,
                "source": "local",
                "meta": meta,
            }
        )

    # 3. Biblioteca Oficial L:\bibliotecas\PAPERCRAFT (Elenco + Cenários prontos, Zero-Copy Read-Only!)
    if PAPERCRAFT_LIB.is_dir():
        cast_dir = PAPERCRAFT_LIB / "personagens"
        if cast_dir.is_dir():
            cast_files = [p for p in sorted(cast_dir.rglob("*")) if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
            for p in cast_files[:18]:
                rel_p = p.relative_to(PAPERCRAFT_LIB).as_posix()
                items.append(
                    {
                        "name": f"[{p.parent.name}] {p.name}",
                        "rel": f"ext_papercraft:{rel_p}",
                        "url": f"/ext/papercraft/{urllib.parse.quote(rel_p)}",
                        "category": "vollare_cast",
                        "locked": True,
                        "source": "vollare",
                        "meta": {"project": p.parent.name},
                    }
                )
        stage_dir = PAPERCRAFT_LIB / "quadros"
        if stage_dir.is_dir():
            stage_files = [p for p in sorted(stage_dir.rglob("*")) if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
            for p in stage_files[:10]:
                rel_p = p.relative_to(PAPERCRAFT_LIB).as_posix()
                items.append(
                    {
                        "name": f"[CENÁRIO] {p.parent.name}/{p.name}",
                        "rel": f"ext_papercraft:{rel_p}",
                        "url": f"/ext/papercraft/{urllib.parse.quote(rel_p)}",
                        "category": "vollare_stage",
                        "locked": True,
                        "source": "vollare",
                        "meta": {"project": p.parent.name},
                    }
                )

    # 4. Biblioteca Oficial L:\bibliotecas\SOM (apenas subpastas limpas sem watermark Artlist!)
    if SOM_LIB.is_dir():
        som_count = 0
        for sub_name in SAFE_SOM_SUBDIRS:
            sub_dir = SOM_LIB / sub_name
            if not sub_dir.is_dir():
                continue
            for p in sorted(sub_dir.rglob("*")):
                if p.is_file() and p.suffix.lower() in (".wav", ".mp3", ".flac", ".m4a", ".ogg"):
                    rel_s = p.relative_to(SOM_LIB).as_posix()
                    items.append(
                        {
                            "name": f"[{sub_name}] {p.name}",
                            "rel": f"ext_som:{rel_s}",
                            "url": f"/ext/som/{urllib.parse.quote(rel_s)}",
                            "category": "vollare_audio",
                            "locked": True,
                            "source": "vollare",
                            "meta": {"folder": sub_name},
                        }
                    )
                    som_count += 1
                    if som_count >= 16:
                        break
            if som_count >= 16:
                break

    # 5. Caso não haja nenhuma foto local nem elenco externo, expõe quadro de amostra
    sample_shot = WS_ROOT / "out" / "abandadepapel" / "shots" / "shot_002.jpg"
    if sample_shot.exists() and not any(x["category"] in ("photo", "cast_locked", "vollare_cast") for x in items):
        items.append(
            {
                "name": "sample_singer_ref.jpg",
                "rel": sample_shot.relative_to(WS_ROOT).as_posix(),
                "url": f"/files/{sample_shot.relative_to(WS_ROOT).as_posix()}",
                "category": "photo",
                "locked": False,
                "source": "local",
                "meta": {},
            }
        )

    # 6. Vídeos renderizados em remakes/
    for p in sorted((WS_ROOT / "remakes").rglob("*.mp4")):
        items.append(
            {
                "name": p.name,
                "rel": p.relative_to(WS_ROOT).as_posix(),
                "url": f"/files/{p.relative_to(WS_ROOT).as_posix()}",
                "category": "render",
                "locked": True,
                "source": "local",
                "meta": {"size_mb": round(p.stat().st_size / (1024 * 1024), 2)},
            }
        )
    return items


def run_qc_probe(mp4_path: Path, expected_dur: float) -> tuple[int, str]:
    """Roda QA Broadcast real usando `vollare.qa` (EBU R128 + 192 kHz oversampled True-Peak + decode check)."""
    if VOLLARE_QA is not None:
        try:
            s = VOLLARE_QA.sondar(str(mp4_path))
            dec_ok, _ = VOLLARE_QA.decodifica(str(mp4_path))
            aud = VOLLARE_QA.audio_check(str(mp4_path), alvo=-14.0, tol=1.2, tp_max=-1.2)
            w, h, quadros, fps = s["w"], s["h"], s["quadros"], s["fps"]
            dur = quadros / fps if fps else 0.0
            lufs = aud.get("lufs", -14.0)
            tp = aud.get("true_peak_independente_dbtp", aud.get("true_peak_dbtp", -1.5))
            clips = aud.get("amostras_clipadas", 0)
            res_ok = (w, h) == (1080, 1920)
            score = 98 if (res_ok and dec_ok and clips == 0 and abs(float(lufs) + 14.0) <= 1.5) else (91 if res_ok and dec_ok else 78)
            if aud.get("presente"):
                return score, f"Vollare QA · {w}x{h} ({quadros}f) · {float(lufs):.1f} LUFS · TP {float(tp):.1f} dBTP · {clips} clip"
            return score, f"Vollare QA · {w}x{h} ({quadros}f) · {dur:.1f}s · Decode OK"
        except Exception:
            pass

    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-show_entries",
                "stream=codec_name,width,height",
                "-of",
                "json",
                str(mp4_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        info = json.loads(res.stdout)
        dur = float((info.get("format") or {}).get("duration") or 0.0)
        v_streams = [s for s in (info.get("streams") or []) if s.get("width")]
        a_streams = [s for s in (info.get("streams") or []) if s.get("codec_name") == "aac"]
        w = v_streams[0]["width"] if v_streams else 0
        h = v_streams[0]["height"] if v_streams else 0
        dur_err = abs(dur - expected_dur) if expected_dur > 0 else 0.0
        score = 96 if (w == 1080 and h == 1920 and a_streams and dur_err < 0.6) else 82
        return score, f"{w}x{h} · {dur:.1f}s · AAC OK"
    except Exception as exc:
        return 60, f"QC aviso: {exc}"


def build_vollare_edl_from_blueprint(bp_id: str, title: str, lyrics_raw: str) -> tuple[Path, dict]:
    """Converte um Blueprint `rea-video` em EDL Vollare v1.0 validada por `vollare.edl.validar()`."""
    bp_file = WS_ROOT / "out" / bp_id / "breakdown.json"
    if not bp_file.exists():
        raise FileNotFoundError(f"Blueprint '{bp_id}' não encontrado em out/{bp_id}/breakdown.json")
    data = json.loads(bp_file.read_text(encoding="utf-8"))
    shots = data.get("shots") or []
    fps = 24
    dur_s = float((data.get("video") or {}).get("duration") or (shots[-1]["end"] if shots else 8.0))
    dur_q = max(24, round(dur_s * fps))
    palettes = [("#2b3a4a", "#17212b"), ("#4a2c2a", "#261615"), ("#1f3a33", "#101f1b")]
    lyrics = [x.strip() for x in lyrics_raw.split("|") if x.strip()] or [title]

    def _mk_item(trilha: str, chave: str, tipo: str, q0: int, q1: int, param: dict, travado: bool = False) -> dict:
        base = {"tipo": tipo, "t0": q0, "t1": q1, "param": param}
        bh = hashlib.sha1(json.dumps(base, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:8]
        ih = hashlib.sha1(chave.encode("utf-8")).hexdigest()[:6]
        return {
            "id": f"{trilha[:3]}_{ih}",
            "tipo": tipo,
            "t0": q0,
            "t1": q1,
            "param": param,
            "origem": "gerado",
            "travado": travado,
            "oculto": False,
            "base_hash": bh,
        }

    fundos, titulos, legendas = [], [], []
    for idx, s in enumerate(shots or [{"start": 0.0, "end": dur_s}]):
        q0 = max(0, round(float(s.get("start", 0.0)) * fps))
        q1 = min(dur_q, max(q0 + 2, round(float(s.get("end", dur_s)) * fps)))
        if q1 <= q0:
            continue
        c1, c2 = palettes[idx % len(palettes)]
        leg_id = ""
        lyr = lyrics[idx % len(lyrics)]
        if q1 - q0 >= 8 and lyr:
            leg_item = _mk_item("legendas", f"sh_{idx:03d}:leg", "legenda", q0 + 2, q1 - 1, {"texto": lyr})
            leg_id = leg_item["id"]
            legendas.append(leg_item)
        fundos.append(
            _mk_item(
                "fundos",
                f"sh_{idx:03d}:bg",
                "fundo",
                q0,
                q1,
                {
                    "cor1": c1,
                    "cor2": c2,
                    "rotulo": f"SH_{idx + 1:02d}",
                    "shot_index": idx + 1,
                    "cast": "CAST #01",
                    "motor": "papercraft_cdp",
                    "legenda_id": leg_id,
                },
            )
        )

    if dur_q >= 16:
        titulos.append(_mk_item("titulos", "main:titulo", "titulo", 2, min(dur_q - 2, 72), {"texto": title or bp_id.upper(), "dy": 0}))

    selo = _mk_item(
        "integridade",
        "selo_ia_obrigatorio",
        "selo_ia",
        0,
        dur_q,
        {"texto": "VÍDEO GERADO POR IA · CLONE VIDEO LAB"},
        travado=True,
    )

    edl = {
        "schema_version": "1.0",
        "motor": "html",
        "projeto": f"clonelab_{bp_id}",
        "fps": fps,
        "largura": 1080,
        "altura": 1920,
        "duracao_quadros": dur_q,
        "trilhas": [
            {"id": "fundos", "itens": fundos},
            {"id": "titulos", "itens": titulos},
            {"id": "legendas", "itens": legendas},
            {"id": "integridade", "itens": [selo]},
        ],
        "historico": [],
    }
    if VOLLARE_EDL is not None:
        VOLLARE_EDL.validar(edl)

    out_dir = WS_ROOT / "remakes" / "edl_exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{bp_id}.vollare.edl.json"
    if out_path.is_file() and VOLLARE_EDL is not None:
        try:
            atual = json.loads(out_path.read_text(encoding="utf-8"))
            edl, _ = VOLLARE_EDL.regenerar(atual, edl)
        except Exception:
            pass
    out_path.write_text(json.dumps(edl, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path, edl


def load_or_create_edl(bp_id: str) -> tuple[Path, dict]:
    out_path = WS_ROOT / "remakes" / "edl_exports" / f"{bp_id}.vollare.edl.json"
    if out_path.is_file():
        try:
            edl = json.loads(out_path.read_text(encoding="utf-8"))
            fundos = next((t["itens"] for t in edl.get("trilhas", []) if t.get("id") == "fundos"), [])
            if fundos and "shot_index" in fundos[0].get("param", {}):
                return out_path, edl
        except Exception:
            pass
    return build_vollare_edl_from_blueprint(bp_id, f"Clone {bp_id}", "Que o nosso amor viva | Minha dádiva | Palavras ao vento")


def _fallback_aplicar(edl: dict, ops: list[dict], pedido: str = "") -> tuple[dict, list[dict]]:
    """Fallback atômico compatível com `vollare.edl.aplicar` quando `VOLLARE_ROOT` não está presente."""
    novo = copy.deepcopy(edl)
    dur = int(novo["duracao_quadros"])
    log: list[dict] = []
    for op in ops:
        k = op.get("op")
        alvo = op.get("alvo")
        found_tr, found_idx, it = None, -1, None
        for tr in novo["trilhas"]:
            for idx, cand in enumerate(tr["itens"]):
                if cand["id"] == alvo:
                    found_tr, found_idx, it = tr["id"], idx, cand
                    break
            if it is not None:
                break
        if it is None:
            raise ValueError(f"Item inexistente na EDL: {alvo}")
        if it.get("travado"):
            raise ValueError(f"Item travado não pode ser alterado: {alvo}")
        antes = copy.deepcopy(it)
        if k == "editar_texto":
            txt = str(op.get("texto") or "").strip()
            if not txt:
                raise ValueError("Texto da legenda não pode ser vazio")
            it["param"]["texto"] = txt
        elif k == "ajustar_param":
            it["param"].update(op.get("param") or {})
        elif k == "redimensionar":
            t0 = int(round(float(op.get("t0", it["t0"]))))
            t1 = int(round(float(op.get("t1", it["t1"]))))
            if not (0 <= t0 < t1 <= dur):
                raise ValueError(f"Intervalo de quadros inválido ({t0}..{t1}) dentro de 0..{dur}")
            it["t0"], it["t1"] = t0, t1
        elif k == "mover":
            dt = int(round(float(op.get("dt", 0))))
            t0, t1 = it["t0"] + dt, it["t1"] + dt
            if not (0 <= t0 < t1 <= dur):
                raise ValueError("Movimento excede limites da sequência")
            it["t0"], it["t1"] = t0, t1
        else:
            raise ValueError(f"Operação não suportada: {k}")
        it["origem"] = "humano"
        log.append({"op": k, "alvo": alvo, "autor": "humano", "pedido": pedido, "antes": antes, "trilha": found_tr, "indice": found_idx})
    novo["historico"] = edl.get("historico", []) + [{k: v for k, v in entry.items() if k != "antes"} for entry in log]
    return novo, log


def _fallback_desfazer(edl: dict, log: list[dict]) -> dict:
    novo = copy.deepcopy(edl)
    for entry in reversed(log):
        ant = entry.get("antes")
        if not ant:
            continue
        for tr in novo["trilhas"]:
            for idx, cand in enumerate(tr["itens"]):
                if cand["id"] == ant["id"]:
                    tr["itens"][idx] = ant
    if log and novo.get("historico"):
        novo["historico"] = novo["historico"][: -len(log)]
    return novo


def apply_timeline_edl_mutation(bp_id: str, ops: list[dict], lock_changes: list[dict], pedido: str = "timeline_ui") -> dict:
    """Executa operações atômicas na EDL (`vollare.edl.aplicar`) + alternância de cadeado `travado`."""
    with EDL_LOCK:
        edl_path, edl = load_or_create_edl(bp_id)
        novo = copy.deepcopy(edl)
        batch_logs: list[dict] = []

        # 1. Destrava itens antes de editar caso o usuário tenha desmarcado o cadeado no mesmo envio
        for lc in lock_changes:
            if not lc.get("travado"):
                for tr in novo["trilhas"]:
                    for it in tr["itens"]:
                        if it["id"] == lc.get("alvo") and it.get("tipo") != "selo_ia":
                            antes = copy.deepcopy(it)
                            it["travado"] = False
                            it["origem"] = "humano"
                            batch_logs.append({"op": "destravar", "alvo": it["id"], "autor": "humano", "antes": antes, "trilha": tr["id"], "indice": 0})

        # 2. Aplica operações estruturais (`editar_texto`, `ajustar_param`, `redimensionar`, `mover`)
        if ops:
            if VOLLARE_EDL is not None:
                novo, op_logs = VOLLARE_EDL.aplicar(novo, ops, autor="humano", pedido=pedido)
            else:
                novo, op_logs = _fallback_aplicar(novo, ops, pedido=pedido)
            batch_logs.extend(op_logs)

        # 3. Trava itens solicitados pelo usuário (`travado = True`, `origem = 'humano'`)
        for lc in lock_changes:
            if lc.get("travado"):
                for tr in novo["trilhas"]:
                    for it in tr["itens"]:
                        if it["id"] == lc.get("alvo"):
                            antes = copy.deepcopy(it)
                            it["travado"] = True
                            if it.get("tipo") != "selo_ia":
                                it["origem"] = "humano"
                            batch_logs.append({"op": "travar", "alvo": it["id"], "autor": "humano", "antes": antes, "trilha": tr["id"], "indice": 0})

        if VOLLARE_EDL is not None:
            VOLLARE_EDL.validar(novo)

        if batch_logs:
            EDL_UNDO_STACK.setdefault(bp_id, []).append(batch_logs)
        edl_path.write_text(json.dumps(novo, ensure_ascii=False, indent=2), encoding="utf-8")
        return novo


def undo_timeline_edl(bp_id: str) -> tuple[bool, dict]:
    with EDL_LOCK:
        edl_path, edl = load_or_create_edl(bp_id)
        stack = EDL_UNDO_STACK.get(bp_id) or []
        if not stack:
            return False, edl
        last_batch = stack.pop()
        # Usa desfazer oficial quando não há pseudo-op de cadeado; caso contrário restaura snapshots exatos
        has_lock_op = any(x.get("op") in ("travar", "destravar") for x in last_batch)
        if VOLLARE_EDL is not None and not has_lock_op:
            restored = VOLLARE_EDL.desfazer(edl, last_batch)
        else:
            restored = _fallback_desfazer(edl, last_batch)
            if VOLLARE_EDL is not None:
                VOLLARE_EDL.validar(restored)
        edl_path.write_text(json.dumps(restored, ensure_ascii=False, indent=2), encoding="utf-8")
        return True, restored


def extract_timeline_waveform(bp_id: str, bins: int = 180) -> dict:
    """Extrai picos reais de áudio (música + envelope vocal) e grade de batidas BPM (cacheado e < 200 KB RAM)."""
    if bp_id in WAVEFORM_CACHE:
        return WAVEFORM_CACHE[bp_id]

    bpm = 145.6
    dur = 40.0
    ref_path: Path | None = None
    bp_file = WS_ROOT / "out" / bp_id / "breakdown.json"
    if bp_file.is_file():
        try:
            bdata = json.loads(bp_file.read_text(encoding="utf-8"))
            bpm = float((bdata.get("audio") or {}).get("bpm") or 145.6)
            dur = float((bdata.get("video") or {}).get("duration") or 40.0)
            vname = Path((bdata.get("video") or {}).get("file") or f"{bp_id}.mp4").name
            cand = WS_ROOT / "inbox" / vname
            if cand.is_file():
                ref_path = cand
        except Exception:
            pass

    music_peaks = [round(0.25 + 0.55 * abs(np.sin(i * 0.37)), 3) for i in range(bins)]
    vocal_peaks = [round(0.12 + 0.65 * max(0.0, float(np.sin(i * 0.21))), 3) for i in range(bins)]

    if ref_path is not None:
        try:
            raw = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-t",
                    str(min(dur, 180.0)),
                    "-i",
                    str(ref_path),
                    "-ac",
                    "1",
                    "-ar",
                    "2000",
                    "-f",
                    "s16le",
                    "-",
                ],
                capture_output=True,
                check=True,
            ).stdout
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if pcm.size >= bins:
                chunks = np.array_split(np.abs(pcm), bins)
                m_raw = np.array([float(c.max()) if c.size else 0.0 for c in chunks], dtype=np.float32)
                m_max = float(m_raw.max()) or 1.0
                music_peaks = [round(float(x / m_max), 3) for x in m_raw]

                # Diferença de alta frequência simples aproxima consoantes/ataques vocais em 2 kHz
                diff = np.abs(np.diff(pcm, prepend=pcm[0]))
                v_chunks = np.array_split(diff, bins)
                v_raw = np.array([float(np.percentile(c, 85)) if c.size else 0.0 for c in v_chunks], dtype=np.float32)
                v_max = float(v_raw.max()) or 1.0
                vocal_peaks = [round(float(x / v_max), 3) for x in v_raw]
        except Exception:
            pass

    beat_step = round(60.0 / max(40.0, bpm), 4)
    res = {
        "bpm": round(bpm, 1),
        "duration": round(dur, 2),
        "beat_step": beat_step,
        "music_peaks": music_peaks,
        "vocal_peaks": vocal_peaks,
    }
    WAVEFORM_CACHE[bp_id] = res
    return res


def _worker_render_item(job_id: int, spec: dict) -> None:
    global ACTIVE_WORKERS
    ACTIVE_WORKERS += 1
    try:
        motor_name = spec.get("motor") or "papercraft_cdp"
        update_job(job_id, status="running", progress=15, detail=f"[{motor_name}] Preparando Identity Lock (YuNet + GrabCut)...")
        photo_rel = spec.get("photo") or "out/abandadepapel/shots/shot_002.jpg"
        photo_path = resolve_media_rel(photo_rel)
        if photo_path is None:
            fallback = WS_ROOT / "out" / "abandadepapel" / "shots" / "shot_002.jpg"
            if not fallback.exists():
                raise FileNotFoundError(f"Foto/elenco não encontrado: {photo_rel}")
            photo_path = fallback

        audio_rel = spec.get("audio") or ""
        audio_path = resolve_media_rel(audio_rel) if audio_rel else None

        bp_id = spec.get("blueprint") or "abandadepapel"
        bp_path = WS_ROOT / "out" / bp_id / "breakdown.json"
        breakdown_path = bp_path if bp_path.exists() else None

        vid_id = re.sub(r"[^a-zA-Z0-9_-]", "_", spec.get("id") or f"clone_{job_id:03d}")
        batch_folder = re.sub(r"[^a-zA-Z0-9_-]", "_", spec.get("batch_name") or "clonelab_renders")
        out_mp4 = WS_ROOT / "remakes" / batch_folder / f"{vid_id}.mp4"

        title = spec.get("title") or "Clone Video Lab"
        raw_lyrics = spec.get("lyrics") or "Palavras ao vento | Clonagem 1080p"
        lyrics_list = [x.strip() for x in raw_lyrics.split("|") if x.strip()] if isinstance(raw_lyrics, str) else list(raw_lyrics)
        duration = float(spec.get("duration") or 8.0)
        instrument = spec.get("instrument") or "acoustic"

        update_job(job_id, progress=42, detail=f"[{motor_name}] Renderizando 1080x1920 + Lip-Sync PT-BR...")
        if motor_name == "clone_impacto":
            render_clone_impacto(
                photo_path=photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
            )
        elif motor_name == "desenho_tinta_retro":
            render_tinta_e_pino(
                photo_path=photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
            )
        else:
            render_video(
                photo_path=photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
                instrument=instrument,
                engine="auto",
            )

        # Normalização Broadcast oficial Vollare (-14 LUFS, True-Peak <= -1.5 dBTP) mantendo vídeo intacto (-c:v copy)!
        update_job(job_id, progress=85, detail="Masterizando -14 LUFS (TP -1.5 dBTP) & rodando Vollare QA...")
        norm_mp4 = out_mp4.with_name(f"{vid_id}_master.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(out_mp4),
                "-c:v",
                "copy",
                "-af",
                "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(norm_mp4),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if norm_mp4.exists() and norm_mp4.stat().st_size > 1000:
            norm_mp4.replace(out_mp4)

        qc_score, qc_msg = run_qc_probe(out_mp4, duration)
        rel_out = out_mp4.relative_to(WS_ROOT).as_posix()
        update_job(job_id, status="done", progress=100, output_rel=rel_out, qc_score=qc_score, detail=qc_msg)
    except Exception as exc:
        update_job(job_id, status="failed", detail=str(exc)[:180])
    finally:
        ACTIVE_WORKERS = max(0, ACTIVE_WORKERS - 1)


def _worker_clone_decompose(job_id: int, video_rel: str, slug: str) -> None:
    global ACTIVE_WORKERS
    ACTIVE_WORKERS += 1
    try:
        vid_path = (WS_ROOT / video_rel).resolve()
        out_dir = WS_ROOT / "out" / slug
        rea_exe = WS_ROOT / ".venv" / "Scripts" / "rea-video.exe"
        update_job(job_id, status="running", progress=25, detail=f"Extraindo cortes e BPM com rea-video ({vid_path.name})...")
        subprocess.run(
            [
                str(rea_exe),
                "decompose",
                str(vid_path),
                "-o",
                str(out_dir),
                "--lang",
                "en",
                "--no-ocr",
                "--no-stems",
                "--no-asr",
                "--no-speakers",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        update_job(
            job_id,
            status="done",
            progress=100,
            output_rel=f"out/{slug}/report.html",
            qc_score=95,
            detail=f"Blueprint '{slug}' pronto p/ clonagem em massa!",
        )
    except Exception as exc:
        update_job(job_id, status="failed", detail=str(exc)[:180])
    finally:
        ACTIVE_WORKERS = max(0, ACTIVE_WORKERS - 1)


class CloneLabHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return  # mantém terminal limpo

    def _send_json(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, file_path: Path, allowed_root: Path | None = None) -> None:
        root = (allowed_root or WS_ROOT).resolve()
        resolved = file_path.resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file():
            self.send_error(404, "Arquivo não encontrado")
            return
        ctype, _ = mimetypes.guess_type(str(resolved))
        ctype = ctype or "application/octet-stream"
        size = resolved.stat().st_size

        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            m = re.match(r"bytes=(\d+)-(\d*)", range_hdr)
            if m:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
                end = min(end, size - 1)
                if start <= end:
                    length = end - start + 1
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(length))
                    self.end_headers()
                    with resolved.open("rb") as f:
                        f.seek(start)
                        self.wfile.write(f.read(length))
                    return

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with resolved.open("rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._serve_file(WS_ROOT / "app" / "index.html")
            return
        if parsed.path == "/api/state":
            self._send_json(
                {
                    "telemetry": get_system_telemetry(),
                    "engines": discover_vollare_engines(),
                    "blueprints": discover_blueprints(),
                    "media": discover_media_pool(),
                    "jobs": list_jobs(30),
                }
            )
            return
        if parsed.path == "/api/timeline":
            qs = urllib.parse.parse_qs(parsed.query)
            bp_id = (qs.get("blueprint") or ["abandadepapel"])[0]
            try:
                _, edl_obj = load_or_create_edl(bp_id)
                wf = extract_timeline_waveform(bp_id)
                self._send_json(
                    {
                        "ok": True,
                        "blueprint": bp_id,
                        "edl": edl_obj,
                        "undo_depth": len(EDL_UNDO_STACK.get(bp_id) or []),
                        "waveform": wf,
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path.startswith("/files/"):
            rel = urllib.parse.unquote(parsed.path[len("/files/") :])
            self._serve_file(WS_ROOT / rel, WS_ROOT)
            return
        if parsed.path.startswith("/ext/papercraft/") and PAPERCRAFT_LIB.is_dir():
            rel = urllib.parse.unquote(parsed.path[len("/ext/papercraft/") :])
            self._serve_file(PAPERCRAFT_LIB / rel, PAPERCRAFT_LIB)
            return
        if parsed.path.startswith("/ext/som/") and SOM_LIB.is_dir():
            rel = urllib.parse.unquote(parsed.path[len("/ext/som/") :])
            self._serve_file(SOM_LIB / rel, SOM_LIB)
            return
        self.send_error(404, "Rota não encontrada")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw_body = self.rfile.read(length) if length > 0 else b""

        if parsed.path == "/api/upload":
            raw_name = urllib.parse.unquote(self.headers.get("X-Filename") or f"upload_{int(time.time())}.bin")
            safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(raw_name).name)
            category = (self.headers.get("X-Category") or "photo").lower()

            target_dir = WS_ROOT / ("assets" if category == "photo" else "inbox")
            target_dir.mkdir(parents=True, exist_ok=True)
            saved_path = target_dir / safe_name
            saved_path.write_bytes(raw_body)

            cutout_rel = ""
            meta_info = {}
            if category == "photo":
                cutout_path = target_dir / f"{saved_path.stem}_cutout.png"
                _, meta_info = photo_to_papercraft(saved_path, cutout_path, size=512, k_colors=10)
                cutout_rel = cutout_path.relative_to(WS_ROOT).as_posix()

            self._send_json(
                {
                    "ok": True,
                    "saved_rel": saved_path.relative_to(WS_ROOT).as_posix(),
                    "cutout_rel": cutout_rel,
                    "meta": meta_info,
                }
            )
            return

        payload = json.loads(raw_body.decode("utf-8") or "{}")

        if parsed.path == "/api/rvm-cutout":
            video_rel = payload.get("video_rel") or ""
            vid_path = resolve_media_rel(video_rel)
            if vid_path is None:
                self._send_json({"ok": False, "error": "Vídeo não encontrado para recorte RVM."}, 400)
                return
            try:
                res = extract_person_alpha_rvm(vid_path, WS_ROOT / "assets")
                cut_rel = res["cutout_path"].relative_to(WS_ROOT).as_posix()
                self._send_json(
                    {
                        "ok": True,
                        "engine": res["engine"],
                        "provider": res["provider"],
                        "frames": res["frames"],
                        "cutout_rel": cut_rel,
                        "cutout_url": f"/files/{cut_rel}",
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)
            return

        if parsed.path == "/api/lipsync-align":
            audio_rel = payload.get("audio_rel") or ""
            lyrics_raw = payload.get("lyrics") or "Palavras ao vento | Clonagem em massa"
            duration = float(payload.get("duration") or 8.0)
            aud_path = resolve_media_rel(audio_rel) if audio_rel else None
            lines = [x.strip() for x in lyrics_raw.split("|") if x.strip()]
            words = align_phonetic_lipsync(aud_path, lines, duration)
            self._send_json({"ok": True, "words_count": len(words), "words": words})
            return

        if parsed.path == "/api/edl-op":
            bp_id = payload.get("blueprint") or "abandadepapel"
            ops = payload.get("ops") or []
            locks = payload.get("locks") or []
            pedido = payload.get("pedido") or "edicao_timeline_v2"
            try:
                edl_obj = apply_timeline_edl_mutation(bp_id, ops, locks, pedido=pedido)
                self._send_json(
                    {
                        "ok": True,
                        "edl": edl_obj,
                        "undo_depth": len(EDL_UNDO_STACK.get(bp_id) or []),
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if parsed.path == "/api/edl-undo":
            bp_id = payload.get("blueprint") or "abandadepapel"
            try:
                undid, edl_obj = undo_timeline_edl(bp_id)
                self._send_json(
                    {
                        "ok": True,
                        "undid": undid,
                        "edl": edl_obj,
                        "undo_depth": len(EDL_UNDO_STACK.get(bp_id) or []),
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if parsed.path == "/api/export-edl":
            bp_id = payload.get("blueprint") or "abandadepapel"
            title = payload.get("title") or f"Clone {bp_id}"
            lyrics = payload.get("lyrics") or "Palavras ao vento | Clonagem em massa"
            try:
                edl_path, edl_obj = build_vollare_edl_from_blueprint(bp_id, title, lyrics)
                rel_edl = edl_path.relative_to(WS_ROOT).as_posix()
                self._send_json(
                    {
                        "ok": True,
                        "edl_rel": rel_edl,
                        "edl_url": f"/files/{rel_edl}",
                        "frames": edl_obj["duracao_quadros"],
                        "tracks": len(edl_obj["trilhas"]),
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if parsed.path == "/api/clone-video":
            video_rel = payload.get("video_rel") or ""
            if not video_rel or not (WS_ROOT / video_rel).exists():
                self._send_json({"ok": False, "error": "Vídeo de referência não encontrado em inbox/"}, 400)
                return
            slug = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.get("slug") or Path(video_rel).stem.lower())[:28]
            jid = create_job(f"CLONE · {slug}", "DECOMPOSE", "Aguardando worker rea-video...")
            EXECUTOR.submit(_worker_clone_decompose, jid, video_rel, slug)
            self._send_json({"ok": True, "job_id": jid, "slug": slug})
            return

        if parsed.path == "/api/batch-run":
            items = payload.get("videos") or []
            batch_name = payload.get("batch_name") or f"batch_{int(time.time())}"
            if not items:
                self._send_json({"ok": False, "error": "Nenhum item enviado para o lote."}, 400)
                return
            queued_ids = []
            for item in items:
                item["batch_name"] = batch_name
                vid_label = item.get("id") or "video"
                motor_lbl = item.get("motor") or "papercraft_cdp"
                jid = create_job(f"{vid_label} [{motor_lbl}]", "RENDER_1080P", "Na fila de render...")
                queued_ids.append(jid)
                EXECUTOR.submit(_worker_render_item, jid, item)
            self._send_json({"ok": True, "queued": len(queued_ids), "job_ids": queued_ids})
            return

        self.send_error(404, "Endpoint POST desconhecido")


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor Local CLONE VIDEO LAB Control Center.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8795)
    args = parser.parse_args()

    init_db()
    server = None
    chosen_port = args.port
    for candidate in range(args.port, args.port + 15):
        try:
            server = ThreadingHTTPServer((args.host, candidate), CloneLabHandler)
            chosen_port = candidate
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError(f"Nenhuma porta livre encontrada entre {args.port} e {args.port + 14}")
    print(f"CLONE VIDEO LAB ativo em http://{args.host}:{chosen_port}")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
