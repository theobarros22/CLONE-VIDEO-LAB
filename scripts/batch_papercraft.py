r"""
Fábrica de Clonagem e Criação de Vídeos Papercraft em Massa (`batch_papercraft.py`).

Lê um manifesto YAML ou JSON (`jobs/batch_example.yaml`) com N vídeos a produzir:
  - Se `reference_video` for informado e ainda não tiver `breakdown.json`, roda o
    `rea-video decompose` automaticamente (com as flags otimizadas para Windows RAM);
  - Converte cada `photo` real em boneco Papercraft Canson 300g;
  - Clona os cortes exatos da referência (`breakdown.json`), sincroniza voz/batida da música
    e exporta todos os MP4s em `remakes/<lote>/`, gerando `batch_report.md` e `batch_report.json`.

Uso:
  .\.venv\Scripts\python.exe scripts\batch_papercraft.py jobs\batch_example.yaml
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
import yaml

from render_papercraft_mp4 import render_video


def ensure_reference_breakdown(ref_video: Path, out_root: Path, rea_exe: Path) -> Path:
    ref_dir = out_root / ref_video.stem
    breakdown_json = ref_dir / "breakdown.json"
    if breakdown_json.exists():
        return breakdown_json

    print(f"[rea-video] Decompondo vídeo de referência: {ref_video} -> {ref_dir}")
    subprocess.run(
        [
            str(rea_exe),
            "decompose",
            str(ref_video),
            "-o",
            str(ref_dir),
            "--lang",
            "en",
            "--no-ocr",
            "--no-stems",
            "--no-asr",
            "--no-speakers",
        ],
        check=True,
    )
    return breakdown_json


def run_batch(manifest_path: Path) -> Path:
    ws_root = Path(__file__).resolve().parent.parent
    rea_exe = ws_root / ".venv" / "Scripts" / "rea-video.exe"
    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    batch_name = raw.get("batch_name", manifest_path.stem)
    defaults = raw.get("defaults") or {}
    items = raw.get("videos") or []
    if not items:
        raise ValueError(f"Nenhum vídeo listado em 'videos' no arquivo {manifest_path}")

    out_dir = ws_root / "remakes" / batch_name
    out_dir.mkdir(parents=True, exist_ok=True)

    # Resolve referência padrão (breakdown já pronto ou vídeo novo)
    default_breakdown: Path | None = None
    if defaults.get("breakdown"):
        default_breakdown = (ws_root / defaults["breakdown"]).resolve()
    elif defaults.get("reference_video"):
        ref_v = (ws_root / defaults["reference_video"]).resolve()
        default_breakdown = ensure_reference_breakdown(ref_v, ws_root / "out", rea_exe)

    results = []
    t_batch0 = time.time()

    for idx, item in enumerate(items, start=1):
        vid_id = item.get("id") or f"video_{idx:03d}"
        title = item.get("title") or defaults.get("title", "Papercraft Studio")
        photo = (ws_root / item["photo"]).resolve()
        audio = (ws_root / item["audio"]).resolve() if item.get("audio") else (
            (ws_root / defaults["audio"]).resolve() if defaults.get("audio") else None
        )
        srt = (ws_root / item["srt"]).resolve() if item.get("srt") else None
        lyrics = item.get("lyrics") or defaults.get("lyrics")
        duration = float(item.get("duration", defaults.get("duration", 12.0)))
        instrument = item.get("instrument") or defaults.get("instrument", "acoustic")

        breakdown = default_breakdown
        if item.get("breakdown"):
            breakdown = (ws_root / item["breakdown"]).resolve()
        elif item.get("reference_video"):
            ref_v = (ws_root / item["reference_video"]).resolve()
            breakdown = ensure_reference_breakdown(ref_v, ws_root / "out", rea_exe)

        out_mp4 = out_dir / f"{vid_id}.mp4"
        t0 = time.time()
        print(f"[{idx}/{len(items)}] Renderizando {vid_id} ({instrument}, {duration}s) -> {out_mp4.name} ...")
        render_video(
            photo_path=photo,
            output_mp4=out_mp4,
            audio_path=audio,
            duration=duration,
            title=title,
            lyrics=lyrics,
            srt_path=srt,
            breakdown_path=breakdown,
            instrument=instrument,
        )
        elapsed = round(time.time() - t0, 2)
        results.append(
            {
                "id": vid_id,
                "title": title,
                "photo": str(photo),
                "audio": str(audio) if audio else "synthesized_146bpm",
                "cloned_from": str(breakdown) if breakdown else "bar_auto_cut",
                "instrument": instrument,
                "duration_s": duration,
                "render_time_s": elapsed,
                "output_mp4": str(out_mp4),
            }
        )

    total_elapsed = round(time.time() - t_batch0, 2)
    report_json = out_dir / "batch_report.json"
    report_md = out_dir / "batch_report.md"

    summary = {"batch_name": batch_name, "count": len(results), "total_render_time_s": total_elapsed, "videos": results}
    report_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    md_lines = [
        f"# Relatório do Lote: `{batch_name}`",
        "",
        f"- **Vídeos gerados:** {len(results)}",
        f"- **Tempo total de renderização:** {total_elapsed}s",
        "",
        "| ID | Título | Instrumento | Duração | Tempo Render | Arquivo MP4 |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        md_lines.append(
            f"| `{r['id']}` | {r['title']} | `{r['instrument']}` | {r['duration_s']}s | {r['render_time_s']}s | `{Path(r['output_mp4']).name}` |"
        )
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\nLote concluído ({len(results)} vídeos em {total_elapsed}s)! Relatório: {report_md}")
    return report_md


def main() -> None:
    parser = argparse.ArgumentParser(description="Produção e clonagem em massa de vídeos Papercraft Stop-Motion.")
    parser.add_argument("manifest", type=Path, help="Arquivo YAML/JSON do lote (ex: jobs/batch_example.yaml)")
    args = parser.parse_args()
    try:
        run_batch(args.manifest.resolve())
    except Exception as exc:
        print(f"Erro no lote: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
