# Architecture

LogLens is a modular monolith. The API, background worker, benchmark, and demo tool share Python modules. PostgreSQL holds all durable application state. The frontend is built into static assets and uses the API on the same origin.

```mermaid
flowchart LR
    Browser --> Nginx
    Collector --> Nginx
    Nginx --> React[React assets]
    Nginx --> API[FastAPI API]
    API --> PG[(PostgreSQL)]
    Worker[Polling worker] --> PG
    CLI[Demo and benchmark CLI] --> PG
```

```mermaid
flowchart LR
    Source[File or API request] --> Auth[Session or project key]
    Auth --> Parse[Bounded parsing]
    Parse --> Redact[Optional credential redaction]
    Redact --> Normalize[Normalize and mark inferred fields]
    Normalize --> Fingerprint[Compute error fingerprint and dedupe digest]
    Fingerprint --> Insert[Batch insert with unique project digest]
    Insert --> Summary[Accepted, duplicate and rejected counts]
```

```mermaid
flowchart LR
    Error[Error or critical log] --> Message[Replace volatile message values]
    Error --> Stack[Extract up to three stable stack frames]
    Error --> Type[Normalize exception type]
    Message --> Tuple[Canonical tuple]
    Stack --> Tuple
    Type --> Tuple
    Tuple --> Fingerprint[Stable fingerprint]
```

```mermaid
flowchart LR
    Worker --> Lock[Acquire project transaction lock]
    Lock --> Data[Read recent and historical windows]
    Data --> Rules[Evaluate thresholds, novelty and recurrence]
    Rules --> Suppress[Filter by evidence and cooldown]
    Suppress --> Alert[Persist explanatory alert]
    Alert --> Incident[Optionally link or create an incident]
```

```mermaid
erDiagram
    ACCOUNTS ||--o{ SESSIONS : uses
    ACCOUNTS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ INGESTION_KEYS : scopes
    PROJECTS ||--o{ LOGS : contains
    PROJECTS ||--o{ INCIDENTS : tracks
    PROJECTS ||--o{ ALERTS : detects
    LOGS ||--o{ INCIDENT_LOGS : links
    INCIDENTS ||--o{ INCIDENT_LOGS : references
    INCIDENTS ||--o{ ACTIVITY : records
    INCIDENTS |o--o{ ALERTS : follows
```

## Engineering decisions

| Area | Decision and trade-off |
| --- | --- |
| Persistence | Explicit Alembic SQL migrations provide reviewable PostgreSQL DDL. SQLAlchemy Core and bound SQL implement database access. Migrations are maintained by hand. |
| Ownership | API project dependencies resolve the project against the authenticated owner. Composite foreign keys protect log-to-incident relationships independently of the API. |
| Sessions | Random server-side sessions allow revocation. Tokens are stored as digests and expire after seven days. Mutations verify a session-derived CSRF token. PostgreSQL is queried on authenticated requests to honor revocations. |
| Ingestion | Each upload commits as one transaction. Records are inserted in chunks and duplicates are skipped using the project-scoped normalized input digest. Broken file structure aborts the upload. Record-level failures can be skipped. |
| Search | A generated tsvector and a GIN index support web-search syntax. Project-prefixed B-tree indexes support filtered scans, time ordering, and error groups. |
| Fingerprints | Volatile values and stack line numbers are normalized. Numeric codes, exception types and meaningful frames remain part of the grouping. Application conventions can still produce false splits or collisions. |
| Analytics | Aggregates are computed from stored records at request time. Date ranges use inclusive start and exclusive end. Previous metrics use an equal-length period. |
| Worker | Project row locks serialize rule evaluation across worker processes. Alerts and incidents commit together. Alert evidence and cooldown suppress duplicates. Retention batches delete at most 10,000 logs per project per iteration. |
| Incident history | Updates, resolutions and internal notes append activity. Retention removes related-log links via foreign keys while preserving the activity and resolution fields. |
