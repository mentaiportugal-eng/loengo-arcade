# Chaves de assinatura de manifestos

Os manifestos de builds Desktop são assinados com **Ed25519** pelo worker do backend.
O launcher traz a chave **pública** embutida e rejeita qualquer manifesto com uma
assinatura inválida.

**Nunca fazer commit de chaves privadas.** Esta pasta está no `.gitignore`; só este
README é versionado.

## Gerar um par de chaves (desenvolvimento)

```bash
openssl genpkey -algorithm ed25519 -out infra/keys/manifest-signing-dev.pem
openssl pkey -in infra/keys/manifest-signing-dev.pem -pubout -out infra/keys/manifest-signing-dev.pub.pem
```

## Produção

- A chave privada vive num gestor de segredos/KMS e nunca chega ao disco dos programadores.
- Cada chave tem um `key_id` (ex.: `k1`), que segue no envelope `SignedManifest`.
  Para rodar a chave: publicar o launcher com as duas chaves públicas, passar a assinar
  com a nova e, mais tarde, retirar a antiga.
