#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo: sudo bash scripts/install-docker.sh" >&2
    exit 1
fi

TARGET_USER="${SUDO_USER:-${USER}}"

echo "== Installing Docker Engine + Compose v2 =="
apt-get update
apt-get install -y docker.io docker-compose-v2

echo "== Starting Docker =="
systemctl enable --now docker

if id "$TARGET_USER" >/dev/null 2>&1; then
    echo "== Adding $TARGET_USER to the docker group =="
    usermod -aG docker "$TARGET_USER"
fi

echo
docker --version
docker compose version

echo
echo "Done."
echo "Log out and back in (or run 'newgrp docker') before using docker without sudo."
echo "Then test with: docker run --rm hello-world"
