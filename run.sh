#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
IMAGE_NAME="phidias-thermal-sim"

echo "=== Building Docker image (linux/amd64 for usd-core compatibility) ==="
docker build --platform linux/amd64 -t "$IMAGE_NAME" "$SCRIPT_DIR"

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
  "$IMAGE_NAME"
