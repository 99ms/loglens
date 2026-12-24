from datetime import UTC, datetime
from io import BytesIO

import pytest

from loglens.normalize import fingerprint, normalize
from loglens.parsers import records


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        ("a.json", b'[{"message":"hello"}]', {"message": "hello"}),
        ("a.jsonl", b'{"message":"hello"}\n', {"message": "hello"}),
        ("a.csv", b'message,level\r\n"hello",INFO\r\n', {"message": "hello", "level": "INFO"}),
        ("a.txt", b"hello\r\n", "hello"),
        ("a.log", b"hello\n", "hello"),
    ],
)
def test_supported_files(filename, content, expected):
    rows = list(records(BytesIO(content), filename))
    assert len(rows) == 1
    assert rows[0][1:] == (expected, None)


def test_malformed_and_invalid_files():
    rows = list(records(BytesIO(b'bad\n{"message":"ok"}\n'), "items.jsonl"))
    assert rows[0][2] == "Invalid JSON"
    assert rows[1][1] == {"message": "ok"}
    with pytest.raises(ValueError):
        list(records(BytesIO(b"hey"), "items.exe"))
    with pytest.raises(ValueError):
        list(records(BytesIO(b"\xff"), "items.log"))


def test_normalization_and_redaction():
    now = datetime.now(UTC)
    row = normalize(
        {
            "time": "2026-01-01T08:00:00+05:30",
            "level": "fatal",
            "message": "Authorization: Bearer avoid-logging-this",
            "metadata": {"api_key": "very secret", "user": 42},
        },
        now=now,
    )
    assert row["timestamp"] == datetime(2026, 1, 1, 2, 30, tzinfo=UTC)
    assert row["severity"] == "CRITICAL"
    assert row["fingerprint"]
    assert "avoid-logging-this" not in row["original"]
    assert "very secret" not in row["metadata"]
    unknown = normalize("plain line", now=now)
    assert unknown["timestamp"] == now
    assert unknown["severity"] == "UNKNOWN"
    assert unknown["service"] is None
    assert "ingestion time" in unknown["inferred"]


def test_fingerprint_groups_volatile_context_and_stack_line_numbers():
    left = "Request 92351 failed at 2026-01-01T08:00:00Z from 10.2.0.1 (19fe233a-5d9d-4ab4-bf01-1aae0d712abc)"
    right = "Request 10035 failed at 2026-02-02T10:00:00Z from 192.168.1.1 (94a08e79-2150-4b6d-ba57-00c8c30bfe9e)"
    assert fingerprint(left, "Timeout", 'File "/app/main.py", line 1, in run') == fingerprint(
        right, "Timeout", 'File "/app/main.py", line 99, in run'
    )


def test_fingerprint_preserves_semantic_numbers_exception_and_frames():
    f = fingerprint("Upstream returned HTTP 500", "HttpError", "at route (api.js:12:4)")
    assert f != fingerprint("Upstream returned HTTP 502", "HttpError", "at route (api.js:13:1)")
    assert f != fingerprint("Upstream returned HTTP 500", "OtherError", "at route (api.js:13:1)")
    assert f != fingerprint("Upstream returned HTTP 500", "HttpError", "at auth (api.js:13:1)")
