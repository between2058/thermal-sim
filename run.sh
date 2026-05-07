#!/usr/bin/env bash
set -euo pipefail

# ----------------------------------------------------------------------
# Local development entrypoint (Mac/dev).
#
# For production deployment on the RTX Pro 6000 host (or any Linux/x86_64
# host with NVIDIA GPU), use docker compose instead:
#
#     cp .env.example .env  &&  edit .env
#     docker compose up -d --build
#
# See DEPLOY.md for details.
# ----------------------------------------------------------------------

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

HOST_ARCH="$(uname -m)"
case "$HOST_ARCH" in
  x86_64|amd64)
    IMAGE_TAG="${IMAGE_TAG:-thermal-sim:x86_64-native}"
    ;;
  arm64|aarch64)
    IMAGE_TAG="${IMAGE_TAG:-thermal-sim:arm64-emulated}"
    ;;
  *)
    IMAGE_TAG="${IMAGE_TAG:-thermal-sim:x86_64-native}"
    ;;
esac

echo "Using image: $IMAGE_TAG (host: $HOST_ARCH)"
echo ""
echo "=== Starting container ==="
echo "Open http://localhost:8051 in your browser"
echo "Press Ctrl+C to stop"
echo ""

docker run --rm \
  --platform linux/amd64 \
  -p 8051:8051 \
  -v "$SCRIPT_DIR/input:/app/input" \
  -v "$SCRIPT_DIR/output:/app/output" \
  -v "$SCRIPT_DIR/backend:/app/backend" \
  "$IMAGE_TAG"
