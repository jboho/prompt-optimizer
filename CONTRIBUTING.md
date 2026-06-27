# Contributing

## Setup

```bash
git clone https://github.com/jboho/prompt-optimizer.git
cd prompt-optimizer
pip install -r requirements.txt
```

Create `.env` in the project root:

```
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-haiku-4-5-20251001
```

## Running tests

```bash
python -m pytest tests/ -v
```

All 43 tests must pass before opening a PR.

## Running the dashboard

```bash
streamlit run dashboard/app.py
```

## Code style

- Type hints required on all function signatures
- No methods over 20 lines — extract helpers
- Comments only where the WHY is non-obvious; never comment what the code does
- No new dependencies without discussion in the issue first

## Pull requests

- Open an issue before starting significant work
- Tests must pass
- Keep PRs focused — one concern per PR
