#!/usr/bin/env bash
# Run this ON THE SERVER, from /opt/agencydesk, every time you want to
# ship a code update. Usage: ./deploy/deploy.sh
set -euo pipefail

echo "==> Pulling latest code..."
git pull

echo "==> Rebuilding and restarting the backend + database..."
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build

echo "==> Rebuilding the frontend..."
set -a
source .env.production
set +a
cd frontend
npm ci
VITE_API_URL="${API_BASE_URL}" npm run build
sudo rm -rf /var/www/agencydesk-frontend/*
sudo cp -r dist/* /var/www/agencydesk-frontend/
cd ..

echo "==> Done. Check status with: docker compose -f docker-compose.prod.yml ps"
