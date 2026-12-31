# Package the local API and migrations in a non-root container.
FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system --gid 10001 bayan \
    && useradd --system --uid 10001 --gid 10001 --no-create-home bayan \
    && install -d -o bayan -g bayan -m 0700 /data/invoices
COPY app app
COPY alembic alembic
COPY scripts scripts
COPY alembic.ini docker-entrypoint.sh ./
RUN sed -i 's/\r$//' docker-entrypoint.sh
USER bayan
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/app/docker-entrypoint.sh"]
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
