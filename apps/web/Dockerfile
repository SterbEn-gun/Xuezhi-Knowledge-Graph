# 构建上下文是仓库根目录（需要读 infra/nginx.conf）:
#   docker build -f apps/web/Dockerfile .

FROM node:20-alpine AS build

RUN corepack enable
WORKDIR /app

COPY apps/web/package.json apps/web/pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile || pnpm install

COPY apps/web/ ./
RUN pnpm build

FROM nginx:1.27-alpine

COPY infra/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
