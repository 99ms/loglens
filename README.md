# LogLens

LogLens is a self-hosted workspace for searching application logs, spotting recurring failures, and carrying incidents through investigation and resolution.

![LogLens overview showing synthetic log activity, severity distribution, and recent incidents](docs/screenshots/overview.png)

[Log Explorer screenshot](docs/screenshots/explorer.png)

## Start with Docker

Install Docker with the Compose plugin, then run from the repository root. Copy `.env.example` to `.env` to change local defaults.

```sh
docker compose up --build
```

Open [LogLens](http://localhost:8080), register, and create a project. PostgreSQL uses a named volume. The API applies Alembic migrations before serving traffic. The [API reference](http://localhost:8080/api/docs), [OpenAPI schema](http://localhost:8080/api/openapi.json), [health endpoint](http://localhost:8080/api/health), and [readiness endpoint](http://localhost:8080/api/ready) are available through the proxy.

## Try the demonstration

Register first, then use your actual registration email. Each invocation creates a separate project labeled as demonstration data. The generator produces synthetic events across multiple services and environments with recent error spikes. Pin `--seed` and an offset-aware `--end` for identical generated records.

```sh
docker compose exec api python -m loglens.demo you@example.test --count 2400 --seed 42
```

Start with **Overview**, open an error group, inspect a representative log, and resolve an incident with a note. Use **Ingestion** to upload UTF-8 JSON, JSONL, CSV, LOG, and TXT files. Generate a scoped API key in **Project Settings** and use the deployment-specific examples in **Ingestion**.

```sh
curl -X POST "http://localhost:8080/api/ingest/$PROJECT_ID" \
  -H "Authorization: Bearer $LOGLENS_KEY" \
  -H "Content-Type: application/json" \
  --data '{"level":"ERROR","message":"Payment gateway timed out","service":"checkout","environment":"staging"}'
```

## Architecture

React and TypeScript use React Router, TanStack Query, Recharts, and Lucide. The FastAPI backend uses Pydantic, SQLAlchemy, Alembic, and PostgreSQL. The polling worker runs the same Python package. See [architecture](ARCHITECTURE.md) and [API examples](docs/API.md).

## Local development

Install PostgreSQL 16, Python 3.12, and Node 22. Create a database and role in your local PostgreSQL instance. Set `DATABASE_URL` (for example, `postgresql+psycopg://loglens:loglens-local@localhost:5432/loglens`) or the PostgreSQL environment variables below before starting the API and worker.

```sh
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
cd backend
python -m pip install -r requirements-dev.lock
alembic upgrade head
python -m uvicorn loglens.main:app --no-access-log
```

Run `python -m loglens.worker` from `backend/` in a second terminal with the same database configuration. Run the following from `frontend/` in a third terminal. Vite proxies requests to port 8000.

```sh
npm ci
npm run dev
```

Open [the development app](http://localhost:5173).

### Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Unset | SQLAlchemy PostgreSQL URL. Overrides individual connection settings. |
| `PGHOST`, `PGPORT` | localhost, 5432 | Local connection host and port. Compose supplies `db`. |
| `PGDATABASE`, `PGUSER`, `PGPASSWORD` | loglens, loglens, loglens-local | Local database credentials. |
| `POSTGRES_PASSWORD` | loglens-local | Password shared by Compose database and backend. |
| `SECURE_COOKIES` | false | Set to true behind HTTPS. |
| `PORT` | 8080 | Loopback port published by Compose. |
| `MAX_UPLOAD_BYTES` | 10485760 | File and API request size limit. Proxy also has a 256 MiB ceiling. |
| `MAX_BATCH` | 1000 | Maximum records per API call. |
| `INGEST_PER_MINUTE` | 120 | Fixed-window request limit per ingestion key. |
| `WORKER_INTERVAL` | 60 | Interval between worker evaluations in seconds. |

### Verify

Point backend tests at a disposable PostgreSQL database and run `alembic upgrade head`, `python -m pytest`, `ruff check .`, and `ruff format --check .` from `backend/`. From `frontend/`, run `npm run check`, `npm run format:check`, `npm test`, and `npm run build`. With the development app running, run `npx playwright install chromium` and `npm run e2e`. Set `PLAYWRIGHT_BASE_URL=http://127.0.0.1:8080` to test Compose instead.

Run `python -m loglens.benchmark --count 100000 --runs 20` from `backend/`. See [benchmark methodology and measurements](docs/BENCHMARK.md).

## Deployment

Configure a TLS-terminating reverse proxy in front of the loopback port, set a random `POSTGRES_PASSWORD` and `SECURE_COOKIES=true`, and restrict registration to trusted users at the network boundary. Keep the database, API, and Vite development server off public interfaces. If all traffic reaches Nginx from one proxy IP, configure trusted-proxy address forwarding or set authentication limits at the TLS proxy. Disable query-string logging for sensitive deployments and use [the security guide](SECURITY.md) for data-handling considerations.

Back up PostgreSQL before upgrades. To write a logical backup from a POSIX shell, use `docker compose exec -T db pg_dump -U loglens -Fc loglens > loglens.dump` and test restoring it into a separate database. Stop the worker during restore. Apply migrations explicitly with `docker compose exec api alembic upgrade head` when the API is running or with `docker compose run --rm api alembic upgrade head` during maintenance.

## Limits and future work

JSON arrays are decoded as a whole within the upload size limit. JSONL, CSV and text are read incrementally. Text format treats each line as a record. CSV rows are preserved as field objects. Full-text matching uses PostgreSQL's simple dictionary and token boundaries. Deep pagination uses indexed ordering with offsets, so later pages incur additional reads and can shift during active ingestion. Options lists show up to 200 values per field.

Log retention removes log associations while preserving incident timelines. Anomaly detection polls and uses stored rolling windows. It has no email or chat delivery and can miss late logs whose timestamps fall outside the current window. User accounts support password rotation and session revocation. Email verification and password recovery are outside v1. Future work includes cursor pagination, saved queries, and notification delivery.

Distributed processing, hosted deployments, and enterprise authentication are outside this release.

## License

[MIT](LICENSE).
