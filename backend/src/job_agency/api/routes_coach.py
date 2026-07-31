"""FastAPI routes for the career coach feature.

SessionNotFoundError/ProfileNotReadyError are mapped to HTTP responses by
the exception handlers registered in main.py, so routes just call the
service layer directly.
"""

from fastapi import APIRouter, Response, UploadFile
from pydantic import BaseModel

from job_agency import config
from job_agency.career_coach import service
from job_agency.career_coach.session_snapshot import SessionSnapshot

router = APIRouter(prefix="/coach", tags=["career-coach"])


class ReplyRequest(BaseModel):
    message: str


@router.post("/sessions", response_model=SessionSnapshot)
def create_session(file: UploadFile) -> SessionSnapshot:
    content = file.file.read().decode("utf-8")
    return service.start_session(content)


@router.post("/sessions/{session_id}/reply", response_model=SessionSnapshot)
def reply(session_id: str, body: ReplyRequest) -> SessionSnapshot:
    return service.reply_to_session(session_id, body.message)


@router.get("/sessions/{session_id}", response_model=SessionSnapshot)
def get_session(session_id: str) -> SessionSnapshot:
    return service.get_snapshot(session_id)


@router.get("/sessions/{session_id}/download")
def download(session_id: str) -> Response:
    content = service.get_final_profile(session_id)
    return Response(
        content=content,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f"attachment; filename={config.NEW_PROFILE_FILENAME}"
        },
    )
