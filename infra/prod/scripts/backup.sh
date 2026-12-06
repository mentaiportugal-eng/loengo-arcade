#!/usr/bin/env bash
# Backup do object storage (snapshot do volume). Os dados estão no Firestore: exportações
# geridas pela Google (gcloud firestore export, requer o plano Blaze) — ver docs/deployment.md.
# Uso: ./scripts/backup.sh [diretório]   (por omissão: ./backups). Agendar com cron/systemd.
set -euo pipefail
umask 077 # os ficheiros podem conter builds privadas
cd "$(dirname "$0")/.."
dest="${1:-backups}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dest"

# Ficheiros: cópia consistente do volume do SeaweedFS (pausa breve do serviço de storage).
docker compose pause seaweedfs
trap 'docker compose unpause seaweedfs' EXIT
docker run --rm --user "$(id -u):$(id -g)" -v loengo-prod_seaweedfs-data:/data:ro -v "$(realpath "$dest")":/backup \
  alpine:3.22 sh -c "umask 077 && tar czf /backup/loengo-storage-$stamp.tar.gz -C /data ."
echo "→ storage: $dest/loengo-storage-$stamp.tar.gz"

# Retenção: apaga backups com mais de 14 dias.
find "$dest" -name 'loengo-*' -mtime +14 -delete
