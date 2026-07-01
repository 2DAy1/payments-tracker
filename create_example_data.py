from __future__ import annotations

from pathlib import Path

from main import create_demo_data

if __name__ == "__main__":
    create_demo_data(Path("demo_workspace"), overwrite=True)
