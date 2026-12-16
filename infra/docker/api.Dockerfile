FROM mirror.gcr.io/library/python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
# FFmpeg: проверка готовых роликов (ffprobe) и пробная генерация без денег.
# libpango*, libharfbuzz-subset0: WeasyPrint собирает PDF разбора на A4.
# libgl1, libegl1, libgles2 и libglib2.0-0: MediaPipe тянет полную сборку OpenCV, ей нужны эти библиотеки (разбор по фото).
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgl1 libegl1 libgles2 libglib2.0-0 libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY main.py worker.py ./
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen --no-dev && useradd --system --uid 10001 app
USER app
# XDG_CACHE_HOME: у пользователя app нет домашней папки, fontconfig не мог сохранить кэш шрифтов
# и перечитывал их на каждом PDF («No writable cache directories»).
ENV PATH="/srv/.venv/bin:$PATH" MPLCONFIGDIR=/tmp/matplotlib XDG_CACHE_HOME=/tmp/cache
EXPOSE 8000
CMD ["python", "-m", "app.infrastructure.serve"]
