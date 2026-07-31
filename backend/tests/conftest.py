import pytest

from job_agency import config
from job_agency.db import init_db


@pytest.fixture
def temp_env(tmp_path, monkeypatch):
    """Point the DB and resources dir at a throwaway location for this test."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "RESOURCES_DIR", tmp_path / "resources")
    init_db()
    yield
