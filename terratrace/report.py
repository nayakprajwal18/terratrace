from __future__ import annotations

import base64
import hashlib
import html
import tempfile
from pathlib import Path

import numpy as np
import rasterio

from terratrace.diff import run_diff
from terratrace.store import get_object_path
from terratrace.viz import save_diff_png


def generate_report(
    commit_a_id: str,
    commit_b_id: str,
    threshold: float = 0.2,
    out_html: Path = Path("report.html"),
    root: Path = Path("."),
) -> tuple[Path, str]:
    out_html = Path(out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        diff_res = run_diff(
            commit_a_id,
            commit_b_id,
            threshold=threshold,
            out_dir=tmp_dir,
            root=root,
        )
        geojson_sha256 = hashlib.sha256(diff_res.geojson_path.read_bytes()).hexdigest()

        path_a = get_object_path(diff_res.commit_a, root)
        path_b = get_object_path(diff_res.commit_b, root)
        png_path = tmp_dir / "diff.png"
        save_diff_png(
            path_a,
            path_b,
            diff_res.gdf,
            png_path,
            title_a=f"Before ({diff_res.commit_a['id']})",
            title_b=f"After ({diff_res.commit_b['id']})",
        )
        img_b64 = base64.b64encode(png_path.read_bytes()).decode("ascii")

    meta_items = (
        "".join(f"<li>{html.escape(d)}</li>" for d in diff_res.metadata_diffs)
        if diff_res.metadata_diffs
        else "<li>None (metadata identical)</li>"
    )
    reproj_note = (
        "<p><strong>Grid alignment:</strong> Commit B reprojected onto Commit A's grid (bilinear).</p>"
        if diff_res.reprojected
        else ""
    )
    cmd = f"terratrace report {diff_res.commit_a['id']} {diff_res.commit_b['id']} --threshold {threshold} --out {out_html.name}"

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>TerraTrace Report: {html.escape(diff_res.commit_a['id'])} -> {html.escape(diff_res.commit_b['id'])}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
    h1, h2 {{ border-bottom: 1px solid #e5e7eb; padding-bottom: 0.3rem; }}
    code, pre {{ background: #f3f4f6; padding: 0.2rem 0.4rem; border-radius: 4px; }}
    img {{ max-width: 100%; height: auto; border: 1px solid #e5e7eb; }}
  </style>
</head>
<body>
  <h1>TerraTrace Change Report</h1>
  <p><strong>Commit A:</strong> <code>{html.escape(diff_res.commit_a['id'])}</code> &mdash; {html.escape(diff_res.commit_a['message'])}</p>
  <p><strong>Commit B:</strong> <code>{html.escape(diff_res.commit_b['id'])}</code> &mdash; {html.escape(diff_res.commit_b['message'])}</p>

  <h2>Metadata Differences</h2>
  <ul>{meta_items}</ul>
  {reproj_note}

  <h2>Changed Area Statistics</h2>
  <ul>
    <li><strong>Total changed area:</strong> {diff_res.total_area_m2:.2f} m&sup2;</li>
    <li><strong>Changed image percentage:</strong> {diff_res.changed_pct:.2f}% ({diff_res.changed_pixels} / {diff_res.total_pixels} pixels)</li>
    <li><strong>Detected polygons:</strong> {len(diff_res.gdf)}</li>
  </ul>

  <h2>Visual Comparison</h2>
  <img src="data:image/png;base64,{img_b64}" alt="TerraTrace before/after/changes" />

  <h2>Reproduce</h2>
  <ul>
    <li><strong>Command:</strong> <code>{html.escape(cmd)}</code></li>
    <li><strong>Threshold:</strong> <code>{threshold}</code></li>
    <li><strong>Library versions:</strong> rasterio {html.escape(rasterio.__version__)}, GDAL {html.escape(rasterio.__gdal_version__)}, numpy {html.escape(np.__version__)}</li>
    <li><strong>changes.geojson sha256:</strong> <code id="geojson-sha256">{geojson_sha256}</code></li>
  </ul>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")
    return out_html, geojson_sha256
