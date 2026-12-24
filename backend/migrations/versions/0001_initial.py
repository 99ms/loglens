"""Initial LogLens schema."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    for statement in SCHEMA.strip().split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute("""
        DROP TABLE activity, incident_logs, alerts, incidents, logs,
        ingestion_keys, projects, sessions, accounts
    """)


SCHEMA = """
CREATE TABLE accounts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email varchar(254) NOT NULL UNIQUE,
    name varchar(100) NOT NULL,
    password_hash text NOT NULL
);
CREATE TABLE sessions (
    digest text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_expiry ON sessions (expires_at);
CREATE TABLE projects (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
    name varchar(100) NOT NULL,
    retention_days integer CHECK (retention_days IN (7,30,90)),
    redact boolean NOT NULL DEFAULT true,
    demo boolean NOT NULL DEFAULT false,
    rules jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX projects_owner ON projects (owner_id, created_at);
CREATE TABLE ingestion_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    digest text NOT NULL UNIQUE,
    name varchar(100) NOT NULL,
    prefix text NOT NULL,
    minute timestamptz,
    requests integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX keys_project ON ingestion_keys (project_id);
CREATE TABLE logs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    timestamp timestamptz NOT NULL,
    ingested_at timestamptz NOT NULL DEFAULT now(),
    severity text NOT NULL CHECK (
        severity IN ('TRACE','DEBUG','INFO','WARNING','ERROR','CRITICAL','UNKNOWN')
    ),
    message text NOT NULL,
    service text,
    environment text,
    exception_type text,
    stack_trace text,
    request_id text,
    metadata jsonb NOT NULL,
    original text NOT NULL,
    inferred jsonb NOT NULL,
    fingerprint text,
    dedupe text NOT NULL,
    search tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', coalesce(message,'') || ' ' || coalesce(service,'')
            || ' ' || coalesce(exception_type,'') || ' ' || coalesce(request_id,'')
            || ' ' || coalesce(stack_trace,''))
    ) STORED,
    UNIQUE (project_id, dedupe),
    UNIQUE (project_id, id)
);
CREATE INDEX logs_time ON logs (project_id, timestamp DESC, id DESC);
CREATE INDEX logs_severity ON logs (project_id, severity, timestamp DESC);
CREATE INDEX logs_service ON logs (project_id, service, timestamp DESC);
CREATE INDEX logs_environment ON logs (project_id, environment, timestamp DESC);
CREATE INDEX logs_exception ON logs (project_id, exception_type, timestamp DESC);
CREATE INDEX logs_fingerprint ON logs (project_id, fingerprint, timestamp DESC)
    WHERE fingerprint IS NOT NULL;
CREATE INDEX logs_search ON logs USING gin (search);
CREATE TABLE incidents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    title varchar(160) NOT NULL,
    description text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('WARNING','ERROR','CRITICAL')),
    status text NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Investigating','Resolved')),
    fingerprint text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    resolution_notes text,
    UNIQUE (project_id, id)
);
CREATE INDEX incidents_project ON incidents (project_id, updated_at DESC);
CREATE INDEX incidents_fingerprint ON incidents (project_id, fingerprint, resolved_at DESC);
CREATE TABLE alerts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    rule text NOT NULL,
    subject text NOT NULL,
    explanation text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX alerts_cooldown ON alerts (project_id, rule, subject, created_at DESC);
CREATE TABLE incident_logs (
    project_id uuid NOT NULL,
    incident_id uuid NOT NULL,
    log_id uuid NOT NULL,
    PRIMARY KEY (incident_id, log_id),
    FOREIGN KEY (project_id, incident_id) REFERENCES incidents (project_id, id) ON DELETE CASCADE,
    FOREIGN KEY (project_id, log_id) REFERENCES logs (project_id, id) ON DELETE CASCADE
);
CREATE INDEX incident_logs_log ON incident_logs (project_id, log_id);
CREATE TABLE activity (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES incidents ON DELETE CASCADE,
    actor text NOT NULL,
    kind text NOT NULL,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX activity_incident ON activity (incident_id, id);
"""
