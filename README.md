# prompt-optimizer

Mines Claude Code transcript history to find redundant patterns in prompts — filler phrases, over-specified instructions, ignored constraints, and structural dead weight. Surfaces findings through a Streamlit dashboard with interactive human eval.

## Status

**v2 complete; template support added.** The v2 pivot moved from pair-level redundancy analysis to thread-level "what works" analysis: sessions are grouped into conversation threads, corrections are auto-detected, and threads can be rated Good/Bad with a note in the **Rate Threads** tab. The **Insights** tab shows average turns by rating and the correction rate (with a 95% confidence interval).

Roadmap Phase 2 (template prompt support) is now in: the **Templates** tab analyzes structured prompt files — CLAUDE.md, skills, agents, or any `.md`/`.txt` system prompt — instead of transcripts. Point it at a directory in the sidebar's **Template files** section; each file gets a zone-composition breakdown (how much of the file is constraints vs. instruction vs. context vs. examples) and an in-file audit (redundancy, contradiction, over-specification, filler). See [`.ai/docs/plans/2026-06-27-prompt-optimizer-v2.md`](.ai/docs/plans/2026-06-27-prompt-optimizer-v2.md) and [`docs/roadmap.md`](docs/roadmap.md) for details and what remains (Phase 3: feedback loop).

## How it works

Three-pass pipeline against your Claude Code JSONL transcripts:

1. **LLM audit** — sends each prompt/response pair to a model and asks it to identify text that could be removed without changing the response quality
2. **Statistical frequency** — counts how often flagged filler phrases appear across all your prompts
3. **Zone analysis** — classifies prompt text into structural zones (context, instructions, constraints, examples) and scores each zone by how many of its words (4+ letters) also appear in the response. This is a rough signal and does not show that a zone changed the response

The LLM audit only sees the first 600 characters of each response, so treat `ignored_instruction` findings with caution. It never re-runs a prompt to test whether removing text changes the answer.

## What gets sent to Anthropic

The LLM audit is **on by default** and uses your API key, so it costs money.

- Transcript audit: each prompt and the first 600 characters of its response, up to the pair limit (default 100). The limit takes the first pairs found, not the newest.
- Template audit: the first 6,000 characters of every `.md` and `.txt` file under the folder you pick (LICENSE, CHANGELOG and NOTICE files are skipped), one call per file, with no limit. The dashboard's default folder is `~/.claude`, which can include memory files and personal notes.

Anything in that text is sent, including any passwords or keys you pasted. To send nothing, use `--skip-audit` or tick both **Skip LLM audit** boxes. Without the audit there are no findings and no filler-phrase frequencies.

## Setup

Needs Python 3.10 or newer.

```bash
git clone https://github.com/jboho/prompt-optimizer.git
cd prompt-optimizer
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-6
```

`ANTHROPIC_MODEL` is optional — defaults to `claude-haiku-4-5-20251001` if not set.

## Dashboard

```bash
streamlit run dashboard/app.py
```

Opens at `http://localhost:8501`. The dashboard has no login, so `.streamlit/config.toml` limits it to your own machine. That setting applies when you start it from the project folder.

**Sidebar:**
- Set the transcripts directory (default: `~/.claude/projects`)
- Set the max number of prompt/response pairs to analyze
- Toggle to skip the LLM audit (fast structural-only run)
- Click **Run**

**Tabs:**
- **Summary** — finding counts by category, full report in Markdown
- **Rate Threads** — one card per conversation thread (grouped by session), flagged if a correction was detected; rate Good/Bad with an optional note
- **Rewrite Examples** — one card per high/medium-confidence finding; mark each Valid or Disagree
- **Frequency** — filler phrases ranked by how often they appear across your prompts
- **Zones** — structural zones ranked by engagement score (designed for template-style prompts)
- **Insights** — average turns by rating and the correction rate (with a 95% confidence interval) across rated threads
- **Confirmed** — valid/disagree eval decisions grouped by category

Eval decisions persist to `eval_decisions.json` and thread ratings to `thread_ratings.json`, both in the folder you start the dashboard from, and survive restarts. Both contain text from your conversations or your notes about them; git ignores them.

## CLI

```bash
python run_optimizer.py --help
python run_optimizer.py --skip-audit --output report.md
python run_optimizer.py --dir ~/.claude/projects --limit 200
python run_optimizer.py --templates-dir ~/.claude --skip-audit   # also analyze template files
```

## Finding categories

| Category | What it flags |
|---|---|
| `filler_phrase` | Polite openers with no informational content ("Please", "I need you to", "Make sure to") |
| `redundant_context` | Information the model already knows or that duplicates earlier context |
| `over_specified` | Instructions the model applies by default ("write clean code", "be thorough") |
| `ignored_instruction` | A directive in the prompt that didn't appear to shape the response |

## Tests

```bash
python -m pytest tests/ -v
```
