# Slim multi-stage headless OrcaSlicer 2.5.5 Estimate API container
# Uses ubuntu:24.04 because OrcaSlicer's Linux AppImage targets Ubuntu 24.04 (glibc 2.38+).
# Strips GUI-only resources (~290 MB), unused Python/apt packages (numpy, xvfb, libfuse2,
# curl, pip), and extracts the AppImage at build time so no FUSE device is needed.

# ---------- Stage 1: Fetch/extract OrcaSlicer & build minimal Python venv ----------
FROM ubuntu:24.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    python3 \
    python3-pip \
    python3-venv \
    && rm -rf /var/lib/apt/lists/*

ARG ORCA_URL=https://github.com/OrcaSlicer/OrcaSlicer/releases/download/v2.5.5/OrcaSlicer_Linux_AppImage_Ubuntu2404_V2.5.5.AppImage
RUN mkdir -p /tmp/orca-dl /opt/orcaslicer \
    && curl -fsSL "$ORCA_URL" -o /tmp/orca-dl/OrcaSlicer.AppImage \
    && chmod +x /tmp/orca-dl/OrcaSlicer.AppImage \
    && cd /tmp/orca-dl \
    && ./OrcaSlicer.AppImage --appimage-extract >/dev/null \
    && mv squashfs-root/* /opt/orcaslicer/ \
    && ln -sf /opt/orcaslicer/AppRun /opt/orcaslicer/orca-slicer \
    && rm -rf /tmp/orca-dl \
    # Remove GUI/localization/vendor assets not needed for headless CLI slicing with explicit profiles
    && rm -rf \
        /opt/orcaslicer/resources/hms \
        /opt/orcaslicer/resources/tools \
        /opt/orcaslicer/resources/i18n \
        /opt/orcaslicer/resources/images \
        /opt/orcaslicer/resources/fonts \
        /opt/orcaslicer/resources/web \
        /opt/orcaslicer/resources/textures \
        /opt/orcaslicer/resources/handy_models \
        /opt/orcaslicer/resources/calib \
        /opt/orcaslicer/resources/tooltip \
        /opt/orcaslicer/resources/shaders \
        /opt/orcaslicer/resources/dailytip \
        /opt/orcaslicer/resources/Icon.icns \
        /opt/orcaslicer/resources/profiles/*

COPY requirements-api.txt /tmp/requirements-api.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements-api.txt \
    && find /opt/venv -type d -name "__pycache__" -exec rm -rf {} + \
    && rm -rf /opt/venv/lib/python*/site-packages/pip*

# ---------- Stage 2: Minimal runtime image ----------
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    LC_ALL=C \
    PATH="/opt/venv/bin:${PATH}"

# Only the shared libraries actually linked by /opt/orcaslicer/bin/orca-slicer + python3 runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    libglu1-mesa \
    libglib2.0-0t64 \
    libgtk-3-0t64 \
    libwebkit2gtk-4.1-0 \
    libsm6 \
    libxrender1 \
    libfontconfig1 \
    libnss3 \
    libdbus-1-3 \
    libxkbcommon0 \
    libopengl0 \
    libegl1 \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*

COPY --from=builder /opt/orcaslicer /opt/orcaslicer
COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

COPY app/__init__.py app/__init__.py
COPY app/api.py app/api.py
COPY app/engines/ app/engines/
COPY app/parsers/ app/parsers/
COPY app/monitoring/ app/monitoring/
COPY app/utils/ app/utils/
COPY profiles/ profiles/
COPY docker_settings.json benchmark_settings.json

RUN mkdir -p /app/results

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health', timeout=4).read()" || exit 1

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8090"]
