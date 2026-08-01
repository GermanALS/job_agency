# job-agency backend

FastAPI backend for the job agency SaaS. Currently implements the
Personal Career Coach feature (JA-1, split into three agents in JA-2): the
candidate is first asked whether they want their resume improved; if so, a
Personal Career Auditor CrewAI agent reviews the resume, a Personal Career
Frontend agent holds a human-in-the-loop conversation (capped at 30
questions) to confirm findings and fill gaps, and a Personal Career
Improver agent produces the final resume. Orchestrated by LangGraph.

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
