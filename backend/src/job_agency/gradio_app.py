"""Gradio interface for exercising the career coach backend (JA-1).

Talks to the FastAPI backend over HTTP; run `uv run job-agency` (or
`uvicorn job_agency.main:app`) separately before launching this.
"""

import os
import tempfile
from pathlib import Path

import gradio as gr
import httpx

from job_agency.config import MAX_FRONTEND_QUESTIONS, NEW_PROFILE_FILENAME

BASE_URL = os.environ.get("JOB_AGENCY_API_URL", "http://localhost:8000")
DOWNLOAD_CACHE_DIR = Path(tempfile.gettempdir()) / "job_agency_gradio_downloads"


def _status_text(snapshot: dict) -> str:
    return (
        f"**Status:** {snapshot['status']} &nbsp;|&nbsp; "
        f"**Questions asked:** {snapshot['question_count']}/{MAX_FRONTEND_QUESTIONS}"
    )


def _assistant_message(snapshot: dict) -> str | None:
    if snapshot.get("pending_question"):
        return snapshot["pending_question"]
    if snapshot.get("status") == "completed":
        return "Your profile has been finalized. You can download new_profile.md now."
    return None


def _error_detail(exc: httpx.HTTPStatusError) -> str:
    try:
        return exc.response.json().get("detail", "an unexpected error occurred")
    except ValueError:
        return "an unexpected error occurred"


def _download_update(snapshot: dict):
    if snapshot["status"] != "completed":
        return gr.update(interactive=False, value=None)

    session_id = snapshot["session_id"]
    try:
        response = httpx.get(f"{BASE_URL}/coach/sessions/{session_id}/download", timeout=60)
        response.raise_for_status()
    except httpx.HTTPError:
        return gr.update(interactive=False, value=None)

    DOWNLOAD_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    local_path = DOWNLOAD_CACHE_DIR / f"{session_id}-{NEW_PROFILE_FILENAME}"
    local_path.write_bytes(response.content)
    return gr.update(interactive=True, value=str(local_path))


def _create_session(file_path: str) -> dict:
    with open(file_path, "rb") as handle:
        response = httpx.post(
            f"{BASE_URL}/coach/sessions",
            files={"file": (os.path.basename(file_path), handle, "text/markdown")},
            timeout=120,
        )
    response.raise_for_status()
    return response.json()


def _reply(session_id: str, message: str) -> dict:
    # A single reply can trigger more than one sequential CrewAI/DeepSeek call
    # (e.g. the frontend agent's "done?" decision followed by the improver
    # generating the full resume), each retried up to 3x internally on a
    # JSON-parse failure (see crew.py's _run). 300s gives that chain enough
    # room instead of the client giving up while the server is still working.
    response = httpx.post(
        f"{BASE_URL}/coach/sessions/{session_id}/reply",
        json={"message": message},
        timeout=300,
    )
    response.raise_for_status()
    return response.json()


def on_load_file(file_path):
    if not file_path:
        return None, "", "**Status:** waiting for a profile", [], gr.update(
            interactive=False, value=None
        )

    try:
        snapshot = _create_session(file_path)
    except httpx.HTTPStatusError as exc:
        history = [
            {
                "role": "assistant",
                "content": f"Failed to start a session: {_error_detail(exc)}. "
                "Please try loading the file again.",
            }
        ]
        return None, "", "**Status:** error starting session", history, gr.update(
            interactive=False, value=None
        )

    history = []
    message = _assistant_message(snapshot)
    if message:
        history.append({"role": "assistant", "content": message})

    return (
        snapshot["session_id"],
        snapshot["current_profile"],
        _status_text(snapshot),
        history,
        _download_update(snapshot),
    )


def on_send(message, session_id, history):
    if not session_id or not message:
        return gr.update(), history, gr.update(), gr.update(), gr.update()

    history = history + [{"role": "user", "content": message}]

    try:
        snapshot = _reply(session_id, message)
    except httpx.HTTPStatusError as exc:
        history = history + [
            {
                "role": "assistant",
                "content": f"Something went wrong: {_error_detail(exc)}. "
                "You can try sending your last reply again.",
            }
        ]
        return "", history, gr.update(), gr.update(), gr.update()

    assistant_message = _assistant_message(snapshot)
    if assistant_message:
        history = history + [{"role": "assistant", "content": assistant_message}]

    return (
        "",
        history,
        snapshot["current_profile"],
        _status_text(snapshot),
        _download_update(snapshot),
    )


with gr.Blocks(title="Personal Career Coach") as demo:
    session_id_state = gr.State(value=None)

    with gr.Row():
        with gr.Column(scale=1):
            file_input = gr.File(label="Load original profile", file_types=[".md", ".txt"])
            download_button = gr.DownloadButton(
                label="Download new_profile.md", interactive=False
            )
            status_display = gr.Markdown("**Status:** waiting for a profile")
        with gr.Column(scale=2):
            profile_display = gr.Textbox(
                label="Profile / updates", lines=25, interactive=False
            )

    chatbot = gr.Chatbot(label="Career coach", height=350)
    with gr.Row():
        message_input = gr.Textbox(
            label="Your reply", placeholder="Answer the coach's question...", scale=4
        )
        send_button = gr.Button("Send", scale=1)

    file_input.change(
        on_load_file,
        inputs=[file_input],
        outputs=[session_id_state, profile_display, status_display, chatbot, download_button],
    )

    send_button.click(
        on_send,
        inputs=[message_input, session_id_state, chatbot],
        outputs=[message_input, chatbot, profile_display, status_display, download_button],
    )
    message_input.submit(
        on_send,
        inputs=[message_input, session_id_state, chatbot],
        outputs=[message_input, chatbot, profile_display, status_display, download_button],
    )


def main() -> None:
    demo.launch()


if __name__ == "__main__":
    main()
