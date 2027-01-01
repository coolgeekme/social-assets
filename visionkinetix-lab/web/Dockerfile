# Build from the visionkinetix-lab folder:  docker build -f web/Dockerfile .
# No settings are needed to build, so one image works on any host.
FROM node:22-slim
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY sports /app/sports
COPY content /app/content
COPY bench/results/demo /app/bench/results/demo
COPY web ./
RUN npm run build && mkdir -p /data && chown -R node:node /data .next
ENV NODE_ENV=production VK_DATA_DIR=/data PORT=3000
USER node
EXPOSE 3000
# The database is brought up to date first. Safe with several copies starting at once.
CMD ["sh", "-c", "npm run -s db:migrate && exec node node_modules/next/dist/bin/next start -p $PORT"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD node -e "fetch('http://127.0.0.1:'+process.env.PORT+'/api/health').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
