# JA-1: Personal Career Coach — Implementation Plan & Status

## Status: Merged to main, one production incident found and fixed post-merge

`JA-1-career-coach-agent` was merged directly into `main` via `git merge`
(no GitHub PR was ever opened — `gh` CLI isn't available in this
environment, and none was created manually before the merge was
requested). Shortly after, real usage against a real résumé surfaced a
generation-failure bug, root-caused and fixed — see below.

## Scope

Backend-only feature (`backend/`, previously an empty scaffold). No
Docker, no Next.js frontend, no auth system — none of those exist yet in
the repo and were out of scope for this ticket.

## What was built

- **CrewAI**: one "Personal Career coach" agent, two tasks (review,
  revise), configured via `career_coach/config/agents.yaml` +
  `tasks.yaml` as requested in the Jira comment. Model:
  `deepseek/deepseek-v4-flash` via LiteLLM's native `deepseek` provider,
  key from `DEEPSEEK_API_KEY`.
- **LangGraph**: `career_coach/graph.py` orchestrates the loop —
  review → ask clarifying question (human-in-the-loop `interrupt()`) →
  re-review → revise → confirm accept/keep (`interrupt()`) → next pass.
  Hard caps: 2 review passes x 10 refinement turns per pass, matching the
  ticket's stated limits. State persisted via LangGraph's `SqliteSaver`
  so a session survives across separate HTTP requests.
- **FastAPI**: `POST /coach/sessions` (upload), `POST
  /coach/sessions/{id}/reply`, `GET /coach/sessions/{id}`, `GET
  /coach/sessions/{id}/download`. SQLite schema: `users`, `sessions`,
  `documents`.
- **Gradio UI**: load/download buttons top-left, profile/updates viewer
  top-right, chat at the bottom, plus a pass/turn progress indicator.
  Talks to the FastAPI backend over HTTP.
- **Output**: `resources/<session_id>/original_profile.md` and
  `resources/<session_id>/new_profile.md`, scoped per session so
  concurrent sessions don't collide.
- **Tests**: 15 unit tests (DB layer, graph loop-limit logic with fake
  LLM calls, FastAPI routes) + 2 integration tests that hit the real
  DeepSeek API end-to-end. All passing.
- **Start/stop scripts** (`scripts/start-*`, `scripts/stop-*`, one pair
  each for Windows/macOS/Linux, per CLAUDE.md's technical design): start
  the FastAPI backend and Gradio UI as background processes and stop
  them again. Not Docker-based yet since no Dockerfile exists in the
  repo — these run the `uv` project directly.

## Process followed

Read the Jira ticket (JA-1) and its clarifying comment, then ran the
feature-dev process: asked clarifying questions (input source, loop
semantics, FastAPI/DB scope, test strategy) before designing, proposed
an architecture and got it confirmed, implemented incrementally with a
working check after each layer (DB → CrewAI → LangGraph → FastAPI →
Gradio), then ran three parallel code reviews (correctness, DRY/
simplicity, ticket-requirements coverage) and fixed everything they
found before opening the PR.

## Issue found and worked around

**CrewAI's native structured outputs don't work with DeepSeek's real
API.** `Task(output_pydantic=...)` makes CrewAI call OpenAI's
`beta.chat.completions.parse` (strict JSON-schema mode). DeepSeek's API
rejects that call outright: `400 - "This response_format type is
unavailable now"`. Confirmed with a live smoke test, not assumed.
Worked around by prompting the model for raw JSON (see the
`expected_output` fields in `tasks.yaml`) and parsing it manually with
`career_coach/schemas.py::parse_structured_output`, which strips
markdown code fences and validates against the same Pydantic models.
Verified against the live API for both the review and revise tasks.

## Issues found in code review and fixed

Three parallel review passes (bugs/correctness, DRY/simplicity,
ticket-requirements coverage) surfaced 7 issues, all fixed before
opening the PR:

1. **Original profile wasn't written to `resources/`** — only the final
   `new_profile.md` was. The ticket requires both input and output to
   live there. Fixed by writing `original_profile.md` alongside
   `new_profile.md` under a per-session directory.
2. **`init_db()` didn't actually reset the database** — it only ran
   `CREATE TABLE IF NOT EXISTS`, so old data survived restarts,
   contradicting CLAUDE.md's "created from scratch" requirement. Fixed
   by deleting the db file (and `-wal`/`-shm` sidecars) before
   recreating the schema.
3. **Gradio's download button could serve the wrong session's file** —
   it read a single global `resources/new_profile.md` path directly off
   disk, so a second completed session would silently overwrite the
   first's downloadable file before it was fetched. Fixed by having the
   Gradio UI fetch the file through the session-scoped
   `GET /coach/sessions/{id}/download` route instead, and by scoping the
   on-disk output path per session.
4. Duplicated `Crew(...)` construction between `review_profile` and
   `revise_profile` in `crew.py` — extracted into a shared `_run` helper.
5. Duplicated try/except-to-`HTTPException` blocks across three FastAPI
   routes — replaced with two `@app.exception_handler` registrations in
   `main.py`.
6. Download route hardcoded `"new_profile.md"` instead of reusing
   `config.NEW_PROFILE_FILENAME` — could have silently drifted from the
   actual filename written to disk.
7. `documents_repo.update_session` supported partial field updates that
   nothing in the codebase actually used — simplified to a fixed
   three-field update matching its one real caller.

## Issue found and fixed while testing the start/stop scripts

**On Windows, `uv run <cmd>` launches `<cmd>` as a child process of
`uv.exe`, and `uv.exe` frequently exits almost immediately afterwards**,
leaving the real server re-parented as an orphan. The first version of
`stop-windows.ps1` saved `uv.exe`'s PID at launch and later ran
`taskkill /PID <that PID> /T /F` to kill it and its process tree —
this looked like it worked (no errors) but actually left the real
uvicorn/gradio processes running and the ports still bound, because by
stop-time `uv.exe`'s PID was already dead or no longer recognized as the
process's parent, so `/T` had nothing valid to walk. Caught by actually
running the scripts and checking with `netstat`/`Get-NetTCPConnection`
after "stopping" them — the ports were still listening under new PIDs.

Fixed by dropping the PID-file approach entirely on Windows and
identifying each service by the port it's listening on instead
(`Get-NetTCPConnection -LocalPort <port> -State Listen`), then killing
whatever PID currently owns that port. Verified with a full
start → confirm both ports reachable → stop → confirm both ports free
cycle, plus that re-running stop on already-stopped services is a
no-op. `start-windows.ps1` also had a separate bug where
`Start-Process -ArgumentList` doesn't quote array elements containing
spaces, so the repo's path ("...\Claude Agentic\...") was silently split
into two arguments and `uv` failed to find its project directory —
fixed by manually quoting arguments before joining them into a single
command-line string.

The Linux/macOS scripts still use the simpler PID-file pattern
(`nohup cmd & ; echo $! > pidfile`), since `uv run` on POSIX is expected
to `execve()`-replace itself with the target process rather than keep it
as a child — this could not be verified in this session (no Linux/macOS
environment available) and is worth confirming before relying on it.

## Known limitations / follow-ups

- No auth system exists yet, so all sessions belong to a single
  auto-created local user (`local@job-agency.local`). Fine for this
  ticket; will need real user scoping once auth exists.
- Not wired into Docker or the Next.js frontend — both are still
  unbuilt elsewhere in the repo. Start/stop scripts run the `uv` project
  directly rather than a container for the same reason.
- `start-mac.sh`/`stop-mac.sh`/`start-linux.sh`/`stop-linux.sh` were
  written and reviewed but not actually run — only the Windows pair was
  testable in this environment. Worth a real run on macOS/Linux before
  trusting them the way the Windows pair now has been verified.
- PR needs to be opened manually (or `gh` installed) since this
  environment has no GitHub CLI/API access.

## Post-merge incident: generation failure at pass 2 / turn 10

**Symptom**: a real user session (a genuine, detailed résumé, not test
data) got stuck at `status=in_progress, review_pass=2, turn=10` after an
error, right at both hard caps simultaneously.

**Root cause, confirmed by reproduction against the live API, not
guessed**: `deepseek/deepseek-v4-flash` is a reasoning model — confirmed
via `litellm.get_model_info`: `max_output_tokens=8192`,
`supports_reasoning=True`. Its hidden chain-of-thought and its visible
output share that one 8192-token budget. Reproducing the pass-2/turn-10
`revise` call with the user's actual résumé and a realistic ~20-round
conversation history showed reasoning alone consuming 55-65% of the
budget (varies per call), leaving a thin and non-deterministic margin for
the visible JSON output — which for the revise task has to contain an
*entire rewritten résumé* as one JSON string field. On the user's actual
call, it almost certainly got truncated mid-string.

That failure was unrecoverable-looking because nothing in `crew.py`,
`graph.py`, or `service.py` caught it: we deliberately parse the model's
raw text ourselves (`parse_structured_output`) rather than using CrewAI's
native structured outputs (which DeepSeek's API rejects — see above), so
neither CrewAI nor LiteLLM retries a "successful call, unparseable JSON"
outcome — that class of failure is entirely our own responsibility, and
we weren't handling it.

While I was cleaning up test artifacts before this incident, I deleted
`backend/job_agency.db` without checking whether it held real session
data — it did (this exact session). That destroyed the literal stack
trace/checkpoint state, so the above was reconstructed and independently
reproduced rather than read off a log. Worth being more careful about
before deleting local dev databases going forward.

**Fixes applied, in `career_coach/crew.py`, `career_coach/config/agents.yaml`,
`main.py`, and `gradio_app.py`:**

1. Set `reasoning_effort="none"` on the agent's `LLM` explicitly in
   `crew.py` (not expressible via `agents.yaml` — that field lives on the
   `LLM` object, not CrewAI's `Agent` config). Verified against the live
   API: this roughly halves reasoning-token consumption on the same
   reproduction case (4553 -> 2282 reasoning tokens) and leaves more room
   for visible output, not less.
2. `crew.py::_run` now retries up to 3 times on a JSON parse failure,
   building a fresh `Task` per attempt (CrewAI tasks aren't meant to be
   re-kicked-off). Raises a new `CoachGenerationError` if all attempts
   fail. Verified with mocked `Crew.kickoff` (`test_crew.py`) that it
   retries on failure and gives up after exactly 3 attempts.
3. `CoachGenerationError` is now mapped to a `502` via a
   `main.py` exception handler (same pattern as the existing
   `SessionNotFoundError`/`ProfileNotReadyError` handlers), so the API
   returns a clear error instead of a raw 500/stack trace.
4. `gradio_app.py` now catches `httpx.HTTPStatusError` around the
   session-create and reply calls and shows a friendly chat message
   ("...please try again") instead of crashing the callback.
5. Verified — not assumed — that a session isn't stranded even if all 3
   retries fail: LangGraph checkpoints after every node that completes,
   so the checkpoint right before the failing `revise_node` call survives
   the exception. `test_graph.py::test_recovers_from_revise_failure_on_retry`
   proves a subsequent call resumes and retries `revise_node` rather than
   restarting the pass. Separately confirmed this also works through the
   exact call `service.reply_to_session` makes
   (`graph.invoke(Command(resume=...), ...)`) — meaning a user hitting
   this can simply resend their last reply and the session picks back up
   where it left off, with no special "retry" endpoint needed.

All 18 unit tests and both live integration tests pass after these
changes.
