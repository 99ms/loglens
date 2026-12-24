"""Names shared by query and migration tooling."""

from sqlalchemy import MetaData

metadata = MetaData()
LEVELS = ("TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNKNOWN")
ERROR_LEVELS = ("ERROR", "CRITICAL")
