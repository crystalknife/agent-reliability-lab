# syntax=docker/dockerfile:1
# ARL frontend: static Vite build served by unprivileged nginx (port 8080, uid 101).
#   docker build -f docker/frontend.Dockerfile --build-arg GIT_SHA=$(git rev-parse HEAD) -t arl-frontend .
# Base images are pinned by digest for reproducible builds (Dependabot keeps them current).

FROM node:25-slim@sha256:81db02c4b671288a03915da9534dbd54f96d0e7c24d80ccc54f5b36b2e684370 AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG GIT_SHA=unknown
RUN npm run build \
 && printf '{"service":"arl-frontend","commit":"%s","built_at":"%s"}\n' "$GIT_SHA" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > dist/version.json

FROM nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
