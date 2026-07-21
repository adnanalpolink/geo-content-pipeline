from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console

app = typer.Typer(add_completion=False)
console = Console()

REQUIRED_ENV_VARS = ["OPENROUTER_API_KEY", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"]


def _check_env() -> None:
    load_dotenv()
    missing = [v for v in REQUIRED_ENV_VARS if not os.environ.get(v)]
    if missing:
        console.print(
            f"[bold red]Missing required environment variables: {', '.join(missing)}[/bold red]\n"
            f"Copy .env.example to .env and fill in real values before running."
        )
        raise typer.Exit(code=1)


@app.command()
def generate(
    topic: str = typer.Argument(..., help="Article topic / seed keyword"),
    location: str = typer.Option(None, help="DataForSEO location_name, e.g. 'United States'"),
    language: str = typer.Option(None, help="DataForSEO language_code, e.g. 'en'"),
    max_iterations: int = typer.Option(None, help="Override critique-loop max iterations"),
    score_threshold: int = typer.Option(None, help="Override score threshold to stop the critique loop"),
    author_context: str = typer.Option(
        None, "--author-context", help="Path to a JSON file with bio/credentials/brand_facts"
    ),
    force: bool = typer.Option(False, help="Ignore saved run state and rerun every stage"),
    rerun_stage: str = typer.Option(None, help="Rerun only this stage (and downstream stages that depend on it)"),
):
    """Run the full pipeline for TOPIC, stopping at the human review checkpoint."""
    _check_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    from pipeline.orchestrator import StageFailedError, run

    try:
        output_dir = run(
            topic=topic,
            location_name=location,
            language_code=language,
            max_iterations=max_iterations,
            score_threshold=score_threshold,
            author_context_path=author_context,
            force=force,
            rerun_stage=rerun_stage,
        )
    except StageFailedError as e:
        console.print(f"[bold red]Pipeline failed at stage '{e.stage}': {e.cause}[/bold red]")
        console.print(f"See {Path('output')}/<slug>/errors.log for details. Rerun the same command to resume.")
        raise typer.Exit(code=1)

    console.print(f"\n[bold green]Done.[/bold green] Review before publishing:")
    console.print(f"  {output_dir / '09_scorecard.md'}")
    console.print(f"  {output_dir / 'article.md'}")
    console.print(f"  {output_dir / 'schema.jsonld'}")


@app.command("show-scorecard")
def show_scorecard(slug: str):
    """Print a previously generated scorecard to the console."""
    path = Path("output") / slug / "09_scorecard.md"
    if not path.exists():
        console.print(f"[bold red]No scorecard found at {path}[/bold red]")
        raise typer.Exit(code=1)
    console.print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    app()
