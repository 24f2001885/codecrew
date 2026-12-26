"""Round 1 tests for Astha's upload, queue, mail and scanning services."""

import struct
from io import BytesIO
from pathlib import Path

import pytest
from rq import Retry
from werkzeug.datastructures import FileStorage

import app.jobs.queue as queue_service
import app.services.scan as scan_service
from app.jobs.mail import send_mail_job
from app.services.private_files import save_private
from app.services.uploads import UploadError, save_upload


def make_pdf(content):
    """Create an in-memory PDF upload for testing."""
    return FileStorage(
        stream=BytesIO(content),
        filename="test.pdf",
        content_type="application/pdf",
    )


# ---------------------------------------------------------
# Upload-size tests
# ---------------------------------------------------------

@pytest.mark.parametrize("private", [False, True], ids=["public", "private"])
def test_upload_accepts_file_at_size_limit(app, tmp_path, private):
    app.config["MAX_FILE_BYTES"] = 6
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "public")
    app.config["PRIVATE_UPLOAD_FOLDER"] = str(tmp_path / "private")

    uploaded_file = make_pdf(b"%PDF-x")

    with app.app_context():
        if private:
            stored_name = save_private(
                uploaded_file, "requests", {".pdf"}
            )
            saved_path = tmp_path / "private" / "requests" / stored_name
        else:
            relative_path = save_upload(
                uploaded_file, "resumes", "pdf"
            )
            saved_path = (
                tmp_path / "public" / "resumes" / Path(relative_path).name
            )

    assert saved_path.is_file()


@pytest.mark.parametrize("private", [False, True], ids=["public", "private"])
def test_upload_rejects_file_over_size_limit(app, tmp_path, private):
    app.config["MAX_FILE_BYTES"] = 6
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "public")
    app.config["PRIVATE_UPLOAD_FOLDER"] = str(tmp_path / "private")

    uploaded_file = make_pdf(b"%PDF-xy")

    with app.app_context():
        with pytest.raises(UploadError):
            if private:
                save_private(
                    uploaded_file, "requests", {".pdf"}
                )
            else:
                save_upload(
                    uploaded_file, "resumes", "pdf"
                )


def test_upload_configuration_limits(app):
    assert app.config["MAX_FILE_BYTES"] == 5 * 1024 * 1024
    assert app.config["MAX_CONTENT_LENGTH"] == 25 * 1024 * 1024


# ---------------------------------------------------------
# Background queue tests
# ---------------------------------------------------------

def test_get_queue_does_not_connect_to_redis_in_testing(
    app, monkeypatch
):
    def unexpected_connection(*args, **kwargs):
        pytest.fail("Redis must not be contacted during testing.")

    monkeypatch.setattr(
        queue_service.Redis,
        "from_url",
        unexpected_connection,
    )

    with app.app_context():
        assert queue_service.get_queue() is None


def test_enqueue_executes_job_synchronously_in_testing(app):
    def add_numbers(first, second):
        return first + second

    with app.app_context():
        result = queue_service.enqueue(add_numbers, 10, 20)

    assert result == 30


def test_enqueue_propagates_job_failure_in_testing(app):
    def failing_job():
        raise ValueError("Test job failure")

    with app.app_context():
        with pytest.raises(ValueError, match="Test job failure"):
            queue_service.enqueue(failing_job)


def test_enqueue_configures_three_retries(app, monkeypatch):
    captured = {}

    class FakeQueue:
        def enqueue(self, job, *args, **kwargs):
            captured["job"] = job
            captured["args"] = args
            captured["kwargs"] = kwargs
            return "fake-job"

    fake_queue = FakeQueue()

    monkeypatch.setattr(
        queue_service,
        "get_queue",
        lambda: fake_queue,
    )

    # Simulate normal application mode without connecting to Redis.
    app.config["TESTING"] = False

    def sample_job(value):
        return value

    with app.app_context():
        result = queue_service.enqueue(sample_job, "hello")

    assert result == "fake-job"
    assert captured["job"] is sample_job
    assert captured["args"] == ("hello",)

    retry_policy = captured["kwargs"]["retry"]

    assert isinstance(retry_policy, Retry)
    assert retry_policy.max == 3
    assert retry_policy.intervals == [10, 30, 60]


# ---------------------------------------------------------
# Background mail tests
# ---------------------------------------------------------

def test_send_mail_job_success(app, monkeypatch):
    calls = []

    def fake_send_email(subject, recipients, text_body, html_body=None):
        calls.append((subject, recipients, text_body, html_body))
        return True

    monkeypatch.setattr(
        "app.services.mailer.send_email",
        fake_send_email,
    )

    with app.app_context():
        result = send_mail_job(
            "Test subject",
            ["test@example.com"],
            "Test message",
        )

    assert result is True
    assert len(calls) == 1


def test_send_mail_job_failure_raises_exception(app, monkeypatch):
    def failed_send_email(*args, **kwargs):
        return False

    monkeypatch.setattr(
        "app.services.mailer.send_email",
        failed_send_email,
    )

    with app.app_context():
        with pytest.raises(RuntimeError, match="Email delivery failed"):
            send_mail_job(
                "Test subject",
                ["test@example.com"],
                "Test message",
            )


# ---------------------------------------------------------
# Fake scanner tests
# ---------------------------------------------------------

def test_fake_scanner_returns_clean(app, tmp_path):
    test_file = tmp_path / "clean.pdf"
    test_file.write_bytes(b"%PDF-test")

    app.config["CLAMAV_FAKE_RESULT"] = "clean"

    with app.app_context():
        result = scan_service.scan(test_file)

    assert result == "clean"


def test_fake_scanner_returns_infected(app, tmp_path):
    test_file = tmp_path / "infected.pdf"
    test_file.write_bytes(b"%PDF-test")

    app.config["CLAMAV_FAKE_RESULT"] = "infected"

    with app.app_context():
        result = scan_service.scan(test_file)

    assert result == "infected"


def test_fake_scanner_rejects_invalid_result(app, tmp_path):
    test_file = tmp_path / "test.pdf"
    test_file.write_bytes(b"%PDF-test")

    app.config["CLAMAV_FAKE_RESULT"] = "unknown"

    with app.app_context():
        with pytest.raises(ValueError, match="Invalid fake scanner"):
            scan_service.scan(test_file)


def test_scanner_rejects_missing_file(app, tmp_path):
    missing_file = tmp_path / "missing.pdf"

    with app.app_context():
        with pytest.raises(FileNotFoundError):
            scan_service.scan(missing_file)


# ---------------------------------------------------------
# Mocked ClamAV protocol tests
# ---------------------------------------------------------

@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (b"stream: OK\n", "clean"),
        (b"stream: Test-Malware FOUND\n", "infected"),
    ],
)
def test_clamav_protocol_response(
    app, tmp_path, monkeypatch, response, expected
):
    test_file = tmp_path / "sample.pdf"
    file_content = b"%PDF-test-content"
    test_file.write_bytes(file_content)

    class FakeSocket:
        def __init__(self):
            self.sent_data = []
            self.response_sent = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def sendall(self, data):
            self.sent_data.append(data)

        def recv(self, size):
            if not self.response_sent:
                self.response_sent = True
                return response
            return b""

    fake_socket = FakeSocket()

    def fake_connection(address, timeout):
        assert address == ("localhost", 3310)
        return fake_socket

    monkeypatch.setattr(
        scan_service.socket,
        "create_connection",
        fake_connection,
    )

    with app.app_context():
        result = scan_service._clamav_scan(test_file)

    assert result == expected

    # Verify ClamAV command and file-transfer framing.
    assert fake_socket.sent_data[0] == b"nINSTREAM\n"
    assert fake_socket.sent_data[1] == struct.pack(
        "!I", len(file_content)
    )
    assert fake_socket.sent_data[2] == file_content
    assert fake_socket.sent_data[-1] == struct.pack("!I", 0)


def test_clamav_invalid_response_raises_error(
    app, tmp_path, monkeypatch
):
    test_file = tmp_path / "sample.pdf"
    test_file.write_bytes(b"%PDF-test")

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def sendall(self, data):
            pass

        def recv(self, size):
            return b"ERROR\n"

    monkeypatch.setattr(
        scan_service.socket,
        "create_connection",
        lambda *args, **kwargs: FakeSocket(),
    )

    with app.app_context():
        with pytest.raises(RuntimeError, match="ClamAV returned"):
            scan_service._clamav_scan(test_file)
