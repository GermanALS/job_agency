"""Paths and environment loading shared across the backend."""

from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

RESOURCES_DIR = REPO_ROOT / "resources"
DB_PATH = BACKEND_DIR / "job_agency.db"

NEW_PROFILE_FILENAME = "new_profile.md"

MAX_REVIEW_PASSES = 2
MAX_TURNS_PER_PASS = 10

load_dotenv(REPO_ROOT / ".env")
