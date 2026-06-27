# prompt-optimizer

Mines Claude Code transcript history to find redundant patterns in prompts — filler phrases, over-specified instructions, ignored constraints, and structural dead weight. Surfaces findings through a Streamlit dashboard with interactive human eval.

## How it works

Three-pass pipeline against your Claude Code JSONL transcripts:

1. **LLM audit** — sends each prompt/response pair to a model and asks it to identify text that could be removed without changing the response quality
2. **Statistical frequency** — counts how often flagged filler phrases appear across all your prompts
3. **Zone analysis** — classifies prompt text into structural zones (context, instructions, constraints, examples) and measures how much each zone influences the response

## Setup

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

Opens at `http://localhost:8501`.

**Sidebar:**
- Set the transcripts directory (default: `~/.claude/projects`)
- Set the max number of prompt/response pairs to analyze
- Toggle to skip the LLM audit (fast structural-only run)
- Click **Run**

**Tabs:**
- **Summary** — finding counts by category, full report in Markdown
- **Rewrite Examples** — one card per high/medium-confidence finding; mark each Valid or Disagree
- **Frequency** — filler phrases ranked by how often they appear across your prompts
- **Zones** — structural zones ranked by engagement score (designed for template-style prompts)

Eval decisions persist to `eval_decisions.json` in the project root and survive restarts.

## CLI

```bash
python run_optimizer.py --help
python run_optimizer.py --skip-audit --output report.md
python run_optimizer.py --dir ~/.claude/projects --limit 200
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
