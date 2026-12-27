"""Read raw SEC files, from the bulk archives or from single files in cache/."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path


class Store:
    def __init__(self, folder: Path):
        self._folder = folder
        self._zips = {kind: zipfile.ZipFile(path) for kind in ("companyfacts", "submissions")
                      if (path := folder / f"{kind}.zip").exists()}
        self.bulk = len(self._zips) == 2

    def read(self, kind: str, cik: int) -> dict | None:
        name = f"CIK{cik:010d}.json"
        if kind in self._zips:
            try:
                return json.loads(self._zips[kind].read(name))
            except KeyError:
                return None
        path = self._folder / kind / name
        return json.loads(path.read_text()) if path.exists() else None
