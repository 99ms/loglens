FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && useradd --uid 10001 --create-home loglens
COPY alembic.ini .
COPY migrations migrations
COPY loglens loglens
USER loglens
EXPOSE 8000
