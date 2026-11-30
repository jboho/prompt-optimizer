# Roadmap

## v0.1 — Current

Three-pass pipeline against Claude Code JSONL transcripts:

- **LLM audit** — per-pair model call identifies filler phrases, redundant context, over-specified instructions, and ignored constraints
- **Statistical frequency** — counts flagged phrases across the full corpus
- **Zone analysis** — classifies prompt text into structural zones and measures response engagement (designed for template-style prompts)

Streamlit dashboard with sidebar config, Run button, and four tabs: Summary, Rewrite Examples, Frequency, Zones. Interactive Valid/Disagree human eval persisted to JSON. CLI with `--dir`, `--output`, `--limit`, `--skip-audit`. Model and API key configurable via `.env`.

---

## Phase 1 — Claude Code Depth

**Goal:** make the analysis more specific to how Claude Code prompts are actually written (conversational task requests, not structured templates).

**Claude Code prompt anatomy classifier**

Replace the Zones tab for Claude Code sessions with a classifier built around patterns that actually appear in conversational prompts:

| Signal | What it measures |
|---|---|
| Task specificity | Does the ask name a concrete file, function, or behavior — or is it vague? |
| File references | Are paths or line numbers included? Does the response use them? |
| Error paste | Is there a stack trace or error message? Does the response address it? |
| Constraint density | Count of "don't / make sure / always / never" phrases per prompt |
| Context overhead | Background sentences per sentence of actual ask |

The constraint density signal cross-referenced against `ignored_instruction` findings gives a direct signal: if you write many constraints and they're consistently flagged as ignored, stop writing them.

**`history.jsonl` frequency corpus** — Done: `load_history_prompts` feeds it into the frequency pass (dashboard toggle)

`~/.claude/history.jsonl` contains ~1000 raw prompt entries without paired responses. Add a loader that reads this file and feeds it into the frequency pass only — expanding the corpus for filler phrase detection without requiring a full transcript pair.

---

## Phase 2 — Template Prompt Support — Done

**Goal:** extend the tool to analyze structured prompts — system prompts, RAG pipeline instructions, agent task descriptions.

Shipped in `optimizer/templates.py` plus a **Templates** tab in the dashboard:

- `discover_templates(dir)` finds `.md` / `.txt` files under a directory (recursively), skipping obvious non-prompts (LICENSE, CHANGELOG, NOTICE).
- `classify_kind(path)` groups files by Claude config convention: CLAUDE.md / skills / agents / other.
- `analyze_templates(paths, model, skip_audit)` returns a `TemplateResult` per file with zone composition and audit findings.
- Zone analysis for a standalone file uses `structure.zone_composition()` — the share of the file's words in each zone (constraints / instruction / context / examples) — because there is no paired response to measure engagement against.
- The LLM audit uses a template-specific rubric (redundancy / contradiction *within a file*, over-specification, filler) rather than the transcript rubric that compares a prompt to its response.
- Sidebar has a **Template files** section (directory input + skip-audit + "Analyze templates"); results render in the **Templates** tab grouped by kind.

---

## Phase 3 — Feedback Loop — Parked

**Goal:** close the loop from findings back into how prompts are written.

**Status:** parked on 2026-11-30. The only feedback data is 12 findings marked Valid (all from 2026-06-27, from 8 distinct prompts), and no thread ratings exist. An export would repeat what that one session showed, and a length trend needs repeated runs that haven't happened.

**Start this phase when both hold:**

- The dashboard has been run on the user's own prompts (including the `history.jsonl` corpus) and at least about 50 findings are marked, across 20 or more distinct prompts.
- At least one finding category repeats often enough that the user would write a rule for it.

**Order when started:** build the Markdown export first. Leave length trends and the stretch item until the export has been used at least once.

- Export validated findings (human-marked Valid) to a personal prompt style guide in Markdown
- Track prompt length trends over time as findings are applied — did average prompt length decrease after a review session?
- Stretch: CLI hook or editor integration that flags known patterns as you type

---

## Design constraints

- Human eval stays central — no auto-applying changes to prompts
- Zones tab stays as-is for template prompts; not retrofitted for Claude Code sessions
- No authentication, no multi-user, no cloud dependency
- Haiku as default model; user controls via `ANTHROPIC_MODEL` env var
