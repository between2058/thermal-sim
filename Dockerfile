# ============================================================
# Stage 1: Build Next.js frontend
# ============================================================
FROM node:20-alpine AS frontend-builder

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install

COPY frontend/ .
RUN npm run build

# ============================================================
# Stage 2: Runtime — OpenFOAM + Python + Node.js + nginx
# ============================================================
FROM opencfd/openfoam-default:2312

USER root

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    nginx \
    xvfb \
    supervisor \
    libgl1-mesa-glx \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js 20
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies — install large packages first, then the rest
WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir --default-timeout=600 --retries=3 vtk pyvista
RUN pip3 install --no-cache-dir --default-timeout=300 -r requirements.txt

# Copy backend
COPY backend/ /app/backend/

# Copy frontend build (standalone output)
COPY --from=frontend-builder /build/.next/standalone /app/frontend/.next/standalone
COPY --from=frontend-builder /build/.next/static /app/frontend/.next/standalone/.next/static
COPY --from=frontend-builder /build/public /app/frontend/.next/standalone/public

# Copy config files
COPY nginx.conf /app/nginx.conf
COPY supervisord.conf /app/supervisord.conf

# Create work directories
RUN mkdir -p /app/work /app/output /app/input

# OpenFOAM environment — source bashrc to get platform-correct paths
RUN echo '#!/bin/bash\nsource /usr/lib/openfoam/openfoam2312/etc/bashrc\nexec "$@"' > /app/entrypoint.sh \
    && chmod +x /app/entrypoint.sh

EXPOSE 8051

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["/usr/bin/supervisord", "-c", "/app/supervisord.conf"]
