"""Create an isolated migrated PostgreSQL schema and inject a controllable model."""

from collections import deque
from os import environ
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import Settings
from app.core.security import PASSWORDS
from app.db.session import Database
from app.llm.client import LlmUnavailable
from app.main import create_app
from scripts.seed import seed_company

TEST_PASSWORD = token_urlsafe(16)
ROOT = Path(__file__).resolve().parents[1]


class FakeModel:
    def __init__(self):
        self.chat_steps = deque()
        self.extraction_steps = deque()
        self.chat_prompts = []
        self.extraction_prompts = []

    def chat(self, prompt):
        self.chat_prompts.append(prompt)
        return take(self.chat_steps)

    def extract(self, prompt):
        self.extraction_prompts.append(prompt)
        return take(self.extraction_steps)

    def close(self):
        self.chat_steps.clear()
        self.extraction_steps.clear()


def take(steps):
    value = steps.popleft() if steps else LlmUnavailable(unconfigured=True)
    if isinstance(value, Exception):
        raise value
    return value


@pytest.fixture(scope="session")
def postgres_url():
    value = environ.get("TEST_DATABASE_URL")
    if not value:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")
    url = make_url(value)
    schema = f"bayan_test_{uuid4().hex}"
    engine = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
    with engine.connect() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
    scoped_url = url.update_query_dict({"options": f"-c search_path={schema},public"})
    target = scoped_url.render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", target)
        patch.setenv("JWT_SECRET", token_urlsafe(48))
        patch.setenv("GEMINI_API_KEY", "")
        patch.setenv("GEMINI_MODEL", "")
        alembic = Config(str(ROOT / "alembic.ini"))
        command.upgrade(alembic, "head")
        database = Database(target)
        hashed = PASSWORDS.hash(TEST_PASSWORD)
        with database.system() as session:
            for slug in ("copper", "nile"):
                seed_company(session, slug, hashed)
        database.engine.dispose()
        try:
            yield target
        finally:
            with engine.connect() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
            engine.dispose()


@pytest.fixture
def model():
    return FakeModel()


@pytest.fixture
def embedder():
    return None


@pytest.fixture
def api(postgres_url, model, embedder, tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=postgres_url,
        jwt_secret=token_urlsafe(48),
        storage_root=tmp_path,
        llm_max_retries=0,
        extraction_max_attempts=1,
        upload_max_mb=1,
    )
    with TestClient(create_app(settings, model, embedder=embedder)) as client:
        yield client


@pytest.fixture
def login(api):
    def headers(account="owner@copper.demo"):
        response = api.post("/auth/login", json={"email": account, "password": TEST_PASSWORD})
        assert response.status_code == 200, response.text
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    return headers
