from __future__ import annotations

from pathlib import Path

import pandas as pd


def safe_to_excel(frame: pd.DataFrame, path: Path, *, index: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        frame.to_excel(path, index=index)
        return path
    except PermissionError:
        if "output" in path.parts:
            raise RuntimeError(f"Close Excel files in data/output and rerun. Locked file: {path}") from None
        raise RuntimeError(f"Close Excel file and rerun. Locked file: {path}") from None
