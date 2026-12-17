from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import rasterio

REPO_DIR = ".terratrace"
OBJECTS_DIR = "objects"
COMMITS_FILE = "commits.json"


def repo_path(root: Path = Path(".")) -> Path:
    return Path(root) / REPO_DIR


def init_repo(root: Path = Path(".")) -> Path:
    repo = repo_path(root)
    (repo / OBJECTS_DIR).mkdir(parents=True, exist_ok=True)
    commits_file = repo / COMMITS_FILE
    if not commits_file.exists():
        commits_file.write_text("[]", encoding="utf-8")
    return repo


def _require_repo(root: Path = Path(".")) -> Path:
    repo = repo_path(root)
    if not (repo / COMMITS_FILE).is_file():
        raise FileNotFoundError("Not a terratrace repository (run `terratrace init` first).")
    return repo


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_metadata(tif_path: Path) -> dict[str, Any]:
    with rasterio.open(tif_path) as src:
        return {
            "crs": str(src.crs) if src.crs else None,
            "transform": list(src.transform)[:6],
            "width": src.width,
            "height": src.height,
            "band_count": src.count,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "resolution": list(src.res),
        }


def get_commits(root: Path = Path(".")) -> list[dict[str, Any]]:
    repo = _require_repo(root)
    return json.loads((repo / COMMITS_FILE).read_text(encoding="utf-8"))


def get_commit(commit_id: str, root: Path = Path(".")) -> dict[str, Any]:
    commits = get_commits(root)
    matches = [c for c in commits if c["id"] == commit_id or c["id"].startswith(commit_id)]
    if not matches:
        raise KeyError(f"Commit not found: {commit_id}")
    if len(matches) > 1:
        raise KeyError(f"Ambiguous commit prefix: {commit_id}")
    return matches[0]


def get_object_path(commit: dict[str, Any], root: Path = Path(".")) -> Path:
    repo = _require_repo(root)
    return repo / OBJECTS_DIR / f"{commit['sha256']}.tif"


def add_commit(file_path: Path, message: str, root: Path = Path(".")) -> dict[str, Any]:
    repo = _require_repo(root)
    file_path = Path(file_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    sha256 = _sha256_file(file_path)
    dest = repo / OBJECTS_DIR / f"{sha256}.tif"
    if not dest.exists():
        shutil.copy2(file_path, dest)

    commits = get_commits(root)
    commit = {
        "id": uuid.uuid4().hex[:8],
        "parent": commits[-1]["id"] if commits else None,
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256,
        "metadata": extract_metadata(dest),
    }
    commits.append(commit)
    (repo / COMMITS_FILE).write_text(json.dumps(commits, indent=2), encoding="utf-8")
    return commit
