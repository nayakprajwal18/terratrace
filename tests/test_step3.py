from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from typer.testing import CliRunner

from terratrace.cli import app

runner = CliRunner()


def _write_tif(path: Path, data: np.ndarray) -> None:
    transform = from_origin(500000.0, 4000000.0, 10.0, 10.0)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[1],
        width=data.shape[2],
        count=data.shape[0],
        dtype="float32",
        crs="EPSG:32632",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(data)


def test_step3_report_reproducibility(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init"])

    a = np.full((1, 32, 32), 0.1, dtype=np.float32)
    b = a.copy()
    b[:, 8:16, 8:16] = 0.7

    tif_a = tmp_path / "a.tif"
    tif_b = tmp_path / "b.tif"
    _write_tif(tif_a, a)
    _write_tif(tif_b, b)

    runner.invoke(app, ["add", str(tif_a), "-m", "before"])
    runner.invoke(app, ["add", str(tif_b), "-m", "after"])
    commits = json.loads((tmp_path / ".terratrace" / "commits.json").read_text(encoding="utf-8"))
    id_a, id_b = commits[0]["id"], commits[1]["id"]

    r1 = tmp_path / "report1.html"
    r2 = tmp_path / "report2.html"
    res1 = runner.invoke(app, ["report", id_a, id_b, "--out", str(r1)])
    res2 = runner.invoke(app, ["report", id_a, id_b, "--out", str(r2)])
    assert res1.exit_code == 0, res1.output
    assert res2.exit_code == 0, res2.output

    html1 = r1.read_text(encoding="utf-8")
    html2 = r2.read_text(encoding="utf-8")
    assert "data:image/png;base64," in html1
    assert id_a in html1 and id_b in html1
    assert "rasterio" in html1 and "GDAL" in html1 and "numpy" in html1

    m1 = re.search(r'id="geojson-sha256">([0-9a-f]{64})<', html1)
    m2 = re.search(r'id="geojson-sha256">([0-9a-f]{64})<', html2)
    assert m1 and m2
    assert m1.group(1) == m2.group(1)
