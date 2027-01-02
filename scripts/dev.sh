#!/usr/bin/env bash
# ==============================================================================
# Vision Craft Web – Hybrid Local Development Launcher
#
# Starts:
#   1. PostgreSQL + OrcaSlicer in Docker Compose
#   2. FastAPI Backend natively (http://localhost:8000)
#   3. Next.js Frontend natively (http://localhost:3000)
#
# Usage:
#   ./scripts/dev.sh               # start postgres, orca_slicer, backend, frontend
#   ./scripts/dev.sh --with-redis  # also start redis in Docker
#   ./scripts/dev.sh --build       # rebuild Docker images before starting
#   ./scripts/dev.sh --stop-docker # stop postgres/orca_slicer on Ctrl+C exit
#
# Press Ctrl+C to stop the backend and frontend.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DOCKER_SERVICES=(postgres orca_slicer)
BUILD_FLAG=()
STOP_DOCKER=0

for arg in "$@"; do
  case "$arg" in
    --with-redis)
      DOCKER_SERVICES+=(redis)
      ;;
    --build)
      BUILD_FLAG+=(--build)
      ;;
    --stop-docker)
      STOP_DOCKER=1
      ;;
    -h|--help)
      sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (use --help for usage)" >&2
      exit 1
      ;;
  esac
done

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local exit_code=$?
  echo ""
  echo "Stopping local Vision Craft services..."

  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi

  if [[ -n "$FRONTEND_PID" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
  fi

  if [[ "$STOP_DOCKER" -eq 1 ]]; then
    echo "Stopping Docker services (${DOCKER_SERVICES[*]})..."
    (cd "$REPO_ROOT" && docker compose stop "${DOCKER_SERVICES[@]}") || true
  fi

  echo "Done."
  exit "$exit_code"
}

trap cleanup INT TERM EXIT

# 1. Start Docker services (PostgreSQL + OrcaSlicer)
echo "▶ Starting Docker services: ${DOCKER_SERVICES[*]}"
(cd "$REPO_ROOT" && docker compose up -d "${BUILD_FLAG[@]}" "${DOCKER_SERVICES[@]}")

# Wait for PostgreSQL health check
echo "▶ Waiting for PostgreSQL to be ready..."
for i in {1..30}; do
  if (cd "$REPO_ROOT" && docker compose exec -T postgres pg_isready -U visioncraft_admin -d visioncraft_db >/dev/null 2>&1); then
    echo "  ✓ PostgreSQL is ready."
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "  ✗ Timed out waiting for PostgreSQL." >&2
    exit 1
  fi
  sleep 1
done

# 2. Start FastAPI Backend natively
echo "▶ Starting FastAPI backend on http://localhost:8000 ..."
(
  cd "${REPO_ROOT}/back-end"
  # Ensure host-native backend points to the host-mapped OrcaSlicer port
  export ORCA_API_URL="http://localhost:8091"
  export ENVIRONMENT="${ENVIRONMENT:-development}"
  if command -v uv >/dev/null 2>&1; then
    exec uv run uvicorn app.main:app --reload --port 8000
  elif [[ -x ".venv/bin/uvicorn" ]]; then
    exec .venv/bin/uvicorn app.main:app --reload --port 8000
  else
    echo "Error: Neither 'uv' nor 'back-end/.venv/bin/uvicorn' was found." >&2
    exit 1
  fi
) &
BACKEND_PID=$!

# 3. Start Next.js Frontend natively
echo "▶ Starting Next.js frontend on http://localhost:3000 ..."
(
  cd "${REPO_ROOT}/front-end"
  exec npm run dev
) &
FRONTEND_PID=$!

echo ""
echo "=========================================================="
echo "  Vision Craft Web is starting up:"
echo "    Frontend   : http://localhost:3000"
echo "    Backend    : http://localhost:8000"
echo "    OrcaSlicer : http://localhost:8091"
echo "    PostgreSQL : localhost:5432"
echo "  Press Ctrl+C to stop backend & frontend."
echo "=========================================================="
echo ""

# Wait for either child process to exit
wait -n "$BACKEND_PID" "$FRONTEND_PID"
