#!/usr/bin/env bash
# Backup da base de dados (pg_dump comprimido) e do object storage (snapshot do volume).
# Uso: ./scripts/backup.sh [diretório]   (por omissão: ./backups). Agendar com cron/systemd.
set -euo pipefail
umask 077 # os backups contêm hashes de passwords e dados pessoais
cd "$(dirname "$0")/.."
dest="${1:-backups}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dest"

docker compose exec -T postgres pg_dump -U anhara --format=custom anhara > "$dest/anhara-db-$stamp.dump"
echo "→ base de dados: $dest/anhara-db-$stamp.dump"

# Ficheiros: cópia consistente do volume do SeaweedFS (pausa breve do serviço de storage).
docker compose pause seaweedfs
trap 'docker compose unpause seaweedfs' EXIT
docker run --rm --user "$(id -u):$(id -g)" -v anhara-prod_seaweedfs-data:/data:ro -v "$(realpath "$dest")":/backup \
  alpine:3.22 sh -c "umask 077 && tar czf /backup/anhara-storage-$stamp.tar.gz -C /data ."
echo "→ storage: $dest/anhara-storage-$stamp.tar.gz"

# Retenção: apaga backups com mais de 14 dias.
find "$dest" -name 'anhara-*' -mtime +14 -delete
