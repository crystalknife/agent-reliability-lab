# syntax=docker/dockerfile:1
# ARL frontend: static Vite build served by unprivileged nginx (port 8080, uid 101).
#   docker build -f docker/frontend.Dockerfile --build-arg GIT_SHA=$(git rev-parse HEAD) -t arl-frontend .
# Base images are pinned by digest for reproducible builds (Dependabot keeps them current).

FROM node:26-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG GIT_SHA=unknown
RUN npm run build \
 && printf '{"service":"arl-frontend","commit":"%s","built_at":"%s"}\n' "$GIT_SHA" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > dist/version.json

FROM nginxinc/nginx-unprivileged:1.31-alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
