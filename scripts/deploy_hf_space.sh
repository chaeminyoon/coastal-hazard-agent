#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SPACE_REPO="${1:-${HF_SPACE_REPO:-}}"
DRY_RUN=0

if [[ "${SPACE_REPO}" == "--dry-run" ]]; then
  DRY_RUN=1
  SPACE_REPO="${2:-${HF_SPACE_REPO:-}}"
elif [[ "${2:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

if [[ -z "${SPACE_REPO}" ]]; then
  cat >&2 <<'EOF'
Usage: scripts/deploy_hf_space.sh <hf_username>/<space_name> [--dry-run]
       HF_SPACE_REPO=<hf_username>/<space_name> scripts/deploy_hf_space.sh

Prerequisites:
  1. Create a Docker SDK Space on https://huggingface.co/new-space (CPU Basic: 2 vCPU / 16GB RAM).
  2. Export HF_TOKEN=<your_write_token> (or configure Hugging Face git credentials via `hf auth login`).
EOF
  exit 1
fi

if [[ ! "${SPACE_REPO}" =~ ^[^/[:space:]]+/[^/[:space:]]+$ ]]; then
  echo "Error: Space repository must be formatted as '<hf_username>/<space_name>', got '${SPACE_REPO}'." >&2
  exit 1
fi

STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/hf-space-stage.XXXXXX")"
cleanup() {
  rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

tar \
  --exclude='.git' \
  --exclude='.pytest_cache' \
  --exclude='.ruff_cache' \
  --exclude='.venv' \
  --exclude='.venv-*' \
  --exclude='frontend/node_modules' \
  --exclude='frontend/dist' \
  --exclude='outputs' \
  --exclude='output' \
  --exclude='logs' \
  --exclude='backups' \
  --exclude='backups-smoke' \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.env' \
  --exclude='.env.service' \
  -C "${ROOT_DIR}" -cf - . | tar -C "${STAGE_DIR}" -xf -

if [[ -f "${STAGE_DIR}/README.md" ]]; then
  cp "${STAGE_DIR}/README.md" "${STAGE_DIR}/README.app.md"
fi
cp "${ROOT_DIR}/deploy/Dockerfile.demo" "${STAGE_DIR}/Dockerfile"
cp "${ROOT_DIR}/deploy/hf-space/README.md" "${STAGE_DIR}/README.md"

echo "[hf-space] Staged Space bundle in ${STAGE_DIR}"
ls -1 "${STAGE_DIR}/Dockerfile" "${STAGE_DIR}/README.md" "${STAGE_DIR}/README.app.md"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[hf-space] Dry run complete. Target Space: https://huggingface.co/spaces/${SPACE_REPO}"
  exit 0
fi

HAS_HF_TOKEN=0
if [[ -n "${HF_TOKEN:-}" ]]; then
  HAS_HF_TOKEN=1
fi

HAS_GIT_CRED=0
if printf 'protocol=https\nhost=huggingface.co\n\n' | GIT_TERMINAL_PROMPT=0 git credential fill 2>/dev/null | grep -q '^password='; then
  HAS_GIT_CRED=1
fi

if [[ "${HAS_HF_TOKEN}" -eq 0 && "${HAS_GIT_CRED}" -eq 0 ]]; then
  cat >&2 <<EOF
Error: Hugging Face authentication is not configured.
To deploy to https://huggingface.co/spaces/${SPACE_REPO}:
  1. Create a Space with SDK = Docker at https://huggingface.co/new-space
  2. Create a Write access token at https://huggingface.co/settings/tokens
  3. Run: HF_TOKEN=<your_token> $0 ${SPACE_REPO}
     (or log in via \`hf auth login\` / \`huggingface-cli login\`)
EOF
  exit 1
fi

cd "${STAGE_DIR}"
git init -b main >/dev/null
git config user.name "${GIT_AUTHOR_NAME:-coastal-hazard-agent}"
git config user.email "${GIT_AUTHOR_EMAIL:-deploy@users.noreply.github.com}"
git add -A
git commit -m "Deploy Coastal Hazard Intelligence Agent demo to Hugging Face Space" >/dev/null

if [[ "${HAS_HF_TOKEN}" -eq 1 ]]; then
  REMOTE_URL="https://user:${HF_TOKEN}@huggingface.co/spaces/${SPACE_REPO}"
else
  REMOTE_URL="https://huggingface.co/spaces/${SPACE_REPO}"
fi

echo "[hf-space] Pushing to https://huggingface.co/spaces/${SPACE_REPO} (branch main)..."
GIT_TERMINAL_PROMPT=0 git push --force "${REMOTE_URL}" main
echo "[hf-space] Deployed: https://huggingface.co/spaces/${SPACE_REPO}"
