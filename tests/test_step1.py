from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from typer.testing import CliRunner

from terratrace.cli import app

runner = CliRunner()


def _write_tif(path: Path, value: float) -> None:
    data = np.full((2, 16, 16), value, dtype=np.float32)
    transform = from_origin(500000.0, 4000000.0, 10.0, 10.0)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=16,
        width=16,
        count=2,
        dtype="float32",
        crs="EPSG:32632",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(data)


def test_step1_init_add_log(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    res_init = runner.invoke(app, ["init"])
    assert res_init.exit_code == 0, res_init.output
    assert (tmp_path / ".terratrace" / "objects").is_dir()

    tif1 = tmp_path / "t1.tif"
    tif2 = tmp_path / "t2.tif"
    _write_tif(tif1, 0.1)
    _write_tif(tif2, 0.5)

    res1 = runner.invoke(app, ["add", str(tif1), "-m", "initial capture"])
    assert res1.exit_code == 0, res1.output

    res2 = runner.invoke(app, ["add", str(tif2), "-m", "second capture"])
    assert res2.exit_code == 0, res2.output

    commits = json.loads((tmp_path / ".terratrace" / "commits.json").read_text(encoding="utf-8"))
    assert len(commits) == 2
    assert commits[0]["parent"] is None
    assert commits[1]["parent"] == commits[0]["id"]
    assert (tmp_path / ".terratrace" / "objects" / f"{commits[0]['sha256']}.tif").is_file()
    assert (tmp_path / ".terratrace" / "objects" / f"{commits[1]['sha256']}.tif").is_file()

    meta = commits[0]["metadata"]
    assert meta["crs"] == "EPSG:32632"
    assert meta["width"] == 16
    assert meta["height"] == 16
    assert meta["band_count"] == 2
    assert meta["dtype"] == "float32"
    assert meta["nodata"] == -9999.0
    assert meta["resolution"] == [10.0, 10.0]
    assert len(meta["transform"]) == 6

    res_log = runner.invoke(app, ["log"])
    assert res_log.exit_code == 0, res_log.output
    assert commits[0]["id"] in res_log.output
    assert commits[1]["id"] in res_log.output
    assert "initial capture" in res_log.output
    assert "second capture" in res_log.output
