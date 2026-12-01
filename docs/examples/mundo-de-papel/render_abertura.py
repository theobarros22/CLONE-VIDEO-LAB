"""Run the pilot renderer from the repository checkout."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from paper_world import main

if __name__ == "__main__":
    main()
