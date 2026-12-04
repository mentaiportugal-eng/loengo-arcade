#!/usr/bin/env bash
# Prepara um servidor de produção: .env com segredos aleatórios, chave de assinatura de
# manifestos e configuração do object storage. Idempotente: nunca substitui o que existe.
set -euo pipefail
cd "$(dirname "$0")/.."

umask 077
mkdir -p secrets

rand() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-"$1"; }

if [[ ! -f .env ]]; then
  cp .env.example .env
  sed -i \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 32)|" \
    -e "s|^ANHARA_JWT_SECRET=.*|ANHARA_JWT_SECRET=$(rand 64)|" \
    -e "s|^S3_ACCESS_KEY=.*|S3_ACCESS_KEY=anhara$(rand 12)|" \
    -e "s|^S3_SECRET_KEY=.*|S3_SECRET_KEY=$(rand 40)|" \
    -e "s|^APP_UID=.*|APP_UID=$(id -u)|" \
    -e "s|^APP_GID=.*|APP_GID=$(id -g)|" \
    .env
  echo "→ .env criado com segredos aleatórios. EDITA os domínios e o ACME_EMAIL."
else
  echo "→ .env já existe (não alterado)."
fi
set -a; source .env; set +a

if [[ ! -f secrets/manifest-signing.pem ]]; then
  openssl genpkey -algorithm ed25519 -out secrets/manifest-signing.pem
  echo "→ chave de assinatura de manifestos criada em secrets/manifest-signing.pem"
fi
chmod 600 secrets/manifest-signing.pem

# Configuração de identidades do SeaweedFS (gerada a partir do .env).
cat > secrets/s3.json <<JSON
{
  "identities": [
    {
      "name": "anhara-app",
      "credentials": [{ "accessKey": "${S3_ACCESS_KEY}", "secretKey": "${S3_SECRET_KEY}" }],
      "actions": ["Admin", "Read", "Write", "List", "Tagging"]
    },
    { "name": "anonymous", "actions": ["Read:anhara-play"] }
  ]
}
JSON
chmod 600 secrets/s3.json

# Chave pública em bruto (32 bytes, base64): é o que o launcher embute no build.
PUBLIC_KEY=$(openssl pkey -in secrets/manifest-signing.pem -pubout -outform DER | tail -c 32 | base64)
cat <<INFO

Chave pública para os builds do launcher (variável TRUSTED_MANIFEST_KEYS no CI):
  {"${MANIFEST_KEY_ID:-prod-1}":"${PUBLIC_KEY}"}

FAZ BACKUP de secrets/manifest-signing.pem num cofre: sem ela não é possível publicar
builds que os launchers já distribuídos aceitem.
INFO
