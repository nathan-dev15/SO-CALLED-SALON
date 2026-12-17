# Local development image for docker-compose.yml, shared by the web and admin apps. It runs
# `next dev`: a production server refuses a backend that is not HTTPS.
FROM node:22-alpine
ENV NEXT_TELEMETRY_DISABLED=1 COREPACK_HOME=/opt/corepack COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable && corepack prepare pnpm@10.11.0 --activate && chmod -R a+rX /opt/corepack
WORKDIR /srv
RUN chown node:node /srv
USER node
COPY --chown=node:node package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY --chown=node:node apps/web/package.json apps/web/
COPY --chown=node:node apps/admin/package.json apps/admin/
COPY --chown=node:node packages/ui/package.json packages/ui/
RUN pnpm install --frozen-lockfile
COPY --chown=node:node . .
EXPOSE 3000 3001
