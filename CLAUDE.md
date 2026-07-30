# Job Agency Project

## Overview
This is a SaaS product to allow users improve their professional resume and search job positions accross Europe and APAC.
The user will use AI chat in order to interact with the agents to answer and contribute to improve the profile and the published positions.
The AI chat supports all document types, powered by DeepSeek via Cerebras.

## Development process
When instructed to build a feature:
1.	Use your Atlassian tools to read the feature instructions from Jira
2.	Develop the feature – do not skip any step from the feature-dev 7 step process
3.	Thoroughly test the feature with unit tests and integration tests and fix any issues
4.	Submit a PR using your github tools

## AI design
When writing code to make calls to LLMs, use your Cerebras skill to use LiteLLM via DeepSeek to the `deepseek/deepseek-v4-flash` model with Cerebras as the interface provider. You should use Structured Outputs so that you can interpret the results and populate fields in the legal document.

There is a DEEPSEEK_API_KEY in the .env file in the project root.

## Technical design
The entire project is packaged into a Docker container.
The backend is in `backend/` — a `uv` project using FastAPI, available at http://localhost:8000.
The frontend is planned as a Next.js app in `frontend/` — statically built with `next build` and served by FastAPI from the `out/` directory. This has not been built yet. Until then, use Gradio to build a temporary interface for testing the backend.
Use the `resources/` directory to read and write the user documents.
Use CrewAI to build the agents that work in group. Mantain the focuse in the functionality don not anthropomorphize, keep it as simple as posible.
Use LangGraph for the loops and also for includind Human-in-the-Loop
The database uses SQLite (`backend/job_agency.db`) and is created from scratch each time the Docker container is brought up. Tables: `users`, `sessions`, `documents`.
Start/stop scripts live in `scripts/`:
```bash
# Mac
scripts/start-mac.sh
scripts/stop-mac.sh

# Linux
scripts/start-linux.sh
scripts/stop-linux.sh

# Windows
scripts/start-windows.ps1
scripts/stop-windows.ps1
```

## Color Scheme
* Accent Yellow: `#ecad0a`
* Blue Primary: `#209dd7`
* Purple Secondary: `#753991` (submit buttons)
* Dark Navy: `#032147` (headings)
* Gray Text: `#888888`
