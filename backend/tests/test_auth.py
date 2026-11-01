import re

from fastapi.testclient import TestClient

from app.auth.service import MAX_FAILED_LOGINS, MAX_RESET_EMAILS_PER_HOUR, mask_email
from app.core.config import Settings
from tests.conftest import SETUP, FakeClock, FakeMailer

LOGIN = {"username": SETUP["username"], "password": SETUP["password"]}


def _logout(client: TestClient) -> None:
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def _reset_token(mailer: FakeMailer) -> str:
    match = re.search(r"/reset-password\?token=(\S+)", mailer.sent[-1].body)
    assert match
    return match.group(1)


def test_login_and_logout(logged_in: TestClient) -> None:
    _logout(logged_in)
    response = logged_in.post("/api/auth/login", json={**LOGIN, "username": "OWNER "})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert logged_in.get("/api/auth/me").json()["username"] == "owner"


def test_wrong_password_and_unknown_user_give_same_error(logged_in: TestClient) -> None:
    _logout(logged_in)
    wrong_password = logged_in.post("/api/auth/login", json={**LOGIN, "password": "nope-nope"})
    wrong_user = logged_in.post("/api/auth/login", json={**LOGIN, "username": "nobody"})
    assert wrong_password.status_code == wrong_user.status_code == 401
    assert wrong_password.json() == wrong_user.json()


def test_locked_after_too_many_wrong_attempts(logged_in: TestClient, fake_clock: FakeClock) -> None:
    _logout(logged_in)
    for _ in range(MAX_FAILED_LOGINS - 1):
        assert logged_in.post("/api/auth/login", json={**LOGIN, "password": "x"}).status_code == 401
    assert logged_in.post("/api/auth/login", json={**LOGIN, "password": "x"}).status_code == 423
    locked = logged_in.post("/api/auth/login", json=LOGIN)  # even the right password
    assert locked.status_code == 423
    assert "15 minute" in locked.json()["detail"]

    fake_clock.advance(minutes=16)
    assert logged_in.post("/api/auth/login", json=LOGIN).status_code == 200


def test_forgot_password_full_flow(logged_in: TestClient, mailer: FakeMailer) -> None:
    other_device = TestClient(logged_in.app)
    other_device.cookies = logged_in.cookies  # same session, as if on another device
    _logout(logged_in)
    assert logged_in.post("/api/auth/login", json=LOGIN).status_code == 200

    response = logged_in.post("/api/auth/forgot-password", json={"identifier": "owner@example.com"})
    assert response.status_code == 200
    assert response.json()["message"] == "A reset link was sent to ow…@example.com."
    assert mailer.sent[-1].to == "owner@example.com"
    assert "http://localhost:8080/reset-password?token=" in mailer.sent[-1].body
    token = _reset_token(mailer)

    new_password = "brand-new-pass-2"
    response = logged_in.post(
        "/api/auth/reset-password", json={"token": token, "new_password": new_password}
    )
    assert response.status_code == 200
    assert logged_in.get("/api/auth/me").status_code == 401  # every session ended
    assert logged_in.post("/api/auth/login", json=LOGIN).status_code == 401
    login = logged_in.post("/api/auth/login", json={**LOGIN, "password": new_password})
    assert login.status_code == 200

    reuse = logged_in.post(
        "/api/auth/reset-password", json={"token": token, "new_password": "x" * 9}
    )
    assert reuse.status_code == 400


def test_unknown_identifier_says_so(logged_in: TestClient, mailer: FakeMailer) -> None:
    unknown = logged_in.post("/api/auth/forgot-password", json={"identifier": "who@example.com"})
    assert unknown.status_code == 404
    assert "No account" in unknown.json()["detail"]
    assert mailer.sent == []
    known = logged_in.post("/api/auth/forgot-password", json={"identifier": " OWNER "})
    assert known.status_code == 200
    assert len(mailer.sent) == 1


def test_masked_email() -> None:
    assert mask_email("kanagavel.sample@gmail.com") == "kana…le@gmail.com"
    assert mask_email("ab@example.com") == "ab…@example.com"


def test_new_password_must_differ_from_current(logged_in: TestClient, mailer: FakeMailer) -> None:
    same = {"current_password": LOGIN["password"], "new_password": LOGIN["password"]}
    response = logged_in.post("/api/auth/change-password", json=same)
    assert response.status_code == 409
    assert "same as your current password" in response.json()["detail"]

    logged_in.post("/api/auth/forgot-password", json={"identifier": "owner"})
    token = _reset_token(mailer)
    reset = {"token": token, "new_password": LOGIN["password"]}
    response = logged_in.post("/api/auth/reset-password", json=reset)
    assert response.status_code == 409
    assert "same as your current password" in response.json()["detail"]
    # The link still works for a different password.
    reset["new_password"] = "brand-new-pass-2"
    assert logged_in.post("/api/auth/reset-password", json=reset).status_code == 200


def test_reset_link_expires(
    logged_in: TestClient, mailer: FakeMailer, fake_clock: FakeClock
) -> None:
    logged_in.post("/api/auth/forgot-password", json={"identifier": "owner"})
    token = _reset_token(mailer)
    fake_clock.advance(minutes=31)
    response = logged_in.post(
        "/api/auth/reset-password", json={"token": token, "new_password": "brand-new-pass-2"}
    )
    assert response.status_code == 400


def test_reset_emails_are_rate_limited(logged_in: TestClient, mailer: FakeMailer) -> None:
    for _ in range(MAX_RESET_EMAILS_PER_HOUR):
        response = logged_in.post("/api/auth/forgot-password", json={"identifier": "owner"})
        assert response.status_code == 200
    response = logged_in.post("/api/auth/forgot-password", json={"identifier": "owner"})
    assert response.status_code == 429
    assert len(mailer.sent) == MAX_RESET_EMAILS_PER_HOUR


def test_forgot_password_without_email_setup(logged_in: TestClient, settings: Settings) -> None:
    settings.smtp_password = ""
    response = logged_in.post("/api/auth/forgot-password", json={"identifier": "owner"})
    assert response.status_code == 503
    assert "reset-password.bat" in response.json()["detail"]


def test_change_password(logged_in: TestClient) -> None:
    wrong = logged_in.post(
        "/api/auth/change-password",
        json={"current_password": "wrong-one", "new_password": "another-pass-3"},
    )
    assert wrong.status_code == 400
    ok = logged_in.post(
        "/api/auth/change-password",
        json={"current_password": LOGIN["password"], "new_password": "another-pass-3"},
    )
    assert ok.status_code == 200
    assert logged_in.get("/api/auth/me").status_code == 200  # this session stays logged in
    _logout(logged_in)
    assert (
        logged_in.post("/api/auth/login", json={**LOGIN, "password": "another-pass-3"}).status_code
        == 200
    )


def test_change_recovery_email(logged_in: TestClient) -> None:
    response = logged_in.put(
        "/api/auth/recovery-email",
        json={"recovery_email": "new@example.com", "current_password": LOGIN["password"]},
    )
    assert response.status_code == 200
    assert logged_in.get("/api/auth/me").json()["recovery_email"] == "new@example.com"
