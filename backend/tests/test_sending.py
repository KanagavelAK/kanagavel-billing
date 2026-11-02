import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.mail.sender import MailError
from tests.conftest import FakeMailer
from tests.test_bills import KA, TN, _bill, _company

PDF = b"%PDF-1.4 signed bill scan"
JPG = b"\xff\xd8\xff\xe0 photo of signed bill"


@pytest.fixture
def tn(logged_in: TestClient) -> int:
    return _company(logged_in, {**TN, "contact_name": "Ravi", "email": "manager@example.com"})


@pytest.fixture
def gmail(logged_in: TestClient) -> TestClient:
    response = logged_in.put(
        "/api/email-settings",
        json={"gmail_address": "Owner@Gmail.com", "app_password": "abcd efgh ijkl mnop"},
    )
    assert response.status_code == 200, response.text
    return logged_in


def _upload(client: TestClient, bill_id: int, name: str = "scan.pdf", data: bytes = PDF):
    return client.post(f"/api/bills/{bill_id}/signed-copy", files={"file": (name, data)})


# --- Gmail page ---------------------------------------------------------------------


def test_email_settings_saved_in_the_app(logged_in: TestClient, settings: Settings) -> None:
    settings.smtp_username = settings.smtp_password = ""  # nothing in .env
    assert logged_in.get("/api/email-settings").json()["configured"] is False
    assert logged_in.get("/api/setup/status").json()["email_configured"] is False

    saved = logged_in.put(
        "/api/email-settings",
        json={"gmail_address": "owner@gmail.com", "app_password": "abcd efgh ijkl mnop"},
    ).json()
    assert saved == {
        "configured": True,
        "source": "app",
        "gmail_address": "owner@gmail.com",
        "from_name": "Demo Enterprises",  # defaults to the business name
        "has_password": True,
    }
    assert logged_in.get("/api/setup/status").json()["email_configured"] is True

    # Saving again without a password keeps the saved one.
    kept = logged_in.put("/api/email-settings", json={"gmail_address": "owner@gmail.com"}).json()
    assert kept["has_password"] is True

    assert logged_in.delete("/api/email-settings").status_code == 204
    assert logged_in.get("/api/email-settings").json()["configured"] is False


def test_first_save_needs_the_app_password(logged_in: TestClient) -> None:
    response = logged_in.put("/api/email-settings", json={"gmail_address": "owner@gmail.com"})
    assert response.status_code == 422


def test_test_email_goes_to_the_recovery_email(gmail: TestClient, mailer: FakeMailer) -> None:
    response = gmail.post("/api/email-settings/test")
    assert response.status_code == 200
    assert mailer.sent[-1].to == "owner@example.com"


def test_gmail_errors_are_explained(gmail: TestClient, mailer: FakeMailer, monkeypatch) -> None:
    def fail(email):
        raise MailError(
            "Gmail did not accept the login. Check the Gmail address and the App Password"
        )

    monkeypatch.setattr(mailer, "send", fail)
    response = gmail.post("/api/email-settings/test")
    assert response.status_code == 502
    assert "App Password" in response.json()["detail"]


# --- Signed copy ----------------------------------------------------------------------


def test_upload_view_replace_remove(logged_in: TestClient, tn: int, settings: Settings) -> None:
    bill = _bill(logged_in, tn)
    assert _upload(logged_in, bill["id"]).status_code == 200
    pdf_file = (
        settings.data_dir / "2025/Signed Copies/M-S.Sample Traders/001-M-S.Sample Traders-001.pdf"
    )
    assert pdf_file.read_bytes() == PDF

    detail = logged_in.get(f"/api/bills/{bill['id']}").json()
    assert detail["signed_copy_name"] == "001-M-S.Sample Traders-001.pdf"
    assert detail["signed_copy_location"].startswith("D:\\KanagavelData\\2025\\Signed Copies\\")
    view = logged_in.get(f"/api/bills/{bill['id']}/signed-copy")
    assert (view.content, view.headers["content-type"]) == (PDF, "application/pdf")

    assert _upload(logged_in, bill["id"], "photo.jpeg", JPG).status_code == 200  # replace
    assert not pdf_file.exists()
    assert pdf_file.with_suffix(".jpg").read_bytes() == JPG

    assert logged_in.delete(f"/api/bills/{bill['id']}/signed-copy").status_code == 204
    assert not pdf_file.with_suffix(".jpg").exists()
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["signed_copy_name"] == ""


@pytest.mark.parametrize(
    ("name", "data"), [("scan.docx", PDF), ("scan.pdf", b"not really a pdf"), ("scan.png", JPG)]
)
def test_upload_rejects_wrong_files(logged_in: TestClient, tn: int, name: str, data: bytes) -> None:
    bill = _bill(logged_in, tn)
    assert _upload(logged_in, bill["id"], name, data).status_code == 400


def test_signed_copy_follows_the_bill_to_another_company(
    logged_in: TestClient, tn: int, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    _upload(logged_in, bill["id"])
    ka = _company(logged_in, KA)
    body = {"company_id": ka, "bill_date": "2026-03-02", "items": bill["items"]}
    body["items"] = [
        {"description": i["description"], "amount": i["amount"]} for i in bill["items"]
    ]
    assert logged_in.put(f"/api/bills/{bill['id']}", json=body).status_code == 200
    moved = settings.data_dir / (
        "2025/Signed Copies/M-S.Example Packaging LLP/001-M-S.Example Packaging LLP-001.pdf"
    )
    assert moved.read_bytes() == PDF
    assert not (settings.data_dir / "2025/Signed Copies/M-S.Sample Traders").exists()


def test_deleting_the_bill_removes_its_signed_copy(
    logged_in: TestClient, tn: int, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    _upload(logged_in, bill["id"])
    assert logged_in.delete(f"/api/bills/{bill['id']}").status_code == 204
    assert not (settings.data_dir / "2025/Signed Copies").exists() or not any(
        (settings.data_dir / "2025/Signed Copies").rglob("*.pdf")
    )


# --- Emailing the bill ----------------------------------------------------------------


def test_email_draft_uses_the_company_manager(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    draft = logged_in.get(f"/api/bills/{bill['id']}/email-draft").json()
    assert draft["to"] == "manager@example.com"
    assert draft["subject"] == "Invoice 001 dated 02/03/2026 - Demo Enterprises"
    assert draft["body"] == (
        "Dear Sir\n"
        "As I'm hereby sending the copy of bill in a attachment file\n"
        "Please refer the same\n"
        "Thanking you\n"
        "With regards\n"
        "Krishnamoorthi A\n"
    )


def test_send_signed_copy(gmail: TestClient, tn: int, mailer: FakeMailer) -> None:
    bill = _bill(gmail, tn)
    _upload(gmail, bill["id"])
    response = gmail.post(
        f"/api/bills/{bill['id']}/email",
        json={
            "to": "manager@example.com",
            "cc": "accounts@example.com; boss@example.com",
            "subject": "Invoice 001",
            "body": "Please find attached.",
            "attach_excel": True,
        },
    )
    assert response.status_code == 200, response.text
    email = mailer.sent[-1]
    assert email.to == "manager@example.com"
    assert email.cc == ("accounts@example.com", "boss@example.com")
    assert [a.filename for a in email.attachments] == [
        "001-M-S.Sample Traders-001.pdf",
        "001-M-S.Sample Traders-001.xlsx",
    ]
    assert email.attachments[0].content == PDF
    log = gmail.get(f"/api/bills/{bill['id']}").json()["emails"]
    assert [(e["to"], e["attachments"]) for e in log] == [
        ("manager@example.com", "001-M-S.Sample Traders-001.pdf, 001-M-S.Sample Traders-001.xlsx")
    ]


def test_each_company_gets_its_own_bill(gmail: TestClient, tn: int, mailer: FakeMailer) -> None:
    ka = _company(gmail, {**KA, "email": "buyer@other.example.com"})
    for company_id in (tn, ka):
        bill = _bill(gmail, company_id)
        _upload(gmail, bill["id"])
        draft = gmail.get(f"/api/bills/{bill['id']}/email-draft").json()
        response = gmail.post(f"/api/bills/{bill['id']}/email", json=draft)
        assert response.status_code == 200, response.text
    assert [e.to for e in mailer.sent] == ["manager@example.com", "buyer@other.example.com"]

    sent = gmail.get("/api/sent-emails").json()
    assert [(s["bill_number"], s["to"]) for s in sent] == [
        ("002", "buyer@other.example.com"),
        ("001", "manager@example.com"),
    ]
    assert sent[0]["company_name"] != sent[1]["company_name"]


def test_send_needs_signed_copy_or_excel(gmail: TestClient, tn: int, mailer: FakeMailer) -> None:
    bill = _bill(gmail, tn)
    body = {"to": "manager@example.com", "subject": "Invoice", "body": "Hi"}
    no_scan = gmail.post(f"/api/bills/{bill['id']}/email", json=body)
    assert no_scan.status_code == 409
    assert "Upload the signed copy" in no_scan.json()["detail"]
    nothing = gmail.post(
        f"/api/bills/{bill['id']}/email", json={**body, "attach_signed_copy": False}
    )
    assert nothing.status_code == 422
    assert mailer.sent == []


def test_send_rejects_bad_addresses(gmail: TestClient, tn: int) -> None:
    bill = _bill(gmail, tn)
    _upload(gmail, bill["id"])
    body = {"to": "manager@example.com, not-an-email", "subject": "Invoice", "body": "Hi"}
    assert gmail.post(f"/api/bills/{bill['id']}/email", json=body).status_code == 422


def test_send_without_gmail_setup(logged_in: TestClient, tn: int, settings: Settings) -> None:
    settings.smtp_username = settings.smtp_password = ""
    bill = _bill(logged_in, tn)
    _upload(logged_in, bill["id"])
    body = {"to": "manager@example.com", "subject": "Invoice", "body": "Hi"}
    response = logged_in.post(f"/api/bills/{bill['id']}/email", json=body)
    assert response.status_code == 409
    assert "Gmail page" in response.json()["detail"]


def test_smtp_errors_become_plain_messages(monkeypatch) -> None:
    import smtplib

    from app.mail.sender import MailConfig, OutgoingEmail, SmtpMailer

    config = MailConfig("smtp.gmail.com", 587, "owner@gmail.com", "x", "Demo", "app")
    email = OutgoingEmail(to="a@example.com", subject="s", body="b")

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, **kwargs):
            pass

        def login(self, user, password):
            raise self.error

        def send_message(self, message):
            pass

    for error, expected in [
        (smtplib.SMTPAuthenticationError(535, b"bad"), "did not accept the login"),
        (smtplib.SMTPServerDisconnected("closed"), "closed the connection"),
        (OSError("no network"), "Could not reach Gmail"),
    ]:
        FakeSMTP.error = error
        monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
        with pytest.raises(MailError, match=expected):
            SmtpMailer(config).send(email)


def test_email_address_as_sender_name_becomes_the_business_name(logged_in: TestClient) -> None:
    """Customers see this as the sender."""
    saved = logged_in.put(
        "/api/email-settings",
        json={
            "gmail_address": "owner@gmail.com",
            "app_password": "abcdabcdabcdabcd",
            "from_name": "owner@gmail.com",
        },
    ).json()
    assert saved["from_name"] == "Demo Enterprises"
