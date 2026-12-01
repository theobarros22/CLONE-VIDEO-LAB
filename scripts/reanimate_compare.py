"""Compare local videos frame by frame with an optional Reanimate checkout."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def compare(reference: Path, candidate: Path, output: Path, fps: int, duration: float) -> None:
    root = Path(__file__).resolve().parents[1]
    checkout = Path(os.environ.get("REANIMATE_DIR", root / ".tools" / "reanimate"))
    script = checkout / "skills" / "reanimate" / "scripts" / "compare.ts"
    bun = shutil.which("bun")
    if not bun or not script.is_file():
        raise RuntimeError("Instale Bun e configure REANIMATE_DIR para uma cópia local do Reanimate.")
    if not reference.is_file() or not candidate.is_file() or not (1 <= fps <= 60 and 0 < duration <= 180):
        raise ValueError("Vídeos, FPS ou duração inválidos.")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clonelab-compare-") as temp:
        temp_path = Path(temp)
        counts = []
        for name, source in (("ref", reference), ("clone", candidate)):
            folder = temp_path / name
            folder.mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-t", str(duration),
                            "-vf", f"fps={fps},scale=270:480:force_original_aspect_ratio=decrease,pad=270:480:(ow-iw)/2:(oh-ih)/2",
                            str(folder / "%04d.png")], check=True, timeout=300)
            counts.append(len(list(folder.glob("*.png"))))
        if not counts[0] or counts[0] != counts[1]:
            raise ValueError(f"Os vídeos geraram quantidades diferentes de quadros: {counts}.")
        subprocess.run([bun, str(script), "--ref", str(temp_path / "ref"), "--clone", str(temp_path / "clone"),
                        "--out", str(output), "--fps", str(fps), "--offset", "0", "--no-diffs"],
                       check=True, timeout=300)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--duration", type=float, required=True)
    args = parser.parse_args()
    compare(args.reference, args.candidate, args.output, args.fps, args.duration)
