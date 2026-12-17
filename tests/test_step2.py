from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from typer.testing import CliRunner

from terratrace.cli import app

runner = CliRunner()


def _write_tif(path: Path, data: np.ndarray, res: float = 10.0) -> None:
    transform = from_origin(500000.0, 4000000.0, res, res)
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


def test_step2_diff_detects_square(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init"])

    a = np.full((2, 32, 32), 0.1, dtype=np.float32)
    b = a.copy()
    # Change a 5x5 square (25 pixels >= 10)
    b[:, 10:15, 10:15] = 0.8
    # Add a tiny 2-pixel noise blob (< 10) that should be removed
    b[:, 1, 1:3] = 0.9

    tif_a = tmp_path / "a.tif"
    tif_b = tmp_path / "b.tif"
    _write_tif(tif_a, a)
    _write_tif(tif_b, b)

    runner.invoke(app, ["add", str(tif_a), "-m", "before"])
    runner.invoke(app, ["add", str(tif_b), "-m", "after"])
    commits = json.loads((tmp_path / ".terratrace" / "commits.json").read_text(encoding="utf-8"))
    id_a, id_b = commits[0]["id"], commits[1]["id"]

    out_dir = tmp_path / "out"
    res = runner.invoke(app, ["diff", id_a, id_b, "--threshold", "0.2", "--out", str(out_dir)])
    assert res.exit_code == 0, res.output
    assert "Total changed area:" in res.output

    geojson_path = out_dir / "changes.geojson"
    assert geojson_path.is_file()

    gdf = gpd.read_file(geojson_path)
    assert len(gdf) == 1
    assert "area_m2" in gdf.columns
    assert "mean_delta" in gdf.columns
    # 5x5 pixels at 10m x 10m = 2500 m2
    assert np.isclose(gdf["area_m2"].iloc[0], 2500.0)
    assert np.isclose(gdf["mean_delta"].iloc[0], 0.7, atol=1e-4)
