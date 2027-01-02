#!/usr/bin/env zsh
# Sync non-local/non-path environment variables from local ./.env to
# /opt/visioncraft/.env on the VM over SSH (alias "visioncraft" by default),
# then optionally recreate the backend container.
#
# Never prints secret values. Never overwrites VM-specific dev/prod/path keys.
#
# Usage:
#   ./scripts/update-vm-env.sh              # syncs to SSH alias "visioncraft"
#   ./scripts/update-vm-env.sh --dry-run    # preview which keys would be synced
#   ./scripts/update-vm-env.sh other-host   # override SSH host

set -euo pipefail

DRY_RUN=0
TARGET="${VM_SSH_TARGET:-visioncraft}"
for arg in "$@"; do
  if [[ "$arg" == "--dry-run" ]]; then
    DRY_RUN=1
  else
    TARGET="$arg"
  fi
done

SCRIPT_DIR="${0:A:h}"
REPO_ROOT="${SCRIPT_DIR:h}"
LOCAL_ENV="${VM_LOCAL_ENV:-${REPO_ROOT}/.env}"
REMOTE_DIR="${VM_REMOTE_DIR:-/opt/visioncraft}"
COMPOSE_FILE="${VM_COMPOSE_FILE:-docker-compose.prod.yml}"

if [[ ! -f "$LOCAL_ENV" ]]; then
  echo "Error: Local env file not found at ${LOCAL_ENV}" >&2
  exit 1
fi

# Parse local .env in Python, skipping local/machine/path/prod-only keys
READ_JSON="$(python3 - "$LOCAL_ENV" <<'PY'
import base64, json, pathlib, re, sys

env_path = pathlib.Path(sys.argv[1])

SKIP_EXACT = {
    # Runtime / environment overrides managed on the VM
    "ENVIRONMENT",
    "DEBUG",
    "DEMO_MODE",
    "NEXT_PUBLIC_APP_ENV",
    "NEXT_PUBLIC_DEMO_MODE",
    "SECRET_KEY",
    "ALGORITHM",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    # Local database / broker connections
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "DATABASE_URL",
    "REDIS_HOST",
    "REDIS_PORT",
    "REDIS_DB",
    "CELERY_BROKER_URL",
    "CELERY_RESULT_BACKEND",
    "CELERY_TASK_ALWAYS_EAGER",
    # Local filesystem / binary paths & URLs
    "STORAGE_LOCAL_ROOT",
    "STORAGE_PROVIDER",
    "PRUSA_SLICER_PATH",
    "ORCA_SLICER_PATH",
    "ORCA_API_URL",
    "NEXT_PUBLIC_API_URL",
}

def should_skip(key: str, val: str) -> str | None:
    if key in SKIP_EXACT:
        return "local/VM-specific key"
    if key.endswith(("_PATH", "_ROOT", "_DIR", "_HOME")):
        return "path key"
    if val.startswith(("/", "~/")) or re.match(r"^[A-Za-z]:\\", val):
        return "filesystem path"
    if "localhost" in val or "127.0.0.1" in val:
        return "localhost URL"
    if not val or val.startswith("your_") or val.startswith("your-"):
        return "empty/placeholder"
    return None

def unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
        return v[1:-1]
    return v

send = []
skipped = []

for raw_line in env_path.read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    k = k.strip()
    v = unquote(v)
    reason = should_skip(k, v)
    if reason:
        skipped.append((k, reason))
    else:
        send.append([k, v])

print(json.dumps({
    "send_keys": [k for k, _ in send],
    "skipped": skipped,
    "payload": base64.b64encode(json.dumps(send).encode("utf-8")).decode("ascii"),
}))
PY
)"

python3 - "$READ_JSON" <<'PY'
import json, sys
data = json.loads(sys.argv[1])
print("\nKeys to sync to VM (values hidden):")
for k in data["send_keys"]:
    print(f"  + {k}")
print("\nSkipped keys:")
for k, reason in data["skipped"]:
    print(f"  - {k} ({reason})")
print("")
PY

SEND_COUNT="$(python3 -c 'import json, sys; print(len(json.loads(sys.argv[1])["send_keys"]))' "$READ_JSON")"
if (( SEND_COUNT == 0 )); then
  echo "Nothing to sync."
  exit 0
fi

if (( DRY_RUN == 1 )); then
  echo "Dry run complete — no changes sent to ${TARGET}."
  exit 0
fi

read -r "CONFIRM?Sync these ${SEND_COUNT} key(s) from ${LOCAL_ENV} to ${TARGET}:${REMOTE_DIR}/.env? [y/N]: "
if [[ "$CONFIRM" != [Yy]* ]]; then
  echo "Cancelled."
  exit 0
fi

PAYLOAD="$(python3 -c 'import json, sys; print(json.loads(sys.argv[1])["payload"])' "$READ_JSON")"

REMOTE_PY='
import base64, json, os, pathlib, sys
remote_dir = pathlib.Path(os.environ["REMOTE_DIR"])
env_path = remote_dir / ".env"
compose_path = remote_dir / os.environ["COMPOSE_FILE"]
raw = sys.stdin.read().strip()
pairs = json.loads(base64.b64decode(raw).decode("utf-8"))
def format_val(v):
    if any(ch in v for ch in (" ", "\t", "#", "\"", "'"'"'")):
        escaped = v.replace("\\", "\\\\").replace("\"", "\\\"")
        return f"\"{escaped}\""
    return v
lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
updates = {k: format_val(v) for k, v in pairs}
seen = set()
new_lines = []
for line in lines:
    stripped = line.strip()
    if stripped and not stripped.startswith("#") and "=" in line:
        k = line.split("=", 1)[0].strip()
        if k in updates:
            new_lines.append(f"{k}={updates[k]}")
            seen.add(k)
            continue
    new_lines.append(line)
for k, v in pairs:
    if k not in seen:
        new_lines.append(f"{k}={format_val(v)}")
env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
os.chmod(env_path, 0o600)
print("Synced keys:", ", ".join(k for k, _ in pairs))
if compose_path.exists():
    compose_text = compose_path.read_text(encoding="utf-8")
    if "env_file:" not in compose_text:
        print("WARNING: env_file: not found in", compose_path, "- add \"env_file: [.env]\" under visioncraft_backend so new keys load automatically.")
'
REMOTE_PY_B64="$(printf '%s' "$REMOTE_PY" | base64 | tr -d '\n')"

printf '%s\n' "$PAYLOAD" | ssh "$TARGET" "REMOTE_DIR='$REMOTE_DIR' COMPOSE_FILE='$COMPOSE_FILE' python3 -c \"import base64; exec(base64.b64decode('$REMOTE_PY_B64').decode('utf-8'))\""

echo ""
read -r "RESTART?Recreate backend container on ${TARGET} now? [Y/n]: "
if [[ -z "$RESTART" || "$RESTART" == [Yy]* ]]; then
  ssh "$TARGET" "cd '$REMOTE_DIR' && docker compose -f '$COMPOSE_FILE' up -d --force-recreate backend"
  echo "Done! Backend recreated."
else
  echo "Skipped container restart."
fi
