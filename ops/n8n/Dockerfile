# n8n with Python, so its Execute Command step can run the Atlas jobs (ops/n8n/run-job.sh).
# Pin N8N_VERSION to the version you run today. The official image is Alpine-based; on another base, use its package manager.
ARG N8N_VERSION=latest
FROM n8nio/n8n:${N8N_VERSION}
USER root
RUN apk add --no-cache python3 py3-pip bash git util-linux curl coreutils
USER node
