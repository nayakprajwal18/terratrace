from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from terratrace.api import app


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


def test_step4_api(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    app.state.repo_root = tmp_path
    client = TestClient(app)

    a = np.full((1, 32, 32), 0.1, dtype=np.float32)
    b = a.copy()
    b[:, 8:16, 8:16] = 0.8

    tif_a = tmp_path / "a.tif"
    tif_b = tmp_path / "b.tif"
    _write_tif(tif_a, a)
    _write_tif(tif_b, b)

    with tif_a.open("rb") as fa:
        r1 = client.post("/commits", files={"file": ("a.tif", fa, "image/tiff")}, data={"message": "first"})
    assert r1.status_code == 200, r1.text

    with tif_b.open("rb") as fb:
        r2 = client.post("/commits", files={"file": ("b.tif", fb, "image/tiff")}, data={"message": "second"})
    assert r2.status_code == 200, r2.text

    id_a = r1.json()["id"]
    id_b = r2.json()["id"]

    r_list = client.get("/commits")
    assert r_list.status_code == 200
    assert len(r_list.json()) == 2

    r_diff = client.get(f"/diff/{id_a}/{id_b}")
    assert r_diff.status_code == 200
    geojson = r_diff.json()
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 1

    r_rep = client.get(f"/report/{id_a}/{id_b}")
    assert r_rep.status_code == 200
    assert "data:image/png;base64," in r_rep.text
    assert id_a in r_rep.text and id_b in r_rep.text
