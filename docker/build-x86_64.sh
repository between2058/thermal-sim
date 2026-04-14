#!/usr/bin/env bash
# Build the thermal-sim image for x86_64 linux.
# Run this on an x86_64 host (Linux server, x86 Mac, cloud VM) for native speed.
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE_TAG="${IMAGE_TAG:-thermal-sim:x86_64-native}"

docker buildx build \
  --platform linux/amd64 \
  --load \
  -t "$IMAGE_TAG" \
  -f Dockerfile \
  .

echo "Built $IMAGE_TAG for linux/amd64 (native when building on x86_64 host)."
