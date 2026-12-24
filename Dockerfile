# ArenaHub web: the built React app served by Caddy, which also terminates HTTPS (automatic
# certificates) and forwards /api and /media to the other containers. See deploy/README.md.
FROM node:22-alpine AS build
WORKDIR /src
# The pnpm version pinned in package.json ("packageManager").
RUN npm install -g pnpm@12.3.4
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY index.html tsconfig.json vite.config.ts ./
COPY public ./public
COPY src ./src
RUN pnpm build

FROM caddy:2.11-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/dist /srv
