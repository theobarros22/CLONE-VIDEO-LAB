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
import tempfile
import threading
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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

from animate_approved_papercraft import render_animated_music_video  # noqa: E402
from animate_angra_9x16 import render_angra_video_9x16  # noqa: E402
from animate_marionette_9x16 import render_marionette_video_9x16  # noqa: E402
from animate_raul_9x16 import render_raul_video_9x16  # noqa: E402
from animate_secos_9x16 import render_secos_video_9x16  # noqa: E402
from auto_performance import analyze_samples, decode_audio, phonetic_cues, separate_vocals  # noqa: E402
from frame_sheet import frame_csv_to_performance_cues, lyrics_to_phonetic_visemes, timeline_to_frame_csv  # noqa: E402
from timeline_export import timeline_to_breakdown, timeline_to_srt  # noqa: E402
from photo_to_papercraft import photo_to_papercraft  # noqa: E402
from render_papercraft_mp4 import find_headless_browser, render_video  # noqa: E402
from render_popup_book_3d import render_popup_book_video  # noqa: E402
from vollare_dispatch import (  # noqa: E402
    align_phonetic_lipsync,
    extract_person_alpha_rvm,
    render_clone_impacto,
    render_foto_real_papercraft,
    render_tinta_e_pino,
)

DB_PATH = WS_ROOT / "clone_video_lab.db"
DB_LOCK = threading.Lock()
EDL_LOCK = threading.Lock()
EDL_UNDO_STACK: dict[str, list[list[dict]]] = {}
WAVEFORM_CACHE: dict[str, dict] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="clonelab-worker")
ACTIVE_WORKERS = 0

SUPPORTED_SINGERS = ("john", "paul", "george", "ringo", "ney", "joao", "gerson", "raul", "andre", "kiko", "rafael", "luis", "marco")


def render_banda_vertical(photo: Path | None, audio: Path, output: Path, duration: float, timeline: dict | None) -> Path:
    master = WS_ROOT / "docs" / "gallery" / "07_frame_mestre_vertical_9x16_beatles.jpg"
    if photo is not None and photo.resolve() != master.resolve():
        raise ValueError("Este rig requer o frame mestre vertical 9:16 aprovado; selecione o frame padrão.")
    return render_marionette_video_9x16(master_9x16=master, audio_path=audio, output_mp4=output, duration=duration, show_banners=False, timeline=timeline)


def validate_paper_engine(motor: str) -> None:
    if motor == "foto_real_papercraft":
        raise ValueError("Use um Frame Mestre aprovado em papel; o modo de boca sobre foto foi retirado do fluxo principal.")


def valid_impact_target(param: dict) -> bool:
    target = param.get("personagem")
    if target in (None, "todos"):
        return True
    instrument = param.get("instrumento")
    if instrument == "caixa":
        return target in {"ringo", "marco"}
    if instrument == "cordas":
        return target in {"paul", "george", "john", "joao", "gerson", "raul", "kiko", "rafael", "luis"}
    return target in {"paul", "george", "john", "ney", "joao", "gerson", "raul", "andre", "kiko", "rafael", "luis"}


def validate_targeted_motion(motor: str, timeline: dict | None) -> None:
    cues = [item for track in (timeline or {}).get("trilhas", []) if track.get("id") == "performance"
            for item in track.get("itens", []) if not item.get("oculto")]
    targeted = any(item.get("tipo") == "impacto" and item.get("param", {}).get("personagem") not in (None, "todos") for item in cues)
    impact_rig = motor == "clone_impacto" and any(item.get("tipo") == "visema" for item in cues)
    if targeted and motor not in ("marionete_9x16", "banda_de_papel_2_etapas", "secos_marionete_9x16", "angra_marionete_9x16", "raul_marionete_9x16") and not impact_rig:
        raise ValueError("Este motor não suporta movimento por personagem; escolha Banda de Papel ou Marionete.")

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
        {"id": "marionete_9x16", "label": "Padrão Ouro 9:16 Marionete FK + Papermorph (Beatles)"},
        {"id": "banda_de_papel_2_etapas", "label": "Banda de Papel · 2 etapas"},
        {"id": "angra_marionete_9x16", "label": "Padrão Ouro 9:16 Marionete FK + Papermorph (Angra 1993)"},
        {"id": "secos_marionete_9x16", "label": "Padrão Ouro 9:16 Marionete FK + Papermorph (Secos & Molhados 1973)"},
        {"id": "raul_marionete_9x16", "label": "Padrão Ouro 9:16 Marionete FK + Papermorph (Raul Seixas 1980)"},
        {"id": "livro_popup_3d", "label": "Livro Pop-Up 3D Multi-Plano (Dobradura 90° + Bokeh)"},
        {"id": "papercraft_cdp", "label": "Palco Banda Completa 2.5D (4 Músicos)"},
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
            if p.is_dir() and not p.name.startswith("_") and p.name not in known and p.name != "foto_real_papercraft":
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
    with DB_LOCK, closing(sqlite3.connect(DB_PATH)) as conn, conn:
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


def create_job(name: str, kind: str, detail: str = "") -> int:
    now = time.time()
    with DB_LOCK, closing(sqlite3.connect(DB_PATH)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO jobs (name, kind, status, progress, detail, created_at, updated_at) VALUES (?, ?, 'queued', 0, ?, ?, ?)",
            (name, kind, detail, now, now),
        )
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
    with DB_LOCK, closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id = ?", vals)


def list_jobs(limit: int = 25) -> list[dict]:
    with DB_LOCK, closing(sqlite3.connect(DB_PATH)) as conn:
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

    # 5. Sem fallback de frame de vídeo como foto (evita colar plano aberto como cabeça!)

    # 6. Vídeos renderizados em remakes/ (ignora pastas internas _thumbs e _smoke)
    for p in sorted((WS_ROOT / "remakes").rglob("*.mp4")):
        if any(part.startswith("_") for part in p.relative_to(WS_ROOT).parts):
            continue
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


def ensure_video_thumb(vid_path: Path) -> tuple[str, dict]:
    """Gera e cacheia miniatura JPG nítida (360px) + duração/resolução para qualquer vídeo."""
    thumbs_dir = WS_ROOT / "remakes" / "_thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    stat = vid_path.stat()
    key = hashlib.sha1(f"{vid_path.resolve()}:{int(stat.st_mtime)}:{stat.st_size}".encode("utf-8")).hexdigest()[:14]
    jpg_path = thumbs_dir / f"{key}.jpg"
    meta_path = thumbs_dir / f"{key}.json"

    meta = {"duration": 0.0, "width": 0, "height": 0}
    if meta_path.is_file() and jpg_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            rel_jpg = jpg_path.relative_to(WS_ROOT).as_posix()
            return f"/files/{rel_jpg}", meta
        except Exception:
            pass

    try:
        pr = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "format=duration:stream=width,height",
                "-of",
                "json",
                str(vid_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        info = json.loads(pr.stdout or "{}")
        dur = float((info.get("format") or {}).get("duration") or 0.0)
        st0 = ((info.get("streams") or [{}])[0]) if info.get("streams") else {}
        meta = {"duration": round(dur, 1), "width": int(st0.get("width") or 0), "height": int(st0.get("height") or 0)}
    except Exception:
        pass

    seek_t = min(1.0, max(0.0, meta["duration"] * 0.2)) if meta["duration"] > 0.3 else 0.0
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{seek_t:.2f}",
            "-i",
            str(vid_path),
            "-vf",
            "scale=360:-2",
            "-frames:v",
            "1",
            "-q:v",
            "4",
            str(jpg_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    rel_jpg = jpg_path.relative_to(WS_ROOT).as_posix() if jpg_path.is_file() else ""
    return (f"/files/{rel_jpg}" if rel_jpg else ""), meta


def discover_source_videos(blueprints: list[dict] | None = None) -> list[dict]:
    """Lista todos os vídeos de entrada em `inbox/` prontos para clonar, com thumbnail real grande."""
    bps = blueprints if blueprints is not None else discover_blueprints()
    bp_by_video: dict[str, dict] = {}
    for b in bps:
        if b.get("ref_video_url"):
            bp_by_video[Path(b["ref_video_url"]).name] = b
        bp_by_video[b["id"]] = b

    inbox_dir = WS_ROOT / "inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    out: list[dict] = []
    for p in sorted(inbox_dir.iterdir(), key=lambda x: x.stat().st_mtime if x.is_file() else 0, reverse=True):
        if not p.is_file() or p.name.startswith(".") or p.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm"):
            continue
        thumb_url, vmeta = ensure_video_thumb(p)
        slug_guess = re.sub(r"[^a-zA-Z0-9_-]", "_", p.stem.lower())[:28]
        matched_bp = bp_by_video.get(p.name) or next((b for b in bps if b["id"] in p.stem.lower()), None)
        rel = p.relative_to(WS_ROOT).as_posix()
        out.append(
            {
                "name": p.name,
                "rel": rel,
                "url": f"/files/{rel}?v={int(p.stat().st_mtime)}",
                "thumb_url": thumb_url or (matched_bp["storyboard_url"] if matched_bp else ""),
                "duration": vmeta["duration"] or (matched_bp["duration"] if matched_bp else 0.0),
                "width": vmeta["width"],
                "height": vmeta["height"],
                "has_blueprint": matched_bp is not None,
                "blueprint_id": matched_bp["id"] if matched_bp else slug_guess,
                "shots_count": matched_bp["shots_count"] if matched_bp else 0,
                "bpm": matched_bp["bpm"] if matched_bp else 0.0,
            }
        )
    return out


def discover_cloned_videos(blueprints: list[dict] | None = None) -> list[dict]:
    """Lista todos os vídeos já clonados em `remakes/` com miniatura real e ficha `.clone.json` para reedição."""
    bps = blueprints if blueprints is not None else discover_blueprints()
    default_bp = bps[0]["id"] if bps else "abandadepapel"
    default_ref_rel = ""
    if bps and bps[0].get("ref_video_url"):
        default_ref_rel = bps[0]["ref_video_url"].replace("/files/", "")

    remakes_dir = WS_ROOT / "remakes"
    remakes_dir.mkdir(parents=True, exist_ok=True)
    mp4s = [
        p
        for p in remakes_dir.rglob("*.mp4")
        if not any(part.startswith("_") for part in p.relative_to(WS_ROOT).parts) and not p.stem.endswith("_master")
    ]
    mp4s.sort(key=lambda x: x.stat().st_mtime, reverse=True)

    clones: list[dict] = []
    for p in mp4s:
        rel = p.relative_to(WS_ROOT).as_posix()
        mtime = int(p.stat().st_mtime)
        thumb_url, vmeta = ensure_video_thumb(p)
        sidecar = p.with_suffix(".clone.json")
        cfg: dict = {}
        if sidecar.is_file():
            try:
                cfg = json.loads(sidecar.read_text(encoding="utf-8"))
            except Exception:
                cfg = {}

        bp_id = cfg.get("blueprint") or default_bp
        src_rel = cfg.get("source_video_rel") or default_ref_rel
        clones.append(
            {
                "id": cfg.get("id") or p.stem,
                "name": p.name,
                "title": cfg.get("title") or p.stem.replace("_", " ").title(),
                "rel": rel,
                "url": f"/files/{rel}?v={mtime}",
                "thumb_url": f"{thumb_url}?v={mtime}" if thumb_url else "",
                "source_video_rel": src_rel,
                "source_video_url": f"/files/{src_rel}" if src_rel and (WS_ROOT / src_rel).is_file() else "",
                "blueprint": bp_id,
                "motor": cfg.get("motor") or "papercraft_cdp",
                "photo": cfg.get("photo") or "",
                "audio": cfg.get("audio") or src_rel,
                "lyrics": cfg.get("lyrics") or "Que o nosso amor viva | Minha dádiva | Palavras ao vento",
                "instrument": cfg.get("instrument") or "acoustic",
                "watermark_text": cfg.get("watermark_text") or "",
                "watermark_pos": cfg.get("watermark_pos") or "off",
                "duration": vmeta["duration"] or float(cfg.get("duration") or 8.0),
                "width": vmeta["width"] or 1080,
                "height": vmeta["height"] or 1920,
                "qc_score": int(cfg.get("qc_score") or 96),
                "qc_detail": cfg.get("qc_detail") or f"{vmeta['width'] or 1080}x{vmeta['height'] or 1920} · {vmeta['duration']}s",
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "updated_at": mtime,
            }
        )
    return clones


def apply_watermark_overlay(mp4_path: Path, text: str, pos: str = "bottom-right") -> None:
    """Grava marca d'água nítida via PNG RGBA transparente + FFmpeg overlay (independe de libfreetype)."""
    clean_txt = (text or "").strip()
    if not clean_txt or pos == "off" or not mp4_path.is_file():
        return
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(mp4_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    streams = (json.loads(pr.stdout or "{}").get("streams")) or [{}]
    vw = int(streams[0].get("width") or 1080)
    vh = int(streams[0].get("height") or 1920)

    ov = Image.new("RGBA", (vw, vh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    fsize = max(24, int(vw * 0.034))
    font = ImageFont.load_default()
    for fc in (
        FONTES_LIB / "Rubik-Bold.ttf",
        FONTES_LIB / "ArchivoBlack-Regular.ttf",
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ):
        if fc.is_file():
            try:
                font = ImageFont.truetype(str(fc), size=fsize)
                break
            except Exception:
                continue

    bbox = dr.textbbox((0, 0), clean_txt, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 20, 12
    margin = int(vw * 0.045)

    if pos == "top-right":
        bx0, by0 = vw - tw - pad_x * 2 - margin, margin
    elif pos == "top-left":
        bx0, by0 = margin, margin
    elif pos == "bottom-left":
        bx0, by0 = margin, vh - th - pad_y * 2 - int(vh * 0.06)
    elif pos == "center":
        bx0, by0 = (vw - tw - pad_x * 2) // 2, (vh - th - pad_y * 2) // 2
    else:  # bottom-right
        bx0, by0 = vw - tw - pad_x * 2 - margin, vh - th - pad_y * 2 - int(vh * 0.06)

    bg_alpha = 95 if pos == "center" else 155
    txt_alpha = 165 if pos == "center" else 235
    dr.rounded_rectangle((bx0, by0, bx0 + tw + pad_x * 2, by0 + th + pad_y * 2), radius=12, fill=(8, 12, 18, bg_alpha))
    dr.text((bx0 + pad_x, by0 + pad_y - 2), clean_txt, fill=(255, 255, 255, txt_alpha), font=font)

    ov_png = mp4_path.with_name(f"_{mp4_path.stem}_wm.png")
    wm_mp4 = mp4_path.with_name(f"_{mp4_path.stem}_wm_out.mp4")
    ov.save(ov_png)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(mp4_path),
                "-i",
                str(ov_png),
                "-filter_complex",
                "[0:v][1:v]overlay=0:0[v]",
                "-map",
                "[v]",
                "-map",
                "0:a?",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "copy",
                str(wm_mp4),
            ],
            check=True,
        )
        if wm_mp4.is_file() and wm_mp4.stat().st_size > 1000:
            wm_mp4.replace(mp4_path)
    finally:
        if ov_png.exists():
            ov_png.unlink()
        if wm_mp4.exists():
            wm_mp4.unlink()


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
        if k == "adicionar_cue":
            track = next((t for t in novo["trilhas"] if t.get("id") == "performance"), None)
            if track is None:
                track = {"id": "performance", "itens": []}
                novo["trilhas"].append(track)
            t0, t1 = op.get("t0"), op.get("t1")
            param = op.get("param") or {}
            kind = op.get("tipo")
            if type(t0) is not int or type(t1) is not int or not (0 <= t0 < t1 <= dur):
                raise ValueError("Intervalo do cue inválido.")
            if kind == "visema":
                if param.get("cantor") not in SUPPORTED_SINGERS or param.get("visema") not in ("X", "A", "B", "C", "D", "E", "F"):
                    raise ValueError("Cantor ou visema inválido.")
            elif kind == "impacto":
                if param.get("instrumento") not in ("bumbo", "caixa", "cordas") or not isinstance(param.get("intensidade"), (int, float)) or not 0 <= param["intensidade"] <= 1:
                    raise ValueError("Instrumento ou intensidade inválido.")
                if not valid_impact_target(param):
                    raise ValueError("Instrumento e personagem não possuem articulação compatível.")
            else:
                raise ValueError("Tipo de cue inválido.")
            cue = {"id": f'cue_{uuid.uuid4().hex[:16]}', "tipo": kind, "t0": t0, "t1": t1, "param": {**param, "manual": True}, "origem": "humano", "travado": False, "oculto": False}
            track["itens"].append(cue)
            log.append({"op": k, "alvo": cue["id"], "autor": "humano", "pedido": pedido, "antes": None, "trilha": "performance", "indice": len(track["itens"]) - 1})
            continue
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
        if k == "remover_cue" and found_tr == "performance":
            next(tr for tr in novo["trilhas"] if tr["id"] == found_tr)["itens"].pop(found_idx)
        elif k == "editar_texto":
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
        if found_tr == "performance" and k != "remover_cue":
            param = it.get("param") or {}
            if it.get("tipo") == "visema" and (param.get("cantor") not in SUPPORTED_SINGERS or param.get("visema") not in ("X", "A", "B", "C", "D", "E", "F")):
                raise ValueError("Cantor ou visema inválido.")
            if it.get("tipo") == "impacto" and (param.get("instrumento") not in ("bumbo", "caixa", "cordas") or not isinstance(param.get("intensidade"), (int, float)) or not 0 <= param["intensidade"] <= 1):
                raise ValueError("Instrumento ou intensidade inválido.")
            if it.get("tipo") == "impacto" and not valid_impact_target(param):
                raise ValueError("Instrumento e personagem não possuem articulação compatível.")
            it["param"]["manual"] = True
        it["origem"] = "humano"
        log.append({"op": k, "alvo": alvo, "autor": "humano", "pedido": pedido, "antes": antes, "trilha": found_tr, "indice": found_idx})
    novo["historico"] = edl.get("historico", []) + [{k: v for k, v in entry.items() if k != "antes"} for entry in log]
    return novo, log


def _fallback_desfazer(edl: dict, log: list[dict]) -> dict:
    novo = copy.deepcopy(edl)
    for entry in reversed(log):
        if entry.get("op") == "substituir_performance":
            novo["trilhas"] = [tr for tr in novo["trilhas"] if tr["id"] != "performance"]
            if entry["antes"] is not None:
                novo["trilhas"].append(entry["antes"])
            continue
        ant = entry.get("antes")
        if entry.get("op") == "adicionar_cue":
            for tr in novo["trilhas"]:
                tr["itens"] = [item for item in tr["itens"] if item["id"] != entry["alvo"]]
            continue
        if entry.get("op") == "remover_cue" and ant:
            track = next(tr for tr in novo["trilhas"] if tr["id"] == entry["trilha"])
            track["itens"].insert(entry["indice"], ant)
            continue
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
            if VOLLARE_EDL is not None and not any(t.get("id") == "performance" for t in novo["trilhas"]) and all(op.get("op") not in ("adicionar_cue", "remover_cue") for op in ops):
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

        if VOLLARE_EDL is not None and not any(t.get("id") == "performance" for t in novo["trilhas"]):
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
        has_lock_op = any(x.get("op") in ("travar", "destravar", "adicionar_cue", "remover_cue", "substituir_performance") for x in last_batch)
        if VOLLARE_EDL is not None and not has_lock_op and not any(t.get("id") == "performance" for t in edl["trilhas"]):
            restored = VOLLARE_EDL.desfazer(edl, last_batch)
        else:
            restored = _fallback_desfazer(edl, last_batch)
            if VOLLARE_EDL is not None and not any(t.get("id") == "performance" for t in restored["trilhas"]):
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
    timeline_dir = None
    render_dir = None
    try:
        motor_name = spec.get("motor") or "papercraft_cdp"
        validate_paper_engine(motor_name)
        validate_targeted_motion(motor_name, spec.get("timeline"))
        src_video_rel = spec.get("source_video_rel") or ""
        bp_id = spec.get("blueprint") or ""

        # Se veio direto da caixa "Vídeos a Clonar" sem Blueprint pronto, extrai o plano automaticamente!
        if src_video_rel and not bp_id:
            bp_id = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(src_video_rel).stem.lower())[:28]
        bp_id = bp_id or "abandadepapel"
        bp_path = WS_ROOT / "out" / bp_id / "breakdown.json"

        if not bp_path.exists() and src_video_rel and (WS_ROOT / src_video_rel).is_file():
            rea_exe = WS_ROOT / ".venv" / "Scripts" / "rea-video.exe"
            if rea_exe.is_file():
                update_job(job_id, status="running", progress=10, detail=f"Extraindo plano de cortes de {Path(src_video_rel).name}...")
                subprocess.run(
                    [
                        str(rea_exe),
                        "decompose",
                        str((WS_ROOT / src_video_rel).resolve()),
                        "-o",
                        str(WS_ROOT / "out" / bp_id),
                        "--lang",
                        "en",
                        "--no-ocr",
                        "--no-stems",
                        "--no-asr",
                        "--no-speakers",
                    ],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

        breakdown_path = bp_path if bp_path.exists() else None
        timeline_srt = None
        if spec.get("timeline"):
            timeline_dir = tempfile.TemporaryDirectory(prefix="clonelab-timeline-")
            breakdown_path = Path(timeline_dir.name) / "breakdown.json"
            breakdown_path.write_text(json.dumps(timeline_to_breakdown(spec["timeline"])), encoding="utf-8")
            timeline_srt = Path(timeline_dir.name) / "captions.srt"
            timeline_srt.write_text(timeline_to_srt(spec["timeline"]), encoding="utf-8")

        update_job(job_id, status="running", progress=22, detail=f"[{motor_name}] Sincronizando Lip-Sync + Elenco...")
        photo_rel = (spec.get("photo") or "").strip()
        photo_path = resolve_media_rel(photo_rel) if photo_rel else None

        # Para motores que exigem imagem (foto_real_papercraft, clone_impacto, tinta_e_pino), extrai quadro limpo se photo_path for None
        scene_photo_path = photo_path
        if scene_photo_path is None and motor_name == "clone_impacto" and any(
            item.get("tipo") == "visema" and not item.get("oculto")
            for track in (spec.get("timeline") or {}).get("trilhas", []) if track.get("id") == "performance"
            for item in track.get("itens", [])
        ):
            scene_photo_path = WS_ROOT / "docs" / "gallery" / "07_frame_mestre_vertical_9x16_beatles.jpg"
        if scene_photo_path is None and motor_name in ("foto_real_papercraft", "clone_impacto", "desenho_tinta_retro"):
            fallback = WS_ROOT / "out" / bp_id / "shots" / "shot_002.jpg"
            if not fallback.exists() and src_video_rel and (WS_ROOT / src_video_rel).is_file():
                auto_shot = WS_ROOT / "assets" / f"_{bp_id}_auto_frame.jpg"
                auto_shot.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", "0.8", "-i", str(WS_ROOT / src_video_rel), "-frames:v", "1", str(auto_shot)],
                    check=False,
                )
                fallback = auto_shot
            if not fallback.exists():
                raise FileNotFoundError("Envie uma foto real (+ FOTO REAL) para usar este motor.")
            scene_photo_path = fallback

        audio_rel = spec.get("audio") or src_video_rel or ""
        audio_path = resolve_media_rel(audio_rel) if audio_rel else None

        vid_id = re.sub(r"[^a-zA-Z0-9_-]", "_", spec.get("id") or f"clone_{job_id:03d}")
        target_rel = spec.get("target_output_rel") or ""
        if target_rel:
            cand_out = (WS_ROOT / target_rel).resolve()
            if cand_out.is_relative_to((WS_ROOT / "remakes").resolve()):
                out_mp4 = cand_out.with_name(f"{cand_out.stem}_job{job_id}{cand_out.suffix}")
            else:
                out_mp4 = WS_ROOT / "remakes" / "clonelab_renders" / f"{vid_id}.mp4"
        else:
            batch_folder = re.sub(r"[^a-zA-Z0-9_-]", "_", spec.get("batch_name") or "clonelab_renders")
            out_mp4 = WS_ROOT / "remakes" / batch_folder / f"{vid_id}_job{job_id}.mp4"

        final_mp4 = out_mp4
        final_mp4.parent.mkdir(parents=True, exist_ok=True)
        staging_root = WS_ROOT / "remakes" / "_jobs"
        staging_root.mkdir(parents=True, exist_ok=True)
        render_dir = tempfile.TemporaryDirectory(prefix=f"job{job_id}-", dir=staging_root)
        out_mp4 = Path(render_dir.name) / final_mp4.name

        title = spec.get("title") or vid_id.replace("_", " ").title()
        raw_lyrics = spec.get("lyrics") or "Palavras ao vento | Clonagem 1080p"
        lyrics_list = [x.strip() for x in raw_lyrics.split("|") if x.strip()] if isinstance(raw_lyrics, str) else list(raw_lyrics)
        lyrics_joined = " | ".join(lyrics_list)
        duration = float(spec.get("duration") or 8.0)
        instrument = spec.get("instrument") or "acoustic"
        wm_text = str(spec.get("watermark_text") or "").strip()
        wm_pos = str(spec.get("watermark_pos") or "off").strip()

        if bp_path.exists() and not spec.get("timeline"):
            try:
                build_vollare_edl_from_blueprint(bp_id, title, lyrics_joined)
            except Exception:
                pass

        update_job(job_id, progress=48, detail=f"[{motor_name}] Renderizando 1080p c/ Lip-Sync na música...")
        if motor_name == "livro_popup_3d":
            render_popup_book_video(
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
            )
        elif motor_name == "raul_marionete_9x16":
            default_raul = WS_ROOT / "assets" / "frames_aprovacao" / "raul_9x16_banda_de_papel_master.jpg"
            alt_raul = WS_ROOT / "docs" / "gallery" / "26_frame_mestre_vertical_9x16_raul.jpg"
            valid_raul = {p.resolve() for p in (default_raul, alt_raul) if p.is_file()}
            if photo_rel and (scene_photo_path is None or scene_photo_path.resolve() not in valid_raul):
                raise ValueError("O rig Raul Seixas 1980 requer o frame mestre 9:16 aprovado.")
            master_9x16 = scene_photo_path or (default_raul if default_raul.is_file() else alt_raul)
            aud_in = audio_path or (WS_ROOT / "inbox" / "raul_seixas_aluga_se.m4a")
            badge_p = WS_ROOT / "assets" / "frames_aprovacao" / "raul_badge_1980.jpg"
            render_raul_video_9x16(
                master_path=master_9x16,
                audio_path=aud_in,
                output_mp4=out_mp4,
                badge_path=badge_p if badge_p.is_file() else None,
                duration_limit=duration,
                timeline=spec.get("timeline"),
            )
        elif motor_name == "secos_marionete_9x16":
            default_secos = WS_ROOT / "assets" / "frames_aprovacao" / "secos_9x16_banda_de_papel_master.jpg"
            alt_secos = WS_ROOT / "docs" / "gallery" / "20_frame_mestre_vertical_9x16_secos.jpg"
            valid_secos = {p.resolve() for p in (default_secos, alt_secos) if p.is_file()}
            if photo_rel and (scene_photo_path is None or scene_photo_path.resolve() not in valid_secos):
                raise ValueError("O rig Secos & Molhados requer o frame mestre 9:16 aprovado.")
            master_9x16 = scene_photo_path or (default_secos if default_secos.is_file() else alt_secos)
            aud_in = audio_path or (WS_ROOT / "inbox" / "secos_e_molhados_sangue_latino.mp4")
            badge_p = WS_ROOT / "assets" / "frames_aprovacao" / "secos_badge_1973.jpg"
            render_secos_video_9x16(
                master_path=master_9x16,
                audio_path=aud_in,
                output_mp4=out_mp4,
                badge_path=badge_p if badge_p.is_file() else None,
                duration_limit=duration,
                timeline=spec.get("timeline"),
            )
        elif motor_name == "angra_marionete_9x16":
            default_angra = WS_ROOT / "assets" / "frames_aprovacao" / "angra_9x16_banda_de_papel_master.jpg"
            alt_angra = WS_ROOT / "docs" / "gallery" / "11_frame_mestre_vertical_9x16_angra.jpg"
            valid_angra = {p.resolve() for p in (default_angra, alt_angra) if p.is_file()}
            if photo_rel and (scene_photo_path is None or scene_photo_path.resolve() not in valid_angra):
                raise ValueError("O rig Angra 1993 requer o frame mestre 9:16 aprovado.")
            master_9x16 = scene_photo_path or (default_angra if default_angra.is_file() else alt_angra)
            aud_in = audio_path or (WS_ROOT / "inbox" / "angra_wuthering_heights_1993.mp4")
            cover_p = WS_ROOT / "assets" / "frames_aprovacao" / "angels_cry_cover.jpg"
            render_angra_video_9x16(
                master_path=master_9x16,
                audio_path=aud_in,
                output_mp4=out_mp4,
                cover_path=cover_p if cover_p.is_file() else None,
                duration_limit=duration,
            )
        elif motor_name == "marionete_9x16":
            master_9x16 = WS_ROOT / "docs" / "gallery" / "07_frame_mestre_vertical_9x16_beatles.jpg"
            if photo_rel and (scene_photo_path is None or scene_photo_path.resolve() != master_9x16.resolve()):
                raise ValueError("O rig de demonstração requer o frame mestre 9:16 aprovado. Selecione o frame padrão.")
            aud_in = audio_path or (WS_ROOT / "inbox" / "beatles_dont_let_me_down.m4a")
            badge_p = WS_ROOT / "docs" / "gallery" / "01_foto_real_entrada_beatles.jpg"
            render_marionette_video_9x16(
                master_9x16=master_9x16,
                audio_path=aud_in,
                output_mp4=out_mp4,
                real_photo_badge=badge_p if badge_p.is_file() else None,
                duration=duration,
                timeline=spec.get("timeline"),
            )
        elif motor_name == "banda_de_papel_2_etapas":
            aud_in = audio_path or (WS_ROOT / "inbox" / "beatles_dont_let_me_down.m4a")
            render_banda_vertical(scene_photo_path, aud_in, out_mp4, duration, spec.get("timeline"))
        elif motor_name == "foto_real_papercraft":
            assert scene_photo_path is not None
            render_foto_real_papercraft(
                photo_path=scene_photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
                timeline=spec.get("timeline"),
            )
        elif motor_name == "clone_impacto":
            assert scene_photo_path is not None
            render_clone_impacto(
                photo_path=scene_photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
                timeline=spec.get("timeline"),
            )
        elif motor_name == "desenho_tinta_retro":
            assert scene_photo_path is not None
            render_tinta_e_pino(
                photo_path=scene_photo_path,
                output_mp4=out_mp4,
                audio_path=audio_path,
                duration=duration,
                title=title,
                lyrics=lyrics_list,
                breakdown_path=breakdown_path,
                timeline=spec.get("timeline"),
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
                srt_path=timeline_srt,
                engine="auto",
                timeline=spec.get("timeline"),
            )

        if wm_text and wm_pos != "off":
            update_job(job_id, progress=76, detail=f"Aplicando marca d'água '{wm_text}' ({wm_pos})...")
            apply_watermark_overlay(out_mp4, wm_text, wm_pos)

        update_job(job_id, progress=88, detail="Masterizando -14 LUFS (TP -1.5 dBTP) & rodando Vollare QA...")
        norm_mp4 = out_mp4.with_name(f"{out_mp4.stem}_master.mp4")
        normalize_result = None
        if motor_name not in ("marionete_9x16", "secos_marionete_9x16", "angra_marionete_9x16", "raul_marionete_9x16"):
            normalize_result = subprocess.run(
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
        if normalize_result is not None and normalize_result.returncode == 0 and norm_mp4.exists() and norm_mp4.stat().st_size > 1000:
            norm_mp4.replace(out_mp4)

        qc_score, qc_msg = run_qc_probe(out_mp4, duration)
        rel_out = final_mp4.relative_to(WS_ROOT).as_posix()

        clone_manifest = {
            "id": out_mp4.stem,
            "title": title,
            "source_video_rel": src_video_rel,
            "blueprint": bp_id,
            "motor": motor_name,
            "photo": photo_rel,
            "audio": audio_rel,
            "lyrics": lyrics_joined,
            "instrument": instrument,
            "watermark_text": wm_text,
            "watermark_pos": wm_pos,
            "duration": duration,
            "qc_score": qc_score,
            "qc_detail": qc_msg,
            "updated_at": int(time.time()),
        }
        out_mp4.with_suffix(".clone.json").write_text(json.dumps(clone_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        out_mp4.with_suffix(".clone.json").replace(final_mp4.with_suffix(".clone.json"))
        out_mp4.replace(final_mp4)
        ensure_video_thumb(final_mp4)

        update_job(job_id, status="done", progress=100, output_rel=rel_out, qc_score=qc_score, detail=qc_msg)
    except Exception as exc:
        update_job(job_id, status="failed", detail=str(exc)[:180])
    finally:
        if render_dir is not None:
            render_dir.cleanup()
        if timeline_dir is not None:
            timeline_dir.cleanup()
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
            bps = discover_blueprints()
            self._send_json(
                {
                    "telemetry": get_system_telemetry(),
                    "engines": discover_vollare_engines(),
                    "blueprints": bps,
                    "source_videos": discover_source_videos(bps),
                    "cloned_videos": discover_cloned_videos(bps),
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
        if parsed.path == "/api/frame-sheet":
            qs = urllib.parse.parse_qs(parsed.query)
            bp_id = (qs.get("blueprint") or ["abandadepapel"])[0]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", bp_id):
                self._send_json({"ok": False, "error": "Blueprint inválido."}, 400)
                return
            try:
                _, edl_obj = load_or_create_edl(bp_id)
                csv_body = timeline_to_frame_csv(edl_obj).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{bp_id}_quadros.csv"')
                self.send_header("Content-Length", str(len(csv_body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(csv_body)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path.startswith("/files/"):
            rel = urllib.parse.unquote(parsed.path[len("/files/") :])
            media = Path(rel)
            scopes = {
                "assets": {".png", ".jpg", ".jpeg", ".webp", ".mkv"},
                "inbox": {".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".ogg"},
                "remakes": {".mp4", ".jpg", ".png", ".json"},
                "out": {".jpg", ".png", ".html"},
            }
            if len(media.parts) < 2 or media.suffix.lower() not in scopes.get(media.parts[0], set()):
                self.send_error(404)
                return
            if media.parts[0] == "remakes" and any(part.startswith("_") for part in media.parts[1:-1] if part != "_thumbs"):
                self.send_error(404)
                return
            if media.suffix.lower() == ".json" and not media.name.endswith(".vollare.edl.json"):
                self.send_error(404)
                return
            scope = WS_ROOT / media.parts[0]
            self._serve_file(scope.joinpath(*media.parts[1:]), scope)
            return
        if parsed.path.startswith("/ext/papercraft/") and PAPERCRAFT_LIB.is_dir():
            rel = urllib.parse.unquote(parsed.path[len("/ext/papercraft/") :])
            self._serve_file(PAPERCRAFT_LIB / rel, PAPERCRAFT_LIB)
            return
        if parsed.path.startswith("/ext/som/") and SOM_LIB.is_dir():
            rel = urllib.parse.unquote(parsed.path[len("/ext/som/") :])
            media = Path(rel)
            if len(media.parts) < 2 or media.parts[0] not in SAFE_SOM_SUBDIRS or media.suffix.lower() not in {".wav", ".mp3", ".flac", ".m4a", ".ogg"}:
                self.send_error(404)
                return
            scope = SOM_LIB / media.parts[0]
            self._serve_file(scope.joinpath(*media.parts[1:]), scope)
            return
        self.send_error(404, "Rota não encontrada")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        expected_origin = f"http://127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != expected_origin.removeprefix("http://") or self.headers.get("Origin") != expected_origin:
            self.send_error(403)
            return
        category = (self.headers.get("X-Category") or "photo").lower()
        if parsed.path == "/api/upload" and category not in {"photo", "audio", "video"}:
            self.send_error(400)
            return
        declared = self.headers.get_all("Content-Length") or []
        if len(declared) != 1 or not re.fullmatch(r"[0-9]{1,10}", declared[0]) or self.headers.get("Transfer-Encoding"):
            self.send_error(400)
            return
        length = int(declared[0])
        maximum = (32 * 1024 * 1024 if category == "photo" else 512 * 1024 * 1024) if parsed.path == "/api/upload" else 256 * 1024
        if length > maximum:
            self.send_error(413)
            return
        if parsed.path == "/api/upload":
            filename = urllib.parse.unquote(self.headers.get("X-Filename") or "")
            media_types = {
                "photo": {".png", ".jpg", ".jpeg", ".webp"},
                "audio": {".mp3", ".wav", ".m4a", ".ogg"},
                "video": {".mp4", ".mov", ".mkv", ".webm"},
            }
            if Path(filename).suffix.lower() not in media_types[category]:
                self.send_error(415)
                return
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
                if meta_info.get("valid_head") and cutout_path.is_file():
                    cutout_rel = cutout_path.relative_to(WS_ROOT).as_posix()
                else:
                    cutout_rel = saved_path.relative_to(WS_ROOT).as_posix()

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

        if parsed.path == "/api/analyze-performance":
            bp_id = payload.get("blueprint") or ""
            if not isinstance(bp_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", bp_id):
                self._send_json({"ok": False, "error": "Blueprint inválido."}, 400)
                return
            audio = resolve_media_rel(payload.get("audio") or "")
            voice_rel = payload.get("vocals") or ""
            voice = resolve_media_rel(voice_rel) if voice_rel else None
            singer = payload.get("singer") or "john"
            if singer not in SUPPORTED_SINGERS:
                self._send_json({"ok": False, "error": "Cantor inválido."}, 400)
                return
            if audio is None or (voice_rel and voice is None):
                self._send_json({"ok": False, "error": "Áudio ou faixa vocal não encontrado."}, 400)
                return
            try:
                with EDL_LOCK:
                    _, original = load_or_create_edl(bp_id)
                    signature = hashlib.sha256(json.dumps(original, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
                fps = int(original.get("fps", 24))
                if fps < 1 or fps > 120:
                    raise ValueError("Duração ou FPS inválido.")
                duration = min(180.0, original["duracao_quadros"] / fps)
                if duration <= 0:
                    raise ValueError("Duração ou FPS inválido.")
                samples = decode_audio(audio, duration)
                with tempfile.TemporaryDirectory(prefix="clonelab-stems-") as stem_dir:
                    separate = bool(payload.get("separate", False))
                    use_lyrics = bool(payload.get("lyrics_phonetics", False))
                    voice_path = separate_vocals(audio, duration, Path(stem_dir)) if separate and voice is None else voice
                    vocal_cues = phonetic_cues(voice_path, duration, fps, singer) if voice_path else None
                    if vocal_cues is None and use_lyrics:
                        caps = next((t.get("itens", []) for t in original.get("trilhas", []) if t.get("id") == "legendas"), [])
                        vocal_cues = lyrics_to_phonetic_visemes(caps, fps, singer, int(original["duracao_quadros"]))
                    vocal_samples = decode_audio(voice_path, duration) if voice_path and vocal_cues is None else None
                    generated = analyze_samples(samples, 16000, fps, singer, vocal_samples)
                    if vocal_cues is not None:
                        generated.extend(vocal_cues)
                with EDL_LOCK:
                    path, current = load_or_create_edl(bp_id)
                    current_signature = hashlib.sha256(json.dumps(current, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
                    if current_signature != signature:
                        self._send_json({"ok": False, "error": "A timeline mudou durante a análise. Refaça a análise."}, 409)
                        return
                    track = next((t for t in current["trilhas"] if t.get("id") == "performance"), None)
                    before = copy.deepcopy(track)
                    if track is None:
                        track = {"id": "performance", "itens": []}
                        current["trilhas"].append(track)
                    preserved = [item for item in track["itens"] if item.get("travado") or item.get("param", {}).get("manual", True)]
                    for cue in generated:
                        if cue["t0"] >= current["duracao_quadros"]:
                            continue
                        cue["t1"] = min(cue["t1"], current["duracao_quadros"])
                        key = "cantor" if cue["tipo"] == "visema" else "instrumento"
                        if any(item.get("tipo") == cue["tipo"] and item.get("param", {}).get(key) == cue["param"].get(key)
                               and item["t0"] < cue["t1"] and cue["t0"] < item["t1"] for item in preserved):
                            continue
                        track_item = {**cue, "id": f'cue_{uuid.uuid4().hex[:16]}', "origem": "gerado", "travado": False, "oculto": False}
                        preserved.append(track_item)
                    track["itens"] = sorted(preserved, key=lambda item: (item["t0"], item["t1"]))
                    current.setdefault("historico", []).append({"op": "substituir_performance", "autor": "automatico"})
                    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
                        temp_path = Path(temp.name)
                        json.dump(current, temp, ensure_ascii=False, indent=2)
                    try:
                        temp_path.replace(path)
                    finally:
                        temp_path.unlink(missing_ok=True)
                    EDL_UNDO_STACK.setdefault(bp_id, []).append([{"op": "substituir_performance", "antes": before}])
                mode_lbl = (
                    "fonetica_letra"
                    if (use_lyrics and not voice_path and vocal_cues is not None)
                    else ("rhubarb_fonetico" if vocal_cues is not None else ("energia_vocal" if voice_path else "sem_faixa_vocal"))
                )
                self._send_json({"ok": True, "edl": current, "undo_depth": len(EDL_UNDO_STACK[bp_id]),
                                 "generated": len(generated), "vocal_mode": mode_lbl})
            except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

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

        if parsed.path == "/api/frame-sheet":
            bp_id = payload.get("blueprint") or "abandadepapel"
            csv_text = payload.get("csv") or ""
            if not isinstance(bp_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", bp_id):
                self._send_json({"ok": False, "error": "Blueprint inválido."}, 400)
                return
            try:
                imported_cues = frame_csv_to_performance_cues(str(csv_text))
                with EDL_LOCK:
                    path, current = load_or_create_edl(bp_id)
                    dur = int(current.get("duracao_quadros") or 0)
                    for cue in imported_cues:
                        if cue["t0"] < 0 or cue["t1"] > dur or cue["t0"] >= cue["t1"]:
                            raise ValueError("Intervalo da planilha fora da duração da timeline.")
                        if cue["tipo"] == "visema" and cue["param"]["cantor"] not in SUPPORTED_SINGERS:
                            raise ValueError("Cantor inválido na planilha.")
                        if cue["tipo"] == "impacto" and not valid_impact_target(cue["param"]):
                            raise ValueError("Alvo de movimento incompatível na planilha.")
                    track = next((t for t in current["trilhas"] if t.get("id") == "performance"), None)
                    before = copy.deepcopy(track)
                    if track is None:
                        track = {"id": "performance", "itens": []}
                        current["trilhas"].append(track)
                    locked = [item for item in track["itens"] if item.get("travado")]
                    rebuilt = list(locked)
                    for cue in imported_cues:
                        rebuilt.append(
                            {
                                **cue,
                                "id": f"cue_{uuid.uuid4().hex[:16]}",
                                "origem": "humano",
                                "travado": False,
                                "oculto": False,
                            }
                        )
                    track["itens"] = sorted(rebuilt, key=lambda item: (item["t0"], item["t1"]))
                    current.setdefault("historico", []).append({"op": "substituir_performance", "autor": "planilha_csv"})
                    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
                    EDL_UNDO_STACK.setdefault(bp_id, []).append([{"op": "substituir_performance", "antes": before}])
                self._send_json({"ok": True, "edl": current, "imported": len(imported_cues), "undo_depth": len(EDL_UNDO_STACK[bp_id])})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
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

        if parsed.path == "/api/clone-inbox":
            req_rels = payload.get("video_rels") or []
            src_all = discover_source_videos()
            targets = [v for v in src_all if (not req_rels or v["rel"] in req_rels)]
            if not targets:
                self._send_json({"ok": False, "error": "Nenhum vídeo encontrado em Vídeos a Clonar (inbox/)."}, 400)
                return
            motor = payload.get("motor") or "papercraft_cdp"
            photo = (payload.get("photo") or "").strip()
            wm_text = payload.get("watermark_text") or ""
            wm_pos = payload.get("watermark_pos") or "off"
            lyrics = payload.get("lyrics") or "Que o nosso amor viva | Minha dádiva | Palavras ao vento"
            queued_ids = []
            for v in targets:
                stem_clean = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(v["name"]).stem)[:26]
                dur_clone = min(15.0, max(5.0, float(v.get("duration") or 8.0)))
                spec = {
                    "id": f"clone_{stem_clean}_{int(time.time()) % 1000}",
                    "batch_name": "clones_prontos",
                    "title": f"Clone · {Path(v['name']).stem[:22]}",
                    "source_video_rel": v["rel"],
                    "blueprint": v["blueprint_id"] if v.get("has_blueprint") else "",
                    "motor": motor,
                    "photo": photo,
                    "audio": payload.get("audio") or v["rel"],
                    "lyrics": lyrics,
                    "watermark_text": wm_text,
                    "watermark_pos": wm_pos,
                    "duration": dur_clone,
                }
                jid = create_job(f"CLONAR · {v['name'][:20]}", "CLONE_1080P", "Na fila automática de clonagem...")
                queued_ids.append(jid)
                EXECUTOR.submit(_worker_render_item, jid, spec)
            self._send_json({"ok": True, "queued": len(queued_ids), "job_ids": queued_ids})
            return

        if parsed.path == "/api/rebuild-clone":
            clone_rel = payload.get("clone_rel") or ""
            if not clone_rel or not (WS_ROOT / clone_rel).is_file():
                self._send_json({"ok": False, "error": "Vídeo clonado não encontrado para reconstrução."}, 400)
                return
            spec = {
                "id": Path(clone_rel).stem,
                "target_output_rel": clone_rel,
                "title": payload.get("title") or Path(clone_rel).stem,
                "source_video_rel": payload.get("source_video_rel") or "",
                "blueprint": payload.get("blueprint") or "abandadepapel",
                "motor": payload.get("motor") or "papercraft_cdp",
                "photo": (payload.get("photo") or "").strip(),
                "audio": payload.get("audio") or "",
                "lyrics": payload.get("lyrics") or "Palavras ao vento | Clonagem 1080p",
                "instrument": payload.get("instrument") or "acoustic",
                "watermark_text": payload.get("watermark_text") or "",
                "watermark_pos": payload.get("watermark_pos") or "off",
                "duration": float(payload.get("duration") or 8.0),
            }
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", spec["blueprint"]):
                self._send_json({"ok": False, "error": "Identificador de blueprint inválido."}, 400)
                return
            edl_path = WS_ROOT / "remakes" / "edl_exports" / f'{spec["blueprint"]}.vollare.edl.json'
            blueprint_path = WS_ROOT / "out" / spec["blueprint"] / "breakdown.json"
            if edl_path.is_file() or blueprint_path.is_file():
                try:
                    with EDL_LOCK:
                        _, timeline = load_or_create_edl(spec["blueprint"])
                        spec["timeline"] = copy.deepcopy(timeline)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                    return
            jid = create_job(f"REFAZER · {Path(clone_rel).name[:20]}", "REBUILD_SYNC", "Recalculando Lip-Sync + Música + Marca d'água...")
            EXECUTOR.submit(_worker_render_item, jid, spec)
            self._send_json({"ok": True, "job_id": jid, "clone_rel": clone_rel})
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
    parser.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1"])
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
