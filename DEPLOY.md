# Deploying Thermal Sim on the RTX Pro 6000 Host

This guide covers the production / RTX-host path. For local Mac development
see `run.sh` and the project root.

## 1. Prerequisites

- Linux host (Ubuntu 22.04+ recommended), x86_64.
- Docker Engine ≥ 20.10 and Docker Compose v2 (`docker compose` subcommand).
- NVIDIA driver compatible with your RTX Pro 6000 (≥ 545.x recommended).
- NVIDIA Container Toolkit installed and configured to expose GPUs to Docker.

Verify the toolkit works:

```bash
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```

You should see your RTX Pro 6000 listed. If not, fix the toolkit setup before
continuing — `docker compose up` will fail otherwise.

## 2. Setup

```bash
# Clone (or pull the rtx-pro-6000 branch on an existing checkout)
git clone <repo-url> thermal-sim
cd thermal-sim
git checkout rtx-pro-6000

# Configure host paths
cp .env.example .env
$EDITOR .env

# Create the host directories you set in .env.
# Note: values in .env must NOT be quoted — Docker Compose treats the quotes
# as literal characters and these grep|cut helpers do the same.
mkdir -p "$(grep ^INPUT_DIR= .env | cut -d= -f2-)"
mkdir -p "$(grep ^OUTPUT_DIR= .env | cut -d= -f2-)"
```

`.env` keys (see `.env.example` for defaults):

| Key          | Meaning                                                          |
| ------------ | ---------------------------------------------------------------- |
| `INPUT_DIR`  | Host dir mounted to `/app/input`. Place USDs / JSON regions here |
| `OUTPUT_DIR` | Host dir mounted to `/app/output`. Simulation results land here  |
| `LISTEN_HOST`| `0.0.0.0` for LAN; `127.0.0.1` for local-only                    |
| `LISTEN_PORT`| Default `8051`                                                   |
| `IMAGE_TAG`  | Image tag. Default `thermal-sim:x86_64-native`                   |

## 3. Build the image (one-time, or after Dockerfile changes)

```bash
docker compose build
```

## 4. Run the service

```bash
docker compose up -d
```

`-d` runs detached. The service auto-restarts on crash (`unless-stopped`).

## 5. Verify

GPU is visible inside the container:

```bash
docker compose exec thermal-sim nvidia-smi
```

Service responds:

```bash
curl http://localhost:${LISTEN_PORT:-8051}/api/health
# expected: 200 OK
```

Open the UI:

```
http://<host>:${LISTEN_PORT:-8051}
```

(Replace `<host>` with the host's IP/hostname and `${LISTEN_PORT:-8051}` with the value
you set in `.env`.)

## 6. Logs

```bash
docker compose logs -f thermal-sim
```

## 7. Stop / restart

```bash
docker compose restart
docker compose down          # stop and remove the container
docker compose down -v       # also remove anonymous volumes (none defined here)
```

## 8. Troubleshooting

**`error while interpolating … INPUT_DIR is required`**
You haven't created `.env` or it's missing keys. Re-run step 2.

**`could not select device driver "" with capabilities: [[gpu]]`**
NVIDIA Container Toolkit not installed/configured. Re-run the toolkit smoke test
in section 1.

**Older Docker that doesn't understand `deploy.resources.reservations.devices`**
In `docker-compose.yml`, **delete the entire `deploy:` block** (the 6 lines from
`    deploy:` through `              capabilities: [gpu]`) and **replace** it with
a single service-level key (4-space indent, same level as `restart:`):

```yaml
    runtime: nvidia
```

This is the legacy NVIDIA runtime path; it requires the `nvidia` runtime to be
registered in `/etc/docker/daemon.json`. Modern Compose (v2.3+) prefers the
`deploy.resources` form.

**Port `8051` already in use**
Change `LISTEN_PORT` in `.env` and `docker compose up -d` again.

**FastAPI gets OOM-killed during simulation**
Lower mesh resolution (see `backend/templates/snappyHexMeshDict.j2:24-25`) or
increase host RAM. The compose deployment removes qemu emulation overhead but
does not magic away absolute memory needs.
