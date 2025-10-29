# ---------- deps (install) ----------
FROM node:20-alpine AS deps
WORKDIR /app
# sharp 등 대응
RUN apk add --no-cache libc6-compat
COPY package.json package-lock.json* yarn.lock* pnpm-lock.yaml* ./
# 패키지 매니저 자동 감지
RUN set -eux; \
  if [ -f pnpm-lock.yaml ]; then corepack enable && corepack prepare pnpm@latest --activate && pnpm i --frozen-lockfile; \
  elif [ -f yarn.lock ]; then yarn install --frozen-lockfile; \
  else npm ci; fi

# ---------- builder ----------
FROM node:20-alpine AS builder
WORKDIR /app
RUN apk add --no-cache libc6-compat
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
# 환경변수(필요 시)
# ARG NEXT_PUBLIC_API_BASE
# ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE
# Next.js 빌드 (npm/yarn/pnpm 자동)
RUN set -eux; \
  if [ -f pnpm-lock.yaml ]; then pnpm build; \
  elif [ -f yarn.lock ]; then yarn build; \
  else npm run build; fi

# ---------- runner ----------
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
# 파이프라인에서 -p 80:80 이므로 컨테이너 내부 포트도 80로
ENV PORT=80
EXPOSE 80

# next.config.js 에서 output: 'standalone' 일 때 생성물 복사
#   - .next/standalone 안에 server.js 포함
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/static ./.next/static

# 비루트 계정 권장(선택)
# RUN addgroup -g 1001 nodejs && adduser -S -u 1001 nextjs && chown -R nextjs:nodejs /app
# USER nextjs

CMD ["node", "server.js"]
