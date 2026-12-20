FROM node:24-slim AS ui
WORKDIR /ui
COPY ui/package*.json ./
RUN --mount=type=secret,id=ca,target=/run/secrets/ca.pem NODE_EXTRA_CA_CERTS=/run/secrets/ca.pem npm ci --no-audit
COPY ui/ .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt
COPY --chmod=644 app.py telemetry.py ./
COPY --from=ui /ui/dist ui/dist
RUN chmod -R a+rX ui && mkdir /data && chown 10001 /data
USER 10001
CMD ["uvicorn","app:app","--host","0.0.0.0","--no-proxy-headers","--no-access-log"]
