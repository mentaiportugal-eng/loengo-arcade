# Chaves de assinatura de manifestos

Os manifestos de builds Desktop são assinados com **Ed25519** pela API, ao publicar uma build.
O launcher traz a chave **pública** embutida no build (`MAIN_VITE_TRUSTED_MANIFEST_KEYS`) e
rejeita qualquer manifesto com assinatura inválida ou de uma chave desconhecida.

**Nunca fazer commit de chaves privadas.** Esta pasta está no `.gitignore`; só este
README é versionado.

## Desenvolvimento

```bash
uv --directory apps/api run python -m scripts.gen_signing_key   # ou: pnpm api:seed
```

O comando:
- cria a chave privada `infra/keys/manifest-signing-dev.pem` (0600, `key_id=dev-1`);
- escreve a chave pública em `apps/desktop/.env.local`, que o electron-vite lê no build do launcher.

## Produção

- A chave privada vive num gestor de segredos/KMS. A API recebe o caminho em
  `LOENGO_MANIFEST_SIGNING_KEY_PATH` e o id em `LOENGO_MANIFEST_SIGNING_KEY_ID`.
- O CI de release do launcher define `MAIN_VITE_TRUSTED_MANIFEST_KEYS` com as chaves públicas
  de produção. A chave de dev nunca entra num build de produção.
- Para rodar a chave:
  1. Publicar um launcher que confia na chave antiga e na nova.
  2. Passar a assinar com a nova.
  3. Mais tarde, retirar a antiga do launcher.
