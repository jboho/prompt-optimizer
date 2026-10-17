from pathlib import Path
import typer
from rich.console import Console

app = typer.Typer(help="Analyze Claude Code transcripts to find prompt length optimizations.")
console = Console()


@app.command()
def main(
    transcripts_dir: Path = typer.Option(
        Path.home() / ".claude" / "projects",
        "--dir",
        "-d",
        help="Path to Claude Code transcripts directory.",
    ),
    output: Path = typer.Option(
        Path("report.md"),
        "--output",
        "-o",
        help="Output Markdown report path.",
    ),
    limit: int = typer.Option(
        100,
        "--limit",
        "-l",
        help="Max prompt/response pairs to analyze.",
    ),
    skip_audit: bool = typer.Option(
        False,
        "--skip-audit",
        help="Skip the LLM audit pass (no API calls).",
    ),
) -> None:
    from .loader import load_all_pairs
    from .audit import audit_pairs
    from .stats import compute_frequencies, extract_filler_patterns
    from .structure import analyze_structure
    from .report import generate_report

    console.print(f"Loading transcripts from [bold]{transcripts_dir}[/bold]...")
    pairs = load_all_pairs(transcripts_dir)[:limit]
    console.print(f"Found [bold]{len(pairs)}[/bold] prompt/response pairs.")

    audit_findings, audit_failures = [], []
    if not skip_audit:
        console.print("Pass 1: LLM audit...")
        audit_findings, audit_failures = audit_pairs(pairs)
        console.print(f"  {len(audit_findings)} finding(s)")
        for e in audit_failures:
            console.print(f"  [red]{e}[/red]")

    console.print("Pass 2: Statistical frequency...")
    filler_patterns = extract_filler_patterns(audit_findings)
    freq_table = compute_frequencies([p["prompt"] for p in pairs], filler_patterns)

    console.print("Pass 3: Structural zone analysis...")
    zone_stats = analyze_structure(pairs)

    console.print("Generating report...")
    report = generate_report(audit_findings, freq_table, zone_stats, audit_failures)
    output.write_text(report, encoding="utf-8")
    console.print(f"Report written to [bold]{output}[/bold].")
    if audit_failures:
        console.print(f"[red]LLM audit failed for {len(audit_failures)} of {len(pairs)} pair(s).[/red]")
        raise typer.Exit(code=1)
