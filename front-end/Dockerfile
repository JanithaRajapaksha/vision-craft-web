# ==============================================================================
# Vision Craft OS – Frontend Production Multi-Stage Dockerfile
# ==============================================================================
FROM node:20-alpine AS builder

WORKDIR /app

ARG BACKEND_URL=http://backend:8000
ARG NEXT_PUBLIC_APP_ENV=production
ARG NEXT_PUBLIC_DEMO_MODE=false
ENV BACKEND_URL=$BACKEND_URL
ENV NEXT_PUBLIC_APP_ENV=$NEXT_PUBLIC_APP_ENV
ENV NEXT_PUBLIC_DEMO_MODE=$NEXT_PUBLIC_DEMO_MODE

COPY package*.json ./
RUN npm ci

COPY . .
RUN mkdir -p public && npm run build

FROM node:20-alpine AS runner

WORKDIR /app
ENV NODE_ENV=production
ARG BACKEND_URL=http://backend:8000
ARG NEXT_PUBLIC_APP_ENV=production
ARG NEXT_PUBLIC_DEMO_MODE=false
ENV BACKEND_URL=$BACKEND_URL
ENV NEXT_PUBLIC_APP_ENV=$NEXT_PUBLIC_APP_ENV
ENV NEXT_PUBLIC_DEMO_MODE=$NEXT_PUBLIC_DEMO_MODE

COPY --from=builder /app/package*.json ./
COPY --from=builder /app/next.config.mjs ./
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/node_modules ./node_modules

EXPOSE 3000

CMD ["npm", "start"]
