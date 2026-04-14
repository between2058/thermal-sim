#!/usr/bin/env bash
# Build thermal-sim via QEMU emulation (slow) — for Apple Silicon developer use.
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE_TAG="${IMAGE_TAG:-thermal-sim:arm64-emulated}"

docker buildx build \
  --platform linux/amd64 \
  --load \
  -t "$IMAGE_TAG" \
  -f Dockerfile \
  .

echo "Built $IMAGE_TAG. Note: runs via QEMU on arm64 hosts (~10x slower)."
