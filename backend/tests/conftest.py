import os
from collections.abc import Iterator
from pathlib import Path

os.environ["SECRET_KEY"] = "test-only-secret-key-for-medopsis-tests-123456"
os.environ["GEMINI_API_KEY"] = "test-gemini-api-key"
os.environ["GEMINI_LIVE_MODEL"] = "gemini-3.8-live"
os.environ["YARNGPT_API_KEY"] = "test-yarngpt-api-key"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.database import Base, get_db
from app.main import app


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    database_path = tmp_path / "test.db"
    test_engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=test_engine)
    test_session = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def override_get_db():
        database = test_session()
        try:
            yield database
        finally:
            database.close()

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()
        test_engine.dispose()
