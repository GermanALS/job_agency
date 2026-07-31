"""FastAPI application entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from job_agency.api.routes_coach import router as coach_router
from job_agency.career_coach.crew import CoachGenerationError
from job_agency.career_coach.service import ProfileNotReadyError, SessionNotFoundError
from job_agency.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="Job Agency", lifespan=lifespan)
app.include_router(coach_router)


@app.exception_handler(SessionNotFoundError)
def _session_not_found(request: Request, exc: SessionNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "session not found"})


@app.exception_handler(ProfileNotReadyError)
def _profile_not_ready(request: Request, exc: ProfileNotReadyError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "final profile not ready yet"})


@app.exception_handler(CoachGenerationError)
def _generation_failed(request: Request, exc: CoachGenerationError) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "the career coach failed to generate a response, please try again"},
    )


def main() -> None:
    import uvicorn

    uvicorn.run("job_agency.main:app", host="0.0.0.0", port=8000, reload=True)
