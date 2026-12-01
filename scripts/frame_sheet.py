"""Planilha editável quadro a quadro, acoplamento olhar-cabeça, fonética PT-BR/EN por letra e cache de estados (MIT)."""
from __future__ import annotations

import csv
import io
import re
from collections import OrderedDict
from typing import Any

VALID_VISEMES = ("X", "A", "B", "C", "D", "E", "F")
DEFAULT_CAST = ("john", "paul", "george", "ringo")


def coupled_gaze_and_head(
    character: str,
    active_singers: set[str],
    positions_x: dict[str, float],
    deadzone_px: float = 40.0,
) -> tuple[str, str]:
    """Deriva direção de cabeça a partir do olhar (`L`, `M`, `R`) como fonte única de verdade."""
    if not active_singers or character in active_singers or character not in positions_x:
        return "M", "M"
    valid_targets = [s for s in active_singers if s in positions_x]
    if not valid_targets:
        return "M", "M"
    focal_x = sum(positions_x[s] for s in valid_targets) / len(valid_targets)
    dx = focal_x - positions_x[character]
    if dx < -deadzone_px:
        direction = "L"
    elif dx > deadzone_px:
        direction = "R"
    else:
        direction = "M"
    return direction, direction


def grapheme_cluster_to_viseme(token: str) -> str:
    """Mapeia sílaba/cluster PT-BR ou EN diretamente para visemas Rhubarb (`A..F`)."""
    t = token.lower()
    if not t:
        return "X"
    if any(ch in t for ch in ("m", "b", "p")) and not any(v in t for v in "aáàâãeéêiíoóôõuú"):
        return "A"
    if t[0] in ("m", "b", "p") and len(t) == 1:
        return "A"
    if t[0] in ("f", "v"):
        return "F"
    if any(v in t for v in ("a", "á", "à", "â", "ã")):
        return "D"
    if any(v in t for v in ("o", "ó", "ô", "õ")):
        return "E"
    if any(v in t for v in ("u", "ú", "w")):
        return "F"
    if any(v in t for v in ("e", "é", "ê")):
        return "C"
    if any(v in t for v in ("i", "í", "y")):
        return "B"
    return "B"


def _split_pronounceable_units(text: str) -> list[str]:
    words = re.findall(r"[A-Za-zÀ-ÿ']+", text or "")
    units: list[str] = []
    vowel_re = re.compile(r"[^aáàâãeéêiíoóôõuúy]*[aáàâãeéêiíoóôõuúy]+[^aáàâãeéêiíoóôõuúy]{0,1}", re.IGNORECASE)
    for word in words:
        parts = vowel_re.findall(word)
        if not parts:
            units.append(word[:2])
            continue
        for p in parts:
            if p[0].lower() in ("m", "b", "p") and len(p) > 1:
                units.append(p[0])
                units.append(p[1:])
            else:
                units.append(p)
    return units


def lyrics_to_phonetic_visemes(
    captions: list[dict],
    fps: int,
    singer: str,
    total_frames: int,
    step_frames: int = 2,
) -> list[dict]:
    """Gera visemas estimados (`A..F`) localmente a partir de legendas temporizadas PT-BR/EN sem Docker."""
    if fps <= 0 or total_frames <= 0:
        raise ValueError("FPS e total_frames devem ser positivos.")
    cues: list[dict] = []
    step = max(1, int(step_frames))
    for cap in captions:
        if cap.get("oculto"):
            continue
        t0 = max(0, int(cap.get("t0", 0)))
        t1 = min(total_frames, int(cap.get("t1", 0)))
        texto = str((cap.get("param") or {}).get("texto") or "").strip()
        if t1 <= t0 or not texto:
            continue
        units = _split_pronounceable_units(texto)
        if not units:
            continue
        span = t1 - t0
        slots = max(1, span // step)
        for idx in range(slots):
            f0 = t0 + idx * step
            f1 = min(t1, f0 + step)
            if f1 <= f0:
                continue
            unit = units[min(len(units) - 1, int(idx * len(units) / slots))]
            shape = grapheme_cluster_to_viseme(unit)
            if cues and cues[-1]["t1"] == f0 and cues[-1]["param"]["visema"] == shape:
                cues[-1]["t1"] = f1
            else:
                cues.append(
                    {
                        "tipo": "visema",
                        "t0": f0,
                        "t1": f1,
                        "param": {
                            "cantor": singer,
                            "visema": shape,
                            "manual": False,
                            "metodo": "fonetica_letra",
                            "confianca": 0.4,
                        },
                    }
                )
    return cues


def _infer_characters(edl: dict, default_cast: tuple[str, ...] = DEFAULT_CAST) -> list[str]:
    perf = next((t.get("itens", []) for t in edl.get("trilhas", []) if t.get("id") == "performance"), [])
    found: list[str] = []
    for item in perf:
        if item.get("oculto"):
            continue
        p = item.get("param") or {}
        who = p.get("cantor") if item.get("tipo") == "visema" else p.get("personagem")
        if who and who != "todos" and who not in found:
            found.append(who)
    if found:
        if set(found).issubset({"ney", "joao", "gerson"}):
            for m in ("ney", "joao", "gerson"):
                if m not in found:
                    found.append(m)
        return found
    return list(default_cast)


def _deterministic_blink(frame: int, char_idx: int) -> bool:
    period = (79, 97, 113, 89, 103, 127)[char_idx % 6]
    phase = (frame // 2 + char_idx * 19) % period
    return phase in (0, 1)


def timeline_to_frame_csv(
    edl: dict,
    characters: list[str] | None = None,
    positions_x: dict[str, float] | None = None,
) -> str:
    """Exporta a EDL inteira para uma planilha CSV editável (1 linha por quadro × personagem)."""
    fps = int(edl.get("fps") or 24)
    total = int(edl.get("duracao_quadros") or 0)
    cast = list(characters) if characters else _infer_characters(edl)
    pos_x = positions_x or {name: float(i * 220 + 180) for i, name in enumerate(cast)}

    fundos = [i for i in next((t.get("itens", []) for t in edl.get("trilhas", []) if t.get("id") == "fundos"), []) if not i.get("oculto")]
    legendas = [i for i in next((t.get("itens", []) for t in edl.get("trilhas", []) if t.get("id") == "legendas"), []) if not i.get("oculto")]
    perf = [i for i in next((t.get("itens", []) for t in edl.get("trilhas", []) if t.get("id") == "performance"), []) if not i.get("oculto")]

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "frame",
            "time_s",
            "shot",
            "character",
            "viseme",
            "gaze",
            "head_dir",
            "blink",
            "impact",
            "intensity",
            "caption",
        ]
    )

    for f in range(total):
        shot_lbl = "SH_01"
        for sh in fundos:
            if sh["t0"] <= f < sh["t1"]:
                shot_lbl = str((sh.get("param") or {}).get("rotulo") or f"SH_{sh.get('id', '01')}")
                break
        cap_txt = ""
        for cp in legendas:
            if cp["t0"] <= f < cp["t1"]:
                cap_txt = str((cp.get("param") or {}).get("texto") or "")
                break

        vis_by_char = {c: "X" for c in cast}
        imp_by_char: dict[str, tuple[str, float]] = {}
        for cue in perf:
            if not (cue["t0"] <= f < cue["t1"]):
                continue
            p = cue.get("param") or {}
            if cue.get("tipo") == "visema" and p.get("cantor") in vis_by_char and p.get("visema") in VALID_VISEMES:
                vis_by_char[p["cantor"]] = p["visema"]
            elif cue.get("tipo") == "impacto":
                inst = str(p.get("instrumento") or "")
                val = round(float(p.get("intensidade") or 0.0), 3)
                tgt = p.get("personagem") or "todos"
                targets = cast if tgt == "todos" else ([tgt] if tgt in vis_by_char else [])
                for c in targets:
                    prev = imp_by_char.get(c)
                    if prev is None or val >= prev[1]:
                        imp_by_char[c] = (inst, val)

        active_singers = {c for c, v in vis_by_char.items() if v != "X"}
        for c_idx, c in enumerate(cast):
            gaze, head_dir = coupled_gaze_and_head(c, active_singers, pos_x)
            blink = _deterministic_blink(f, c_idx)
            inst, val = imp_by_char.get(c, ("", 0.0))
            writer.writerow(
                [
                    f,
                    f"{f / fps:.4f}",
                    shot_lbl,
                    c,
                    vis_by_char[c],
                    gaze,
                    head_dir,
                    "1" if blink else "0",
                    inst,
                    f"{val:.2f}" if inst else "0.00",
                    cap_txt,
                ]
            )
    return buf.getvalue()


def frame_csv_to_state_plan(csv_text: str) -> dict[int, dict[str, dict[str, Any]]]:
    """Lê a planilha CSV editada preservando `viseme`, `gaze`, `head_dir`, `blink` (real!) e `impact` por quadro."""
    reader = csv.DictReader(io.StringIO(csv_text))
    plan: dict[int, dict[str, dict[str, Any]]] = {}
    for row in reader:
        f = int(row["frame"])
        char = str(row["character"]).strip()
        vis = str(row.get("viseme") or "X").strip().upper()
        if vis not in VALID_VISEMES:
            raise ValueError(f"Visema inválido '{vis}' no quadro {f}.")
        gaze = str(row.get("gaze") or "M").strip().upper()
        if gaze not in ("L", "M", "R"):
            gaze = "M"
        blink_raw = str(row.get("blink") or "0").strip().lower()
        blink = blink_raw in ("1", "true", "sim", "yes")
        impact = str(row.get("impact") or "").strip().lower()
        intensity = float(row.get("intensity") or 0.0)
        plan.setdefault(f, {})[char] = {
            "viseme": vis,
            "gaze": gaze,
            "head_dir": gaze,  # Mantém olhar acoplado à direção de cabeça
            "blink": blink,
            "impact": impact,
            "intensity": intensity,
        }
    return plan


def frame_csv_to_performance_cues(csv_text: str) -> list[dict]:
    """Compacta uma planilha CSV editada de volta em cues `visema` e `impacto` (`manual: True`) para a EDL."""
    plan = frame_csv_to_state_plan(csv_text)
    if not plan:
        return []
    frames = sorted(plan.keys())
    cast = sorted({c for f in frames for c in plan[f].keys()})
    cues: list[dict] = []

    for c in cast:
        cur_vis = "X"
        start_f = 0
        for f in frames:
            st = plan[f].get(c)
            vis = st["viseme"] if st else "X"
            if vis != cur_vis:
                if cur_vis != "X" and f > start_f:
                    cues.append(
                        {
                            "tipo": "visema",
                            "t0": start_f,
                            "t1": f,
                            "param": {"cantor": c, "visema": cur_vis, "manual": True},
                        }
                    )
                cur_vis = vis
                start_f = f
        if cur_vis != "X":
            cues.append(
                {
                    "tipo": "visema",
                    "t0": start_f,
                    "t1": frames[-1] + 1,
                    "param": {"cantor": c, "visema": cur_vis, "manual": True},
                }
            )

        cur_imp = ("", 0.0)
        imp_start = 0
        for f in frames:
            st = plan[f].get(c)
            imp = (st["impact"], round(float(st["intensity"]), 2)) if (st and st["impact"] and st["intensity"] > 0) else ("", 0.0)
            if imp != cur_imp:
                if cur_imp[0] in ("bumbo", "caixa", "cordas") and f > imp_start:
                    cues.append(
                        {
                            "tipo": "impacto",
                            "t0": imp_start,
                            "t1": f,
                            "param": {
                                "instrumento": cur_imp[0],
                                "personagem": c,
                                "intensidade": cur_imp[1],
                                "manual": True,
                            },
                        }
                    )
                cur_imp = imp
                imp_start = f
        if cur_imp[0] in ("bumbo", "caixa", "cordas"):
            cues.append(
                {
                    "tipo": "impacto",
                    "t0": imp_start,
                    "t1": frames[-1] + 1,
                    "param": {
                        "instrumento": cur_imp[0],
                        "personagem": c,
                        "intensidade": cur_imp[1],
                        "manual": True,
                    },
                }
            )

    return sorted(cues, key=lambda item: (item["t0"], item["t1"], item["tipo"]))


class StateFrameCache:
    """Cache LRU de quadros compostos indexado pela tupla imutável de estado (evita recomposição em 12fps)."""

    def __init__(self, max_entries: int = 96) -> None:
        self.max_entries = max(4, int(max_entries))
        self._store: OrderedDict[tuple, Any] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get_or_render(self, key: tuple, builder):
        if key in self._store:
            self.hits += 1
            self._store.move_to_end(key)
            val = self._store[key]
            return val.copy() if hasattr(val, "copy") else val
        self.misses += 1
        rendered = builder()
        self._store[key] = rendered.copy() if hasattr(rendered, "copy") else rendered
        if len(self._store) > self.max_entries:
            self._store.popitem(last=False)
        return rendered
