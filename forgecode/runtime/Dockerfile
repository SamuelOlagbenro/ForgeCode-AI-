FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONNOUSERSITE=1

# Install pinned testing and code-quality tools.
RUN python -m pip install --no-cache-dir --only-binary=:all: \
    pytest==8.4.2 \
    ruff==0.14.4

# Create a dedicated non-root execution user.
RUN groupadd --gid 65532 forgecode \
    && useradd \
       --uid 65532 \
       --gid 65532 \
       --no-create-home \
       --shell /usr/sbin/nologin \
       forgecode

WORKDIR /workspace

USER 65532:65532