# Contributing

Run the development setup in the [README](README.md). Start with [AGENTS.md](AGENTS.md) and [ARCHITECTURE.md](ARCHITECTURE.md) for module boundaries and test commands.

Keep changes scoped. For API changes, verify authenticated access and project isolation. Use a disposable PostgreSQL database for integration tests. Add an Alembic revision for database changes and check upgrade and downgrade on a fresh test database. Run frontend format checks, type checks, unit tests and Playwright before proposing a release.

Use descriptive conventional commits. Refresh the lockfiles when updating dependencies. Python locks are generated from `requirements.txt` and `requirements-dev.txt` with pip-tools 7.7.0 on Python 3.12. Check Linux and Windows environment markers when regenerating the locks.
