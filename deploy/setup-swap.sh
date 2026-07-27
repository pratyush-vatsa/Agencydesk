#!/usr/bin/env bash
# Run this ONCE on the server before deploying, if it doesn't already
# have swap set up (check first with `free -h` - if "Swap" shows 0B,
# you need this). On a 1GB RAM VM running Postgres + a Python backend +
# Nginx (and possibly other apps already), a temporary memory spike
# without swap gets a process killed outright instead of just slowing
# down - swap is what turns "the backend randomly dies" into "things get
# briefly slower under load."
set -euo pipefail

if swapon --show | grep -q .; then
  echo "Swap already configured:"
  swapon --show
  exit 0
fi

echo "==> Creating a 2GB swap file..."
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

echo "==> Making it permanent across reboots..."
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

echo "==> Tuning swappiness down (prefer RAM, only use swap when actually needed)..."
sudo sysctl vm.swappiness=10
echo 'vm.swappiness=10' | sudo tee -a /etc/sysctl.conf

echo "==> Done. Current memory:"
free -h
