# API

Open `/api/docs` for FastAPI's interactive API or download `/api/openapi.json`. Browser endpoints use the session cookie and, for mutations, the `X-CSRF-Token` header with the value in the `loglens_csrf` cookie. The API does not enable cross-origin requests.

## Ingest

Send `POST /api/ingest/{project_id}`. Supply a project key in `Authorization: Bearer <key>` and set `Content-Type: application/json`. Use a single object, a plain string, or an array of up to `MAX_BATCH` objects or strings.

```json
{
  "timestamp": "2026-01-02T09:30:00Z",
  "severity": "ERROR",
  "message": "Upstream returned HTTP 502 for request 1234",
  "service": "gateway",
  "environment": "production",
  "exception_type": "UpstreamError",
  "request_id": "1234",
  "metadata": {"duration_ms": 133}
}
```

The summary includes `accepted`, `duplicates`, `rejected`, and up to 25 indexed `errors`. A successful response can contain rejected records. The API uses 401 for invalid or revoked keys, 413 for size limits, 422 for validation failures, and 429 for ingestion rate limits. Authenticated calls for other owners' projects return 404.

Missing timestamps use ingestion time and are flagged in `inferred`. Offset-free ISO timestamps are interpreted as UTC and flagged. Unrecognized or missing severity is recorded as `UNKNOWN`. Fields and nested metadata may be redacted before storage.

## Explore

Use `GET /api/projects/{project_id}/logs` with `q`, `severity`, `start`, `end`, `service`, `environment`, `exception_type`, `fingerprint`, `sort`, `page` and `limit`. Exports use `GET /api/projects/{project_id}/export/{csv|json}` with the same filters except pagination. Exported CSV cells that resemble spreadsheet formulas are prefixed with a single quote.

For manual uploads use `POST /api/projects/{project_id}/upload` with the multipart field `file`. JSON accepts an object or array. JSONL accepts one object per line. CSV requires a `message`, `msg`, or `event` header. Text accepts one event per non-empty line. The text parser recognizes an optional ISO timestamp and common severity prefixes.
