import hashlib
import importlib
import importlib.util

from sqlalchemy import select

from coastal_web.database import metadata, user_sessions, users
from coastal_web.database import create_database_engine


def _auth_module():
    spec = importlib.util.find_spec("coastal_web.auth")
    assert spec is not None, "다중 사용자 인증 모듈이 필요합니다."
    return importlib.import_module("coastal_web.auth")


def _service():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    metadata.create_all(engine)
    service = _auth_module().AuthService(engine, secret_key="test-secret")
    return engine, service


def test_auth_service_stores_password_and_session_as_hashes():
    engine, service = _service()
    created = service.create_user("coastal-user", "very-long-password", role="user")

    login = service.login("coastal-user", "very-long-password", ip_address="127.0.0.1")

    assert login is not None
    assert login["user"] == {
        "id": created["id"],
        "username": "coastal-user",
        "role": "user",
    }
    assert service.authenticate(login["session_token"])["id"] == created["id"]
    assert service.validate_csrf(login["session_token"], login["csrf_token"]) is True
    with engine.connect() as connection:
        password_hash = connection.scalar(
            select(users.c.password_hash).where(users.c.id == created["id"])
        )
        token_hash = connection.scalar(select(user_sessions.c.token_hash))
    assert password_hash != "very-long-password"
    assert token_hash == hashlib.sha256(login["session_token"].encode()).hexdigest()


def test_auth_service_rejects_wrong_password_and_revoked_session():
    _engine, service = _service()
    service.create_user("admin-user", "correct-password", role="admin")

    assert service.login("admin-user", "wrong-password") is None
    login = service.login("admin-user", "correct-password")
    assert login["user"]["role"] == "admin"
    assert service.logout(login["session_token"]) is True
    assert service.authenticate(login["session_token"]) is None
    assert service.logout(login["session_token"]) is False


def test_auth_service_rejects_csrf_token_from_another_session():
    _engine, service = _service()
    service.create_user("user-1", "password-1")
    service.create_user("user-2", "password-2")
    first = service.login("user-1", "password-1")
    second = service.login("user-2", "password-2")

    assert service.validate_csrf(first["session_token"], second["csrf_token"]) is False
