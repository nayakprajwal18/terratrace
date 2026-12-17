from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from terratrace.diff import run_diff
from terratrace.report import generate_report
from terratrace.store import add_commit, get_commits, init_repo

app = FastAPI(title="TerraTrace API", version="0.1.0")


def _repo_root() -> Path:
    return Path(getattr(app.state, "repo_root", os.environ.get("TERRATRACE_ROOT", ".")))


@app.post("/commits")
async def create_commit(
    file: UploadFile = File(...),
    message: str = Form("API upload"),
) -> dict[str, Any]:
    root = _repo_root()
    init_repo(root)
    with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    try:
        return add_commit(tmp_path, message, root=root)
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/commits")
def list_commits() -> list[dict[str, Any]]:
    try:
        return get_commits(_repo_root())
    except FileNotFoundError:
        return []


@app.get("/diff/{a}/{b}")
def get_diff(a: str, b: str, threshold: float = 0.2) -> JSONResponse:
    root = _repo_root()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            res = run_diff(a, b, threshold=threshold, out_dir=Path(tmp), root=root)
            data = json.loads(res.geojson_path.read_text(encoding="utf-8"))
        return JSONResponse(content=data, media_type="application/geo+json")
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/report/{a}/{b}", response_class=HTMLResponse)
def get_report(a: str, b: str, threshold: float = 0.2) -> HTMLResponse:
    root = _repo_root()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out_html, _ = generate_report(
                a, b, threshold=threshold, out_html=Path(tmp) / "report.html", root=root
            )
            return HTMLResponse(content=out_html.read_text(encoding="utf-8"))
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
