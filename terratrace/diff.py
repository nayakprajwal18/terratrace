from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask, shapes, sieve
from rasterio.warp import Resampling, reproject
from shapely.geometry import shape

from terratrace.store import get_commit, get_object_path


@dataclass
class DiffResult:
    commit_a: dict[str, Any]
    commit_b: dict[str, Any]
    threshold: float
    metadata_diffs: list[str]
    reprojected: bool
    total_area_m2: float
    changed_pct: float
    changed_pixels: int
    total_pixels: int
    geojson_path: Path
    gdf: gpd.GeoDataFrame


def compare_metadata(meta_a: dict[str, Any], meta_b: dict[str, Any]) -> list[str]:
    diffs: list[str] = []
    if meta_a.get("crs") != meta_b.get("crs"):
        diffs.append(f"CRS: {meta_a.get('crs')} -> {meta_b.get('crs')}")
    if meta_a.get("transform") != meta_b.get("transform"):
        diffs.append(f"Transform: {meta_a.get('transform')} -> {meta_b.get('transform')}")
    size_a = (meta_a.get("width"), meta_a.get("height"))
    size_b = (meta_b.get("width"), meta_b.get("height"))
    if size_a != size_b:
        diffs.append(f"Size: {size_a} -> {size_b}")
    if meta_a.get("nodata") != meta_b.get("nodata"):
        diffs.append(f"Nodata: {meta_a.get('nodata')} -> {meta_b.get('nodata')}")
    return diffs


def _grids_differ(meta_a: dict[str, Any], meta_b: dict[str, Any]) -> bool:
    return (
        meta_a.get("crs") != meta_b.get("crs")
        or meta_a.get("transform") != meta_b.get("transform")
        or meta_a.get("width") != meta_b.get("width")
        or meta_a.get("height") != meta_b.get("height")
    )


def _nodata_mask(arr: np.ndarray, nodata: float | None) -> np.ndarray:
    mask = np.isnan(arr)
    if nodata is not None:
        mask = mask | (arr == nodata)
    return np.any(mask, axis=0)


def run_diff(
    commit_a_id: str,
    commit_b_id: str,
    threshold: float = 0.2,
    out_dir: Path = Path("out"),
    root: Path = Path("."),
) -> DiffResult:
    commit_a = get_commit(commit_a_id, root)
    commit_b = get_commit(commit_b_id, root)
    path_a = get_object_path(commit_a, root)
    path_b = get_object_path(commit_b, root)

    meta_diffs = compare_metadata(commit_a["metadata"], commit_b["metadata"])
    reprojected = _grids_differ(commit_a["metadata"], commit_b["metadata"])

    with rasterio.open(path_a) as src_a, rasterio.open(path_b) as src_b:
        bands = min(src_a.count, src_b.count)
        arr_a = src_a.read(list(range(1, bands + 1))).astype(np.float32)

        if reprojected:
            arr_b = np.empty_like(arr_a, dtype=np.float32)
            for idx in range(bands):
                reproject(
                    source=src_b.read(idx + 1).astype(np.float32),
                    destination=arr_b[idx],
                    src_transform=src_b.transform,
                    src_crs=src_b.crs,
                    dst_transform=src_a.transform,
                    dst_crs=src_a.crs,
                    resampling=Resampling.bilinear,
                    src_nodata=src_b.nodata,
                    dst_nodata=src_b.nodata,
                )
        else:
            arr_b = src_b.read(list(range(1, bands + 1))).astype(np.float32)

        mask_nd = _nodata_mask(arr_a, src_a.nodata) | _nodata_mask(arr_b, src_b.nodata)
        delta = np.mean(np.abs(arr_a - arr_b), axis=0)
        raw_changed = ((~mask_nd) & (delta >= threshold)).astype(np.uint8)
        cleaned = sieve(raw_changed, size=10) & (~mask_nd).astype(np.uint8)

        records: list[dict[str, Any]] = []
        for geom_dict, val in shapes(cleaned, mask=cleaned.astype(bool), transform=src_a.transform):
            if val != 1:
                continue
            geom = shape(geom_dict)
            poly_mask = geometry_mask(
                [geom_dict],
                out_shape=delta.shape,
                transform=src_a.transform,
                invert=True,
            ) & (~mask_nd)
            mean_d = float(delta[poly_mask].mean()) if np.any(poly_mask) else 0.0
            records.append({"geometry": geom, "mean_delta": mean_d})

        crs = src_a.crs
        if records:
            gdf = gpd.GeoDataFrame(records, crs=crs)
            if crs is not None and not crs.is_projected:
                gdf["area_m2"] = gdf.to_crs(epsg=6933).geometry.area
            else:
                gdf["area_m2"] = gdf.geometry.area
            gdf = gdf[["area_m2", "mean_delta", "geometry"]]
        else:
            gdf = gpd.GeoDataFrame({"area_m2": [], "mean_delta": []}, geometry=[], crs=crs)

        total_pixels = int(src_a.height * src_a.width)
        changed_pixels = int(cleaned.sum())
        changed_pct = (100.0 * changed_pixels / total_pixels) if total_pixels > 0 else 0.0
        total_area_m2 = float(gdf["area_m2"].sum()) if len(gdf) else 0.0

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    geojson_path = out_dir / "changes.geojson"
    gdf.to_file(geojson_path, driver="GeoJSON")

    return DiffResult(
        commit_a=commit_a,
        commit_b=commit_b,
        threshold=threshold,
        metadata_diffs=meta_diffs,
        reprojected=reprojected,
        total_area_m2=total_area_m2,
        changed_pct=changed_pct,
        changed_pixels=changed_pixels,
        total_pixels=total_pixels,
        geojson_path=geojson_path,
        gdf=gdf,
    )
