# job-agency backend

FastAPI backend for the job agency SaaS. Currently implements the
Personal Career Coach feature (JA-1): a CrewAI agent reviews and revises a
candidate's resume, orchestrated by a LangGraph loop with human-in-the-loop
question/confirm steps, capped at 2 review passes x 10 refinement turns each.

## Run

```bash
uv sync
uv run job-agency        # FastAPI backend on http://localhost:8000
uv run job-agency-ui      # Gradio test UI on http://localhost:7860 (needs the backend running)
```

`DEEPSEEK_API_KEY` must be set in the repo-root `.env` file.

## Test

```bash
uv run pytest tests/unit          # fast, no network
uv run pytest tests/integration   # hits the real DeepSeek API, needs DEEPSEEK_API_KEY
```
