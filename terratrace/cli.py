from __future__ import annotations

from pathlib import Path

import typer

from terratrace.diff import run_diff
from terratrace.report import generate_report
from terratrace.store import add_commit, get_commits, init_repo

app = typer.Typer(help="TerraTrace: minimal version control for GeoTIFFs.")


@app.command()
def init() -> None:
    """Initialize a .terratrace repository in the current directory."""
    repo = init_repo()
    typer.echo(f"Initialized TerraTrace repository in {repo}")


@app.command()
def add(
    file: Path = typer.Argument(..., help="Path to GeoTIFF file."),
    message: str = typer.Option(..., "-m", "--message", help="Commit message."),
) -> None:
    """Commit a GeoTIFF file to the repository."""
    try:
        commit = add_commit(file, message)
    except (FileNotFoundError, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Committed {commit['id']} ({commit['sha256'][:12]}): {commit['message']}")


@app.command()
def log() -> None:
    """Show commit history."""
    try:
        commits = get_commits()
    except FileNotFoundError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)
    if not commits:
        typer.echo("No commits yet.")
        return
    for c in reversed(commits):
        parent = c["parent"] or "root"
        meta = c["metadata"]
        typer.echo(
            f"{c['id']} (parent: {parent}) | {c['timestamp']} | "
            f"{meta['width']}x{meta['height']}x{meta['band_count']} {meta['crs']} | {c['message']}"
        )


@app.command()
def diff(
    commit_a: str = typer.Argument(..., help="Base commit ID."),
    commit_b: str = typer.Argument(..., help="Target commit ID."),
    threshold: float = typer.Option(0.2, "--threshold", help="Absolute change threshold."),
    out: Path = typer.Option(Path("out"), "--out", help="Output directory."),
) -> None:
    """Detect changes between two committed GeoTIFFs."""
    try:
        res = run_diff(commit_a, commit_b, threshold=threshold, out_dir=out)
    except (FileNotFoundError, KeyError, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)

    if res.metadata_diffs:
        typer.echo("Metadata differences:")
        for d in res.metadata_diffs:
            typer.echo(f"  - {d}")
    else:
        typer.echo("Metadata identical.")

    if res.reprojected:
        typer.echo("Note: Commit B was reprojected onto Commit A's grid (bilinear).")

    typer.echo(f"Total changed area: {res.total_area_m2:.2f} m2 ({res.changed_pct:.2f}% of image)")
    typer.echo(f"Saved {res.geojson_path}")


@app.command()
def report(
    commit_a: str = typer.Argument(..., help="Base commit ID."),
    commit_b: str = typer.Argument(..., help="Target commit ID."),
    threshold: float = typer.Option(0.2, "--threshold", help="Absolute change threshold."),
    out: Path = typer.Option(Path("report.html"), "--out", help="Output HTML file."),
) -> None:
    """Generate a self-contained HTML change report."""
    try:
        out_path, sha256 = generate_report(commit_a, commit_b, threshold=threshold, out_html=out)
    except (FileNotFoundError, KeyError, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Saved {out_path} (changes.geojson sha256: {sha256})")
