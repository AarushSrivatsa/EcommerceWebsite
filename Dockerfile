FROM node:22-bookworm-slim

ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production \
    VIDEO_WORKER_ENABLED=false \
    OUTPUT_DIR=/tmp/stillroom \
    VIDEO_WIDTH=1280 \
    VIDEO_HEIGHT=720 \
    VIDEO_FPS=24

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg chromium ca-certificates fonts-dejavu-core \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
    libgbm1 libasound2 libpango-1.0-0 libcairo2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . .
RUN mkdir -p /tmp/stillroom && npm run build

ENV CHROME_BIN=/usr/bin/chromium
EXPOSE 10000
CMD ["sh", "-c", "npm run start -- --port ${PORT:-10000}"]
