FROM python:3.12.16-alpine3.25@sha256:5d6f524024bca435ef0e1202bdc601fa883718491fc0a53bd139d08aeef2d419 AS build

ENV UV_PROJECT_ENVIRONMENT=/app/.venv

RUN apk add --no-cache uv=0.13.10-r0
WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

RUN uv sync --locked --no-dev

FROM python:3.12.16-alpine3.25@sha256:5d6f524024bca435ef0e1202bdc601fa883718491fc0a53bd139d08aeef2d419 AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN python -m pip uninstall --yes pip \
    && addgroup -S -g 10001 app \
    && adduser -S -u 10001 -G app -h /app app

WORKDIR /app

COPY --from=build --chown=10001:10001 /app/.venv /app/.venv
COPY --from=build --chown=10001:10001 /app/app /app/app
COPY --from=build --chown=10001:10001 /app/migrations /app/migrations
COPY --from=build --chown=10001:10001 /app/alembic.ini /app/alembic.ini

USER 10001:10001

EXPOSE 8000

CMD ["python", "-m", "app.runtime"]
