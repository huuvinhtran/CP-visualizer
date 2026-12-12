# Frontend: dựng bằng Node rồi phục vụ tĩnh bằng Caddy (kèm reverse proxy /api).
# Dựng từ GỐC repo (ví dụ lấy từ samples/):   docker build -f web/Dockerfile -t cpviz-web .
FROM node:22-slim AS build
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
COPY samples/ /src/samples/
RUN npm run build

FROM caddy:2 AS web
COPY web/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/web/dist /srv
EXPOSE 80
