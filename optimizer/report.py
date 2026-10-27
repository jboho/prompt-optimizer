from collections import Counter


def _executive_summary(audit_findings: list[dict]) -> list[str]:
    lines = ["## Executive Summary", ""]
    high_conf = [f for f in audit_findings if f.get("confidence") == "high"]
    if high_conf:
        cats = Counter(f["category"] for f in high_conf)
        for cat, count in cats.most_common(3):
            lines.append(f"- **{cat}**: {count} high-confidence finding(s)")
    else:
        lines.append("- No high-confidence findings.")
    return lines + [""]


def _rewrite_examples(audit_findings: list[dict]) -> list[str]:
    lines = ["## Rewrite Examples (Pass 1: LLM Audit)", ""]
    visible = [f for f in audit_findings if f.get("confidence") in ("high", "medium")]
    if visible:
        for f in visible:
            lines += [
                f"**Category:** {f['category']} | **Confidence:** {f['confidence']}",
                f"**Remove/rewrite:** `{f['excerpt']}`",
                f"**Suggestion:** {f['suggestion']}",
                "**Review:** `[ ] Valid`  `[ ] Disagree`",
                "",
            ]
    else:
        lines += ["No high- or medium-confidence rewrite examples found.", ""]
    return lines


def _frequency_table(freq_table: dict) -> list[str]:
    lines = ["## Frequency Breakdown (Pass 2: Statistical)", ""]
    if freq_table:
        lines += ["| Pattern | Count | % of Prompts |", "|---------|-------|-------------|"]
        for pattern, data in sorted(freq_table.items(), key=lambda x: -x[1]["percentage"]):
            lines.append(f"| `{pattern}` | {data['count']} | {data['percentage']}% |")
    else:
        lines.append("No filler patterns found to measure.")
    return lines + [""]


def _zone_table(zone_stats: dict[str, float]) -> list[str]:
    lines = ["## Structural Dead Weight (Pass 3: Zone Analysis)", ""]
    if zone_stats:
        lines += ["| Zone | Avg Engagement | Note |", "|------|---------------|------|"]
        for zone, score in sorted(zone_stats.items(), key=lambda x: x[1]):
            note = "low — consider removing" if score < 0.20 else ""
            lines.append(f"| {zone} | {score:.2f} | {note} |")
    else:
        lines.append("No structural analysis data.")
    return lines + [""]


def _appendix(audit_findings: list[dict]) -> list[str]:
    low_conf = [f for f in audit_findings if f.get("confidence") == "low"]
    if not low_conf:
        return []
    lines = ["## Appendix: Low-Confidence Findings", ""]
    for f in low_conf:
        lines.append(f"- [{f['category']}] `{f['excerpt']}` — {f['suggestion']}")
    return lines + [""]


def _audit_failures(failures: list) -> list[str]:
    if not failures:
        return []
    lines = [
        f"> **Warning:** the LLM audit failed for {len(failures)} pair(s); findings below are incomplete.",
        "",
    ]
    for e in failures:
        lines.append(f"- {e}")
    return lines + [""]


def _template_section(template_results: list) -> list[str]:
    lines = ["## Template Analysis", ""]
    if not template_results:
        return lines + ["No .md or .txt template files found.", ""]
    failed = [r for r in template_results if r.audit_error]
    if failed:
        lines += [
            f"> **Warning:** the LLM audit failed for {len(failed)} file(s); findings below are incomplete.",
            "",
        ]
        lines += [f"- {r.path}: {r.audit_error}" for r in failed] + [""]
    lines.append(f"{len(template_results)} template file(s) analyzed.")
    lines.append("")
    for r in template_results:
        lines += [f"### {r.path} ({r.kind}, {r.word_count} words)", ""]
        if r.zone_scores:
            lines += ["| Zone | Share of file |", "|------|---------------|"]
            for zone, share in sorted(r.zone_scores.items(), key=lambda x: -x[1]):
                lines.append(f"| {zone} | {share:.0%} |")
            lines.append("")
        if r.findings:
            for f in r.findings:
                lines.append(
                    f"- [{f['category']}] ({f.get('confidence', '?')}) `{f.get('excerpt', '')}` — {f.get('suggestion', '')}"
                )
            lines.append("")
        elif r.audit_error:
            lines += ["Audit failed for this file.", ""]
        else:
            lines += ["No audit findings (or audit skipped).", ""]
    return lines


def generate_report(
    audit_findings: list[dict],
    freq_table: dict,
    zone_stats: dict[str, float],
    audit_failures: list | None = None,
    template_results: list | None = None,
) -> str:
    sections = (
        ["# Prompt Optimizer Report", ""]
        + _audit_failures(audit_failures or [])
        + _executive_summary(audit_findings)
        + _rewrite_examples(audit_findings)
        + _frequency_table(freq_table)
        + _zone_table(zone_stats)
        + _appendix(audit_findings)
        + (_template_section(template_results) if template_results is not None else [])
    )
    return "\n".join(sections)
