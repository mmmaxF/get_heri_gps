#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${ENV_FILE:-${SCRIPT_DIR}/.env}"

if [[ ! -f "${ENV_FILE}" ]]; then
  cp "${SCRIPT_DIR}/.env.example" "${ENV_FILE}"
  echo "設定ファイルを作成しました: ${ENV_FILE}"
fi

if [[ "${1:-}" == "--headless" ]]; then
  shift
  exec python3 "${SCRIPT_DIR}/capture_agent.py" --env-file "${ENV_FILE}" "$@"
fi

if [[ "${ENV_FILE}" != "${SCRIPT_DIR}/.env" ]]; then
  echo "systemd運用ではcapture_agent/.envを使用します。別設定は--headlessで指定してください。" >&2
  exit 1
fi
exec python3 "${SCRIPT_DIR}/service_control.py" start
