from __future__ import annotations

from pathlib import Path

import typer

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
