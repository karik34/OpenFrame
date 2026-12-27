"""OpenFrame command-line interface built with Typer and Rich."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from openframe.engine.pipeline import STAGES, PipelineRunner
from openframe.project_io import ProjectWorkspace, init_project
from openframe.providers.comfyui import ComfyUIAdapterSpec
from openframe.providers.registry import ProviderRegistry
from openframe.renderers.registry import RendererRegistry
from openframe.schemas.lockfile import Lockfile
from openframe.schemas.profiles import ProfilesConfig
from openframe.schemas.project import ProjectManifest, ResearchBrief, SceneSpec
from openframe.schemas.timeline import TimelineIR

app = typer.Typer(
    name="openframe",
    help="Open-source, provider- and renderer-agnostic AI video production engine.",
    no_args_is_help=True,
)
console = Console()

_SCHEMA_MODELS = {
    "project_manifest": ProjectManifest,
    "profiles_config": ProfilesConfig,
    "scene_spec": SceneSpec,
    "research_brief": ResearchBrief,
    "timeline_ir": TimelineIR,
    "lockfile": Lockfile,
    "comfyui_adapter": ComfyUIAdapterSpec,
}


@app.command()
def init(
    project_dir: Path = typer.Argument(..., help="Directory where the new project will be created."),
    title: str = typer.Option("Untitled OpenFrame Video", "--title", "-t", help="Human-readable project title."),
    topic: str | None = typer.Option(None, "--topic", help="Topic prompt used for research/script stages."),
    empty_scenes: bool = typer.Option(
        False,
        "--empty-scenes",
        help="Skip starter scenes so the pipeline generates research & scenes from the topic.",
    ),
) -> None:
    """Scaffold a new Git-friendly OpenFrame project directory."""
    ws = init_project(project_dir, title=title, topic=topic, empty_scenes=empty_scenes)
    console.print(f"[green]Initialized OpenFrame project[/green] at [bold]{ws.root}[/bold]")
    if empty_scenes:
        console.print("Next: run [cyan]openframe build <dir>[/cyan] to generate research, scenes, media, and video.")
    else:
        console.print(f"Next: run [cyan]openframe build {project_dir}[/cyan]")


@app.command()
def validate(
    project_dir: Path = typer.Argument(..., help="Path to an OpenFrame project directory."),
) -> None:
    """Validate project manifest, execution profiles, research brief, and scene files."""
    ws = ProjectWorkspace(project_dir)
    try:
        checks = ws.validate()
    except Exception as exc:
        console.print(f"[red]Validation failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    for line in checks:
        console.print(f"[green]OK[/green] {line}")


@app.command()
def status(
    project_dir: Path = typer.Argument(..., help="Path to an OpenFrame project directory."),
    profile: str | None = typer.Option(None, "--profile", "-p", help="Execution profile override."),
) -> None:
    """Show which DAG nodes are CLEAN (cached) or DIRTY (need rebuild)."""
    ws = ProjectWorkspace(project_dir)
    runner = PipelineRunner()
    try:
        statuses = runner.inspect_status(ws, profile_name=profile)
    except Exception as exc:
        console.print(f"[red]Status failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title=f"OpenFrame DAG Status — {ws.root.name}")
    table.add_column("Node", style="bold")
    table.add_column("Stage")
    table.add_column("State")
    table.add_column("Detail")
    for item in statuses:
        state_text = "[green]CLEAN[/green]" if item.cached else "[yellow]DIRTY[/yellow]"
        table.add_row(item.node_id, item.stage, state_text, item.reason)
    console.print(table)


@app.command()
def build(
    project_dir: Path = typer.Argument(..., help="Path to an OpenFrame project directory."),
    profile: str | None = typer.Option(None, "--profile", "-p", help="Execution profile override."),
    stage: str = typer.Option(
        "render",
        "--stage",
        "-s",
        help=f"Stop after stage ({', '.join(STAGES)}).",
    ),
    force: bool = typer.Option(False, "--force", "-f", help="Rebuild narration/visuals/timeline/render ignoring cache."),
    regenerate_script: bool = typer.Option(
        False,
        "--regenerate-script",
        help="Re-run research and script generation using the active text provider.",
    ),
) -> None:
    """Execute the reproducible OpenFrame DAG pipeline."""
    ws = ProjectWorkspace(project_dir)
    runner = PipelineRunner()
    try:
        summary = runner.run(
            ws,
            profile_name=profile,
            target_stage=stage,
            force=force,
            regenerate_script=regenerate_script,
        )
    except Exception as exc:
        console.print(f"[red]Build failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title=f"Build Summary ({summary.profile_name} → {summary.target_stage})")
    table.add_column("Node", style="bold")
    table.add_column("Stage")
    table.add_column("Action")
    table.add_column("Detail")
    for item in summary.nodes:
        action = "[dim]CACHED[/dim]" if item.cached else "[cyan]REBUILT[/cyan]"
        table.add_row(item.node_id, item.stage, action, item.reason)
    console.print(table)
    console.print(
        f"Rebuilt: [bold]{len(summary.rebuilt_nodes)}[/bold], "
        f"Cached: [bold]{len(summary.cached_nodes)}[/bold]"
    )
    if summary.video_path:
        console.print(f"Video: [green]{summary.video_path}[/green]")
    if summary.captions_path:
        console.print(f"Captions: [green]{summary.captions_path}[/green]")


@app.command()
def render(
    project_dir: Path = typer.Argument(..., help="Path to an OpenFrame project directory."),
    profile: str | None = typer.Option(None, "--profile", "-p", help="Execution profile override."),
    force: bool = typer.Option(False, "--force", "-f", help="Force re-render ignoring lockfile cache."),
) -> None:
    """Ensure timeline assets are ready and render the final video."""
    build(project_dir=project_dir, profile=profile, stage="render", force=force, regenerate_script=False)


@app.command()
def providers() -> None:
    """List all registered AI provider and renderer adapters."""
    preg = ProviderRegistry()
    rreg = RendererRegistry()
    descriptors = [*preg.list_descriptors(), *rreg.list_descriptors()]

    table = Table(title="Registered OpenFrame Adapters")
    table.add_column("Capability", style="cyan")
    table.add_column("Adapter", style="bold")
    table.add_column("Description")
    for desc in descriptors:
        table.add_row(desc.capability, desc.name, desc.description)
    console.print(table)


@app.command()
def schema(
    out_dir: Path | None = typer.Option(
        None,
        "--out-dir",
        "-o",
        help="Write *.schema.json files into this directory (omit to print JSON bundle to stdout).",
    ),
) -> None:
    """Export JSON Schemas from OpenFrame Pydantic models (for editors & Milestone 2 Web Studio)."""
    schemas = {name: model.model_json_schema() for name, model in _SCHEMA_MODELS.items()}
    if out_dir is None:
        typer.echo(json.dumps(schemas, indent=2))
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, doc in schemas.items():
        path = out_dir / f"{name}.schema.json"
        path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    console.print(f"[green]Exported {len(schemas)} JSON schema file(s)[/green] to [bold]{out_dir}[/bold]")


@app.command()
def serve(
    workspace_dir: Path = typer.Argument(
        Path("./projects"),
        help="Directory containing OpenFrame projects.",
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host address."),
    port: int = typer.Option(8420, "--port", help="Bind TCP port."),
) -> None:
    """Start the local OpenFrame Web Studio and FastAPI server."""
    import uvicorn

    from openframe.api import create_app

    console.print(
        f"[green]Starting OpenFrame Studio[/green] at [bold]http://{host}:{port}[/bold] "
        f"(workspace: {workspace_dir.resolve()})"
    )
    uvicorn.run(create_app(workspace_dir), host=host, port=port)


if __name__ == "__main__":
    app()
