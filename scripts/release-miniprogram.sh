#!/usr/bin/env bash
set -euo pipefail

# Test-gated WeChat Mini Program preview upload script for softexam-pass.
# Usage:
#   ./scripts/release-miniprogram.sh <version> "<description>" [--dry-run] [--allow-dirty]
#
# Example:
#   ./scripts/release-miniprogram.sh 0.1.2 "v0.1.2 体验版：优化题库卡片交互"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MP_DIR="${REPO_ROOT}/miniprogram"
WX_CLI="${WECHAT_DEVTOOLS_CLI:-/Applications/wechatwebdevtools.app/Contents/MacOS/cli}"

VERSION=""
DESC=""
DRY_RUN=false
ALLOW_DIRTY=false

for arg in "$@"; do
  case "$arg" in
    --dry-run)
      DRY_RUN=true
      ;;
    --allow-dirty)
      ALLOW_DIRTY=true
      ;;
    -h|--help)
      echo "Usage: $0 <version> \"<description>\" [--dry-run] [--allow-dirty]"
      exit 0
      ;;
    *)
      if [[ -z "$VERSION" ]]; then
        VERSION="$arg"
      elif [[ -z "$DESC" ]]; then
        DESC="$arg"
      else
        echo "Error: unexpected argument '$arg'" >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$VERSION" || -z "$DESC" ]]; then
  echo "Usage: $0 <version> \"<description>\" [--dry-run] [--allow-dirty]" >&2
  exit 1
fi

echo "==> [1/4] Running miniprogram unit & WebView compliance tests..."
node --test "${MP_DIR}"/tests/*.test.mjs

echo "==> [2/4] Checking git working tree cleanliness..."
if [[ "$ALLOW_DIRTY" == false ]]; then
  if [[ -n "$(git -C "$REPO_ROOT" status --porcelain -- miniprogram)" ]]; then
    echo "Error: miniprogram/ has uncommitted changes. Commit first or pass --allow-dirty." >&2
    git -C "$REPO_ROOT" status -s -- miniprogram >&2
    exit 1
  fi
fi

COMMIT_SHA="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo "unknown")"
APPID="$(node -e "const cfg = require('${MP_DIR}/project.config.json'); console.log(cfg.appid || '');")"

echo "==> [3/4] Verified target AppID=${APPID}, commit=${COMMIT_SHA}, version=${VERSION}"
if [[ ! -x "$WX_CLI" ]]; then
  echo "Error: WeChat DevTools CLI not found at ${WX_CLI}" >&2
  exit 1
fi

echo "==> [4/4] Uploading to WeChat MP platform..."
if [[ "$DRY_RUN" == true ]]; then
  echo "[DRY-RUN] ${WX_CLI} upload --project \"${MP_DIR}\" -v \"${VERSION}\" -d \"${DESC}\""
  exit 0
fi

"${WX_CLI}" upload \
  --project "${MP_DIR}" \
  -v "${VERSION}" \
  -d "${DESC}"

echo "==> Upload complete: v${VERSION} (${COMMIT_SHA})"
