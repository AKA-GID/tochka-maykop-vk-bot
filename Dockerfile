FROM python:3.12-slim AS backend
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir /data && chown 10001:10001 /data && chmod 700 /data
COPY --chown=10001:10001 vk_worker.py ./
COPY --chown=10001:10001 maykop_vk/ maykop_vk/
USER 10001:10001
CMD ["python", "vk_worker.py"]

FROM node:24-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN --mount=type=cache,id=tochka-npm,target=/root/.npm \
    npm ci --prefer-offline --no-audit --no-fund
COPY frontend/ ./
COPY maykop_vk/labels.json maykop_vk/winter.json maykop_vk/maykop.json /app/maykop_vk/
RUN npm run build

FROM nginx:stable-alpine AS web
COPY --chown=nginx:nginx docker/nginx.conf /etc/nginx/nginx.conf
COPY --from=frontend --chown=nginx:nginx /app/frontend/dist/ /srv/map/
USER nginx
ENTRYPOINT ["nginx", "-g", "daemon off;"]
