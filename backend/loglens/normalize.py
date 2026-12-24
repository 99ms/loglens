import hashlib
import ipaddress
import json
import re
from datetime import UTC, datetime

from .models import ERROR_LEVELS, LEVELS

_SECRET = re.compile(
    r"""(?ix)(?P<key>["']?\b(?:authorization|password|passwd|api[-_ ]?key|access[-_ ]?token|"""
    r"""refresh[-_ ]?token|client[-_ ]?secret|token)\b["']?\s*[:=]\s*)"""
    r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|(?:bearer|basic)\s+[^\s,;]+|[^\s,;&}]+)"""
)
_SECRET_KEY = re.compile(
    r"(?i)^(?:authorization|password|passwd|api[-_ ]?key|access[-_ ]?token|"
    r"refresh[-_ ]?token|client[-_ ]?secret|token)$"
)
_UUID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
_TIMESTAMP = re.compile(r"\b\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?")
_ADDRESS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?<![\w:])[\da-f:]*:[\da-f:]+", re.I)
_DYNAMIC_ID = re.compile(
    r"\b((?:request|trace|user|job|order|customer|record)[ _-]?id|request|job)"
    r"(\s*(?:[:=#]\s*|\s))([a-z0-9_-]*\d[a-z0-9_-]*)\b",
    re.I,
)
_TEXT = re.compile(
    r"^(?:(?P<timestamp>\d{4}-\d\d-\d\d[T ]\S+)\s+)?"
    r"\[?(?P<level>TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)\]?"
    r"(?:\s+|:\s*)(?P<message>.+)$",
    re.I,
)
_ALIASES = {
    "timestamp": ("timestamp", "time", "@timestamp"),
    "severity": ("severity", "level", "loglevel"),
    "message": ("message", "msg", "event"),
    "service": ("service", "source", "logger"),
    "environment": ("environment", "env"),
    "exception_type": ("exception_type", "error_type"),
    "stack_trace": ("stack_trace", "stacktrace", "stack"),
    "request_id": ("request_id", "requestId", "trace_id"),
}
_MAX_RECORD = 65536


def safe_text(value):
    return _SECRET.sub(lambda match: match["key"] + '"[REDACTED]"', value)


def scrub(value):
    if isinstance(value, str):
        return safe_text(value)
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SECRET_KEY.fullmatch(key) else scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def parse_time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = value / 1000 if abs(value) >= 1e11 else value
        return datetime.fromtimestamp(seconds, UTC), False
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        assumed = parsed.tzinfo is None
        return parsed.replace(tzinfo=UTC) if assumed else parsed.astimezone(UTC), assumed
    raise ValueError("Invalid timestamp")


def _address(match):
    try:
        ipaddress.ip_address(match[0])
    except ValueError:
        return match[0]
    return "<ip>"


def fingerprint(message, exception_type=None, stack_trace=None):
    value = _UUID.sub("<uuid>", _TIMESTAMP.sub("<time>", message))
    value = _ADDRESS.sub(_address, value)
    value = _DYNAMIC_ID.sub(r"\1\2<id>", value)
    frames = []
    for line in (stack_trace or "").splitlines():
        line = line.strip()
        if line.startswith(("at ", "File ", "#")):
            line = re.sub(r", line \d+|:\d+(?=[:)\s]|$)", "", line)
            frames.append(line)
        if len(frames) == 3:
            break
    canonical = [" ".join(value.lower().split()), (exception_type or "").strip().lower(), frames]
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=False).encode()).hexdigest()


def normalize(entry, *, now, redact=True):
    if not isinstance(entry, (dict, str)):
        raise ValueError("Expected a log object or a plain-text line")
    if redact:
        entry = scrub(entry)
    original = (
        entry if isinstance(entry, str) else json.dumps(entry, ensure_ascii=False, allow_nan=False)
    )
    if len(original.encode()) > _MAX_RECORD or "\x00" in original or "\\u0000" in original:
        raise ValueError("Record exceeds 64 KiB or contains NUL")
    inferred = {}
    if isinstance(entry, str):
        match = _TEXT.fullmatch(entry.strip())
        entry = (
            {key: value for key, value in match.groupdict().items() if value}
            if match
            else {"message": entry}
        )
        if match:
            inferred.update({key: "parsed from text" for key in ("severity", "message")})
    data = {
        field: next((entry[key] for key in keys if entry.get(key) not in (None, "")), None)
        for field, keys in _ALIASES.items()
    }
    if not isinstance(data["message"], str) or not data["message"].strip():
        raise ValueError("A non-empty message is required")
    for field in (
        "severity",
        "service",
        "environment",
        "exception_type",
        "stack_trace",
        "request_id",
    ):
        if data[field] is not None and not isinstance(data[field], str):
            raise ValueError(f"{field} must be a string")
        if data[field] and field != "stack_trace" and len(data[field]) > 256:
            raise ValueError(f"{field} exceeds 256 characters")
    severity = (data["severity"] or "").strip().upper()
    severity = {"WARN": "WARNING", "FATAL": "CRITICAL", "ERR": "ERROR"}.get(severity, severity)
    if severity not in LEVELS:
        inferred["severity"] = "missing" if not severity else "unrecognized"
        severity = "UNKNOWN"
    data["severity"] = severity
    if data["timestamp"] is None:
        data["timestamp"] = now
        inferred["timestamp"] = "ingestion time (missing)"
    else:
        try:
            data["timestamp"], assumed = parse_time(data["timestamp"])
        except (ValueError, OverflowError, OSError):
            raise ValueError("Invalid timestamp. Use ISO 8601 or Unix time.") from None
        if assumed:
            inferred["timestamp"] = "UTC assumed (no offset supplied)"
    metadata = entry.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")
    extras = {
        key: val
        for key, val in entry.items()
        if key not in {"metadata", *(key for keys in _ALIASES.values() for key in keys)}
    }
    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {
        **data,
        "metadata": json.dumps({**extras, **metadata}, allow_nan=False),
        "original": original,
        "inferred": json.dumps(inferred),
        "dedupe": hashlib.sha256(canonical.encode()).hexdigest(),
        "fingerprint": fingerprint(data["message"], data["exception_type"], data["stack_trace"])
        if severity in ERROR_LEVELS
        else None,
    }
