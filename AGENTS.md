# LogLens development
Use Python 3.12, PostgreSQL 16 and Node 22. Keep API routes, normalization, persistence and background evaluation in the same backend package. Scope project operations to the authenticated owner. Treat all log content as untrusted.
Use Alembic for schema changes. Run backend tests with pytest against a disposable PostgreSQL database and frontend checks with npm run check and npm test. Run Playwright against the Compose stack. See README.md for commands and environment variables.
