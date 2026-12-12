# syntax=docker/dockerfile:1
# Build context: repository root (pnpm workspace).
FROM node:22-trixie-slim AS deps
RUN corepack enable
WORKDIR /repo
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml .npmrc ./
COPY apps/web/package.json apps/web/
RUN pnpm install --frozen-lockfile --filter @school/web...

FROM deps AS build
COPY apps/web apps/web
# Next.js resolves rewrites and headers at build time, so these are build arguments: the API
# address, how long the proxy waits for it, and the LiveKit server(s) the page's
# Content-Security-Policy lets the live class reach (for example wss://live.school.example).
ARG API_INTERNAL_URL=http://api:8000
ARG API_PROXY_TIMEOUT_MS=150000
ARG CSP_MEDIA_ORIGINS=
ENV NEXT_TELEMETRY_DISABLED=1 API_INTERNAL_URL=${API_INTERNAL_URL} \
    API_PROXY_TIMEOUT_MS=${API_PROXY_TIMEOUT_MS} CSP_MEDIA_ORIGINS=${CSP_MEDIA_ORIGINS}
RUN pnpm --filter @school/web build

FROM node:22-trixie-slim AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
# Security fixes released after the base image was built, and no npm, corepack or yarn: the
# server needs only node, and the bundled package managers carried known CVEs (Trivy).
RUN apt-get update --error-on=any && apt-get -y upgrade && rm -rf /var/lib/apt/lists/* \
 && rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx \
    /usr/local/bin/corepack /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-* \
 && useradd --system --uid 10001 web
COPY --from=build --chown=web:web /repo/apps/web/.next/standalone ./
COPY --from=build --chown=web:web /repo/apps/web/.next/static ./apps/web/.next/static
# The standalone output leaves public/ out: the service worker and the icon live there.
COPY --from=build --chown=web:web /repo/apps/web/public ./apps/web/public
USER web
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
