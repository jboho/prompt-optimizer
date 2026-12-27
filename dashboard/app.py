import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

import pandas as pd
import streamlit as st

from dashboard._state import (
    decision_key,
    init_state,
    load_decisions,
    save_decision,
    load_thread_ratings,
    save_thread_rating,
    state_errors,
)
from optimizer.audit import ConfigurationError, audit_pairs, require_api_key
from optimizer.insights import build_dataframe, correlation_summary
from optimizer.loader import load_all_pairs, load_history_prompts
from optimizer.threads import load_threads
from optimizer.report import generate_report
from optimizer.stats import compute_frequencies, extract_filler_patterns
from optimizer.structure import analyze_structure
from optimizer.templates import analyze_templates, discover_templates


def run_pipeline(
    transcripts_dir: Path, limit: int, skip_audit: bool, use_history: bool
) -> None:
    if not skip_audit:
        require_api_key()
    pairs = load_all_pairs(transcripts_dir)[:limit]
    st.session_state.pairs = pairs
    threads = load_threads(transcripts_dir)
    st.session_state.threads = threads
    audit_findings, audit_failures = ([], []) if skip_audit else audit_pairs(pairs)
    st.session_state.audit_findings = audit_findings
    st.session_state.audit_failures = audit_failures
    filler_patterns = extract_filler_patterns(audit_findings)
    corpus = [p["prompt"] for p in pairs]
    if use_history:
        corpus += load_history_prompts(Path.home() / ".claude" / "history.jsonl")
    st.session_state.freq_table = compute_frequencies(corpus, filler_patterns)
    st.session_state.zone_stats = analyze_structure(pairs)
    st.session_state.report_md = generate_report(
        audit_findings,
        st.session_state.freq_table,
        st.session_state.zone_stats,
        audit_failures,
    )
    st.session_state.ran = True


def run_template_analysis(templates_dir: Path, skip_audit: bool) -> None:
    if not skip_audit:
        require_api_key()
    paths = discover_templates(templates_dir)
    st.session_state.template_results = analyze_templates(paths, skip_audit=skip_audit)
    st.session_state.templates_ran = True


def _run_guarded(label: str, task: Callable[..., None], *args: object) -> None:
    st.session_state.running = True
    try:
        with st.spinner(label):
            task(*args)
    except ConfigurationError as e:
        st.error(str(e))
    finally:
        st.session_state.running = False


# Cached because the walk can cover thousands of files and the page reruns on every click.
@st.cache_data(ttl=60, show_spinner=False)
def _count_templates(templates_dir: str) -> int:
    return len(discover_templates(Path(templates_dir)))


def _render_template_count(templates_dir: str) -> None:
    try:
        count = _count_templates(templates_dir)
    except OSError as e:
        st.caption(f"Could not list files: {e}")
        return
    st.caption(f"{count} file(s) found. With the audit on, each one is sent to Anthropic.")


def render_sidebar() -> None:
    with st.sidebar:
        st.title("Prompt Optimizer")
        transcripts_dir = Path(
            st.text_input(
                "Transcripts directory", str(Path.home() / ".claude" / "projects")
            )
        )
        limit = int(
            st.number_input("Max pairs", min_value=1, max_value=10000, value=100)
        )
        skip_audit = st.checkbox("Skip LLM audit (no API calls)")
        use_history = st.checkbox(
            "Include history.jsonl in frequency corpus", value=True
        )
        if st.button("Run", disabled=st.session_state.running, type="primary"):
            _run_guarded("Running pipeline...", run_pipeline, transcripts_dir, limit, skip_audit, use_history)

        st.divider()
        st.subheader("Template files")
        st.caption(
            "Analyze structured prompts (CLAUDE.md, skills, agents, system prompts) instead of transcripts."
        )
        templates_dir = Path(
            st.text_input("Templates directory", str(Path.home() / ".claude"))
        )
        skip_template_audit = st.checkbox(
            "Skip LLM audit (templates)", key="skip_template_audit"
        )
        _render_template_count(str(templates_dir))
        if st.button("Analyze templates", disabled=st.session_state.running):
            _run_guarded("Analyzing template files...", run_template_analysis, templates_dir, skip_template_audit)


def render_summary_tab() -> None:
    if not st.session_state.ran:
        st.info("Configure options in the sidebar and click Run.")
        return
    st.metric("Pairs loaded", len(st.session_state.pairs))
    failures = st.session_state.audit_failures
    if failures:
        st.error(f"LLM audit failed for {len(failures)} pair(s); findings are incomplete.")
        st.text("\n".join(f"- {e}" for e in failures))
    cats = Counter(f["category"] for f in st.session_state.audit_findings)
    for col, label in zip(
        st.columns(4),
        ["filler_phrase", "redundant_context", "over_specified", "ignored_instruction"],
    ):
        col.metric(label.replace("_", " ").title(), cats.get(label, 0))
    if st.session_state.report_md:
        with st.expander("Full report (Markdown)"):
            st.code(st.session_state.report_md, language="markdown")


def _save(save: Callable[..., None], *args: object) -> None:
    try:
        save(*args)
    except (ValueError, OSError) as e:
        st.error(str(e))
    else:
        st.rerun()


def _render_finding_card(f: dict, decisions: dict) -> None:
    key = decision_key(f)
    with st.container(border=True):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"`{f['category']}` · **{f['confidence']}**")
            st.code(f["excerpt"], language=None)
            st.text(f["suggestion"])
        with col2:
            if key in decisions:
                if decisions[key]["decision"] == "valid":
                    st.success("Valid")
                else:
                    st.error("Disagree")
            else:
                if st.button("Valid", key=f"v_{key}"):
                    _save(save_decision, f, "valid")
                if st.button("Disagree", key=f"d_{key}"):
                    _save(save_decision, f, "disagree")


def render_rewrite_tab(decisions: dict) -> None:
    if not st.session_state.ran:
        st.info("Run the pipeline first.")
        return
    visible = [
        f
        for f in st.session_state.audit_findings
        if f.get("confidence") in ("high", "medium")
    ]
    if not visible:
        st.info("No high- or medium-confidence findings.")
        return
    reviewed = sum(1 for f in visible if decision_key(f) in decisions)
    st.progress(reviewed / len(visible), text=f"{reviewed} of {len(visible)} reviewed")
    for f in visible:
        _render_finding_card(f, decisions)


def render_frequency_tab() -> None:
    if not st.session_state.ran:
        st.info("Run the pipeline first.")
        return
    if not st.session_state.freq_table:
        st.info("No filler patterns found.")
        return
    rows = [
        {"Pattern": k, "Count": v["count"], "% of Prompts": v["percentage"]}
        for k, v in sorted(
            st.session_state.freq_table.items(), key=lambda x: -x[1]["percentage"]
        )
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def render_zones_tab() -> None:
    if not st.session_state.ran:
        st.info("Run the pipeline first.")
        return
    if not st.session_state.zone_stats:
        st.info("No zone data.")
        return
    rows = [
        {
            "Zone": z,
            "Avg Engagement": score,
        }
        for z, score in sorted(st.session_state.zone_stats.items(), key=lambda x: x[1])
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def render_confirmed_tab(decisions: dict) -> None:
    valid = [v for v in decisions.values() if v["decision"] == "valid"]
    disagree = [v for v in decisions.values() if v["decision"] == "disagree"]
    if not decisions:
        st.info("No eval decisions yet. Review findings in the Rewrite Examples tab.")
        return
    col1, col2 = st.columns(2)
    col1.metric("Confirmed patterns", len(valid))
    col2.metric("Disagreed", len(disagree))
    if valid:
        st.subheader("Confirmed — patterns to stop using")
        by_cat: dict[str, list] = {}
        for f in valid:
            by_cat.setdefault(f["category"], []).append(f)
        for cat, findings in sorted(by_cat.items()):
            with st.expander(
                f"{cat.replace('_', ' ').title()} ({len(findings)})", expanded=True
            ):
                for f in findings:
                    st.code(f["excerpt"], language=None)
    if disagree:
        with st.expander(f"Disagreed ({len(disagree)})", expanded=False):
            for f in disagree:
                st.text(f"{f['category']}: {f['excerpt']}")


def render_rate_threads_tab() -> None:
    threads = st.session_state.threads
    if not threads:
        st.info("Run the pipeline first to load conversation threads.")
        return

    ratings = load_thread_ratings()
    rated = sum(1 for t in threads if t.session_id in ratings)
    st.progress(rated / len(threads), text=f"{rated} of {len(threads)} sessions rated")

    for t in threads:
        existing = ratings.get(t.session_id)
        with st.container(border=True):
            col1, col2 = st.columns([3, 1])
            with col1:
                correction_badge = " correction detected" if t.has_correction else ""
                st.markdown(f"**{t.turn_count} turn(s)**{correction_badge}")
                st.text(t.opening_prompt[:200])
            with col2:
                if existing and not st.session_state.get(f"editing_{t.session_id}"):
                    color = "success" if existing["rating"] == "good" else "error"
                    getattr(st, color)(existing["rating"].title())
                    if existing.get("note"):
                        st.text(existing["note"])
                    if st.button("Edit", key=f"edit_{t.session_id}"):
                        st.session_state[f"editing_{t.session_id}"] = True
                        st.rerun()
                else:
                    note = st.text_input(
                        "Note (optional)",
                        value=(existing or {}).get("note", ""),
                        key=f"note_{t.session_id}",
                        label_visibility="collapsed",
                        placeholder="Note (optional)",
                    )
                    c1, c2 = st.columns(2)
                    if c1.button("Good", key=f"good_{t.session_id}", type="primary"):
                        st.session_state.pop(f"editing_{t.session_id}", None)
                        _save(save_thread_rating, t.session_id, "good", note)
                    if c2.button("Bad", key=f"bad_{t.session_id}"):
                        st.session_state.pop(f"editing_{t.session_id}", None)
                        _save(save_thread_rating, t.session_id, "bad", note)


def render_insights_tab() -> None:
    ratings = load_thread_ratings()
    if not ratings:
        st.info("Rate some threads in the Rate Threads tab to see insights.")
        return

    threads = st.session_state.threads
    if not threads:
        st.info("Run the pipeline first.")
        return

    df = build_dataframe(threads, ratings, {})
    summary = correlation_summary(df)
    if not summary:
        st.info("None of your rated threads are in the transcripts loaded now.")
        return

    st.metric("Sessions rated", summary["total_rated"])

    avg = summary.get("avg_turns", {})
    if avg:
        cols = st.columns(len(avg))
        for col, (label, data) in zip(cols, avg.items()):
            col.metric(
                f"Avg turns — {label}",
                f"{data['mean']:.1f}",
                help=f"n={data['n']}",
            )

    corr_rate = summary.get("correction_rate", 0)
    lo, hi = summary.get("correction_rate_ci", (0.0, 0.0))
    st.metric(
        "Correction rate",
        f"{corr_rate:.0%}",
        help=f"95% CI: [{lo:.0%}, {hi:.0%}]",
    )


_KIND_LABELS = {
    "claude_md": "CLAUDE.md",
    "skill": "Skills",
    "agent": "Agents",
    "other": "Other",
}


def render_templates_tab() -> None:
    if not st.session_state.templates_ran:
        st.info("Set a Templates directory in the sidebar and click Analyze templates.")
        return
    results = st.session_state.template_results
    if not results:
        st.info("No .md or .txt template files found in that directory.")
        return

    st.metric("Template files analyzed", len(results))
    failed = [r for r in results if r.audit_error]
    if failed:
        st.error(f"LLM audit failed for {len(failed)} file(s); findings are incomplete.")
        st.text("\n".join(f"- {r.path.name}: {r.audit_error}" for r in failed))
    grouped: dict[str, list] = {}
    for r in results:
        grouped.setdefault(r.kind, []).append(r)

    for kind in ("claude_md", "skill", "agent", "other"):
        group = grouped.get(kind)
        if not group:
            continue
        st.subheader(f"{_KIND_LABELS[kind]} ({len(group)})")
        for r in group:
            with st.expander(f"{r.path.name} — {r.word_count} words"):
                st.caption(str(r.path))
                if r.zone_scores:
                    zone_rows = [
                        {"Zone": z, "Share of file": f"{share:.0%}"}
                        for z, share in sorted(
                            r.zone_scores.items(), key=lambda x: -x[1]
                        )
                    ]
                    st.dataframe(
                        pd.DataFrame(zone_rows), width="stretch", hide_index=True
                    )
                if r.findings:
                    st.markdown("**Findings**")
                    for f in r.findings:
                        st.markdown(
                            f"`{f['category']}` · **{f.get('confidence', '?')}**"
                        )
                        st.code(f.get("excerpt", ""), language=None)
                        st.text(f.get("suggestion", ""))
                elif r.audit_error:
                    st.caption("Audit failed for this file.")
                else:
                    st.caption("No audit findings (or audit skipped).")


def main() -> None:
    st.set_page_config(page_title="Prompt Optimizer", layout="wide")
    init_state()
    for error in state_errors():
        st.warning(error)
    decisions = load_decisions()
    render_sidebar()
    tab_s, tab_rt, tab_r, tab_f, tab_z, tab_i, tab_c, tab_t = st.tabs(
        [
            "Summary",
            "Rate Threads",
            "Rewrite Examples",
            "Frequency",
            "Zones",
            "Insights",
            "Confirmed",
            "Templates",
        ]
    )
    with tab_s:
        render_summary_tab()
    with tab_rt:
        render_rate_threads_tab()
    with tab_r:
        render_rewrite_tab(decisions)
    with tab_f:
        render_frequency_tab()
    with tab_z:
        render_zones_tab()
    with tab_i:
        render_insights_tab()
    with tab_c:
        render_confirmed_tab(decisions)
    with tab_t:
        render_templates_tab()


if __name__ == "__main__":
    main()
