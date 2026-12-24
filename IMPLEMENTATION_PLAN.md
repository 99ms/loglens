# LogLens implementation

| Phase | Acceptance criteria | Status |
| --- | --- | --- |
| 1. Foundation | Document the repository layout, launch services, migrate PostgreSQL, and verify readiness. | All four Compose services reached healthy status on Docker Engine in a local Linux VM. |
| 2. Authentication and projects | Register, sign in and out, rotate passwords, reject invalid sessions and cross-project access, and revoke scoped keys. | Implemented and verified with PostgreSQL and browser tests. |
| 3. Ingestion | Parse supported files, normalize records, redact credentials, and report duplicates and failures. | Implemented and verified. |
| 4. Frontend and exploration | Switch projects, search and filter, inspect raw logs, and page results. | Implemented. Playwright covers the desktop journey and mobile navigation. |
| 5. Analytics | Compute real range totals, comparisons and grouped time series. Drill down into corresponding logs. | Implemented and verified against stored records. |
| 6. Error grouping | Group volatile variants without dropping meaningful exception context. | Implemented and covered by normalization and integration tests. |
| 7. Incidents | Create, investigate, resolve, reopen, link evidence and retain activity. | Implemented and verified. |
| 8. Anomalies | Evaluate explainable rules in the worker. Suppress duplicates and optionally create incidents. | Implemented and verified with repeated and historical evaluations. |
| 9. Data management | Export, confirm deletion, preserve incident history, and seed separate synthetic projects. | Implemented and verified with PostgreSQL and captured demo screens. |
| 10. Quality | Validate formatting, linting, types, test suites, benchmark and dependency advisories. | See README and benchmark report. |
| 11. Release | Provide screenshots, release docs, runnable containers and automated CI. | Built the Docker images and passed both Playwright workflows through the Compose reverse proxy. Hosted CI remains pending. |

## Current tasks and known issues

Docker Engine 29.5.2 and Compose v2.40.3 built and ran the stack in a local Alpine Linux VM because the Windows Docker Desktop engine could not start. The container check increased the API probe timeout from three to ten seconds and fixed the mobile Playwright test to wait for project navigation. Both browser tests passed with one worker and a 90-second test timeout on the emulated host. The Git directory was unavailable for initialization in the workspace.

Measurements and known product limits are recorded in [benchmark results](docs/BENCHMARK.md) and the [README](README.md). Engineering decisions and trade-offs are recorded in [architecture](ARCHITECTURE.md).
