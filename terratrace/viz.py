from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio
from rasterio.plot import show as rio_show

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _read_preview(path: Path) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    with rasterio.open(path) as src:
        arr = src.read(1).astype(np.float32)
        if src.nodata is not None:
            arr = np.where(arr == src.nodata, np.nan, arr)
        b = src.bounds
        extent = (b.left, b.right, b.bottom, b.top)
        return arr, extent


def save_diff_png(
    path_a: Path,
    path_b: Path,
    gdf: gpd.GeoDataFrame,
    out_png: Path,
    title_a: str = "Before",
    title_b: str = "After",
) -> Path:
    arr_a, ext_a = _read_preview(path_a)
    arr_b, ext_b = _read_preview(path_b)

    vmin = float(np.nanmin([np.nanmin(arr_a), np.nanmin(arr_b)]))
    vmax = float(np.nanmax([np.nanmax(arr_a), np.nanmax(arr_b)]))

    fig, axes = plt.subplots(1, 3, figsize=(12, 4), dpi=120)

    axes[0].imshow(arr_a, extent=ext_a, cmap="viridis", vmin=vmin, vmax=vmax)
    axes[0].set_title(title_a)
    axes[0].set_axis_off()

    axes[1].imshow(arr_b, extent=ext_b, cmap="viridis", vmin=vmin, vmax=vmax)
    axes[1].set_title(title_b)
    axes[1].set_axis_off()

    axes[2].imshow(arr_b, extent=ext_b, cmap="viridis", vmin=vmin, vmax=vmax)
    if len(gdf) > 0:
        gdf.boundary.plot(ax=axes[2], color="red", linewidth=1.5)
    axes[2].set_title("Changes Overlaid")
    axes[2].set_axis_off()

    fig.tight_layout()
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)
    return out_png
