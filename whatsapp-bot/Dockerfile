# Multi-arch: works on ARM64 (Oracle Ampere A1, Raspberry Pi) and x86_64.
# ---------- build ----------
FROM node:22-bookworm-slim AS build
WORKDIR /app
# toolchain only needed if a native module has no prebuilt binary for this CPU
RUN apt-get update && apt-get install -y --no-install-recommends python3 make g++ \
    && rm -rf /var/lib/apt/lists/*
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json tsconfig.build.json ./
COPY src ./src
RUN npm run build && npm prune --omit=dev

# ---------- run ----------
FROM node:22-bookworm-slim
ENV NODE_ENV=production \
    TZ=Asia/Jerusalem \
    DATA_DIR=/app/data \
    LOG_DIR=/app/logs
# fonts: Hebrew (DejaVu) + emoji for sticker captions; tini = proper signal handling
RUN apt-get update && apt-get install -y --no-install-recommends \
      fonts-dejavu-core fonts-noto-color-emoji fontconfig tzdata ca-certificates tini \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY package.json personality.md ./
COPY personas ./personas
RUN mkdir -p data logs && chown -R node:node /app
USER node
VOLUME ["/app/data", "/app/logs"]
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["node", "--enable-source-maps", "dist/index.js"]
