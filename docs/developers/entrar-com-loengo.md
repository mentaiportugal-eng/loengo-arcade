# Entrar com Loengo

Se o teu jogo precisa de saber **quem está a jogar** (gravar progresso, multijogador, rankings, compras dentro do jogo), não precisas de criar o teu próprio sistema de contas: os jogadores entram com a conta Loengo que já têm.

## O que o teu jogo recebe

| Dado | Descrição |
| --- | --- |
| `player_id` | Identificador do jogador **para o teu jogo** (UUID). É sempre o mesmo para o mesmo jogador, mas é diferente em cada jogo: estúdios diferentes não conseguem cruzar jogadores. Usa-o como chave da conta do jogador no teu servidor. |
| `display_name` | O nome que o jogador usa no Loengo. Pode mudar: não o uses como chave. |
| `access_token` | Token de 1 hora para o teu servidor confirmar quem é o jogador. |

O teu jogo **nunca** recebe o email, a senha nem a lista de jogos do jogador. Na primeira vez, o Loengo pede autorização ao jogador; nas seguintes, entra direto.

## Antes de começar

No portal de criadores ([loengo.app/dev](https://loengo.app/dev)), abre o teu jogo e procura a secção **Entrar com Loengo**:

- **client_id**: o identificador do teu jogo. Vais precisar dele.
- **Redirect URIs**: só são precisos se o jogo corre no teu próprio site (caminho B). Têm de ser `https://`. Para testes, `http://localhost` também é aceite.

Enquanto o jogo está em rascunho, só tu (o dono do estúdio) consegues entrar nele. Assim podes testar antes de publicar.

## Caminho A: o jogo corre no Loengo (versão web)

O jogo corre numa iframe dentro da página do Loengo. Pede o login à página do Loengo com `postMessage`; não há redirecionamentos.

```js
// Origem da página do Loengo que aloja o jogo.
// Em desenvolvimento: "http://localhost:5173".
const LOENGO_ORIGIN = "https://loengo.app";

/**
 * Pede o jogador ao Loengo.
 * Resolve com { access_token, player_id, display_name, expires_in }.
 */
function loengoLogin({ timeoutMs = 120_000 } = {}) {
  return new Promise((resolve, reject) => {
    const id = crypto.randomUUID();
    const timer = setTimeout(() => done(new Error("timeout")), timeoutMs);
    function done(error, value) {
      clearTimeout(timer);
      window.removeEventListener("message", onMessage);
      error ? reject(error) : resolve(value);
    }
    function onMessage(event) {
      // Só respostas da página do Loengo, a este pedido.
      if (event.origin !== LOENGO_ORIGIN || event.source !== window.parent) return;
      const msg = event.data;
      if (!msg || msg.type !== "loengo:login" || msg.id !== id) return;
      msg.ok ? done(null, msg) : done(new Error(msg.error));
    }
    window.addEventListener("message", onMessage);
    window.parent.postMessage({ type: "loengo:login", id }, LOENGO_ORIGIN);
  });
}

// Exemplo
try {
  const player = await loengoLogin();
  console.log(`Olá, ${player.display_name}!`);
  await fetch("https://api.o-teu-jogo.ao/sessao", {
    method: "POST",
    headers: { Authorization: `Bearer ${player.access_token}` },
  });
} catch (err) {
  // "not_signed_in": o jogador não tem sessão iniciada no Loengo
  // "denied": o jogador recusou
  // "unavailable" ou "timeout": tenta mais tarde ou continua como convidado
}
```

Na primeira vez, o jogador vê na barra do jogo: *"O teu jogo quer saber quem és"*, com os botões **Permitir** e **Agora não**. A promessa só resolve depois de o jogador escolher.

O token dura 1 hora. Para um novo, chama `loengoLogin()` outra vez: como o jogador já autorizou, a resposta é imediata.

## Caminho B: o jogo corre no teu site

Usa o fluxo **OAuth 2.0 Authorization Code com PKCE** (RFC 7636). É o padrão de "Entrar com Google/Apple", por isso as bibliotecas OAuth também funcionam (sem `client_secret`).

| | URL |
| --- | --- |
| Autorização | `https://loengo.app/oauth/authorize` |
| Token | `https://api.loengo.app/v1/oauth/token` |
| Jogador | `https://api.loengo.app/v1/oauth/me` |

### 1. Mandar o jogador para o Loengo

```js
const CLIENT_ID = "o-client-id-do-teu-jogo";
// Registado no portal, exatamente igual.
const REDIRECT_URI = "https://o-teu-jogo.ao/auth/loengo";

function base64url(bytes) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

async function entrarComLoengo() {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const bytes = new TextEncoder().encode(verifier);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const challenge = base64url(digest);
  const state = base64url(crypto.getRandomValues(new Uint8Array(16)));
  sessionStorage.setItem("loengo_pkce", JSON.stringify({ verifier, state }));

  const url = new URL("https://loengo.app/oauth/authorize");
  url.search = new URLSearchParams({
    response_type: "code",
    client_id: CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    code_challenge: challenge,
    code_challenge_method: "S256",
    state,
  }).toString();
  location.assign(url);
}
```

O Loengo mostra ao jogador o nome do teu jogo e do teu estúdio, e para onde vai voltar. Se o jogador já tinha autorizado, volta logo.

### 2. Receber o código e trocá-lo por um token

O jogador volta a `REDIRECT_URI?code=…&state=…`. Se recusou, volta com `?error=access_denied&state=…`.

```js
async function terminarLogin() {
  const params = new URLSearchParams(location.search);
  const saved = JSON.parse(sessionStorage.getItem("loengo_pkce") ?? "null");
  sessionStorage.removeItem("loengo_pkce");
  if (!saved || params.get("state") !== saved.state) throw new Error("state inválido");
  if (params.get("error")) throw new Error(params.get("error"));

  const response = await fetch("https://api.loengo.app/v1/oauth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      code: params.get("code"),
      redirect_uri: REDIRECT_URI,
      client_id: CLIENT_ID,
      code_verifier: saved.verifier,
    }),
  });
  if (!response.ok) throw new Error("login falhou");
  // { access_token, token_type, expires_in, player_id, display_name }
  return response.json();
}
```

Regras:

- O `code` só pode ser usado **uma vez** e expira em 5 minutos.
- O `redirect_uri` tem de ser igual ao do passo 1.
- Confirma **sempre** o `state`. É a proteção contra alguém iniciar o login por ti.

A troca também pode ser feita pelo teu servidor, com o mesmo pedido. `/v1/oauth/token` e `/v1/oauth/me` aceitam pedidos de qualquer origem (CORS), sem cookies.

## Confirmar o jogador no teu servidor

Não confies num `player_id` enviado pelo jogo: qualquer pessoa pode mudar o que o browser envia. O teu servidor deve receber o `access_token` e perguntar ao Loengo quem é:

```bash
curl https://api.loengo.app/v1/oauth/me \
  -H "Authorization: Bearer $ACCESS_TOKEN"
```

Resposta:

```json
{
  "player_id": "5b0c…",
  "display_name": "Kamba",
  "game_id": "o-client-id-do-teu-jogo"
}
```

Node.js:

```js
async function jogadorLoengo(accessToken) {
  const r = await fetch("https://api.loengo.app/v1/oauth/me", {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (r.status === 401) return null; // token inválido, expirado ou revogado
  if (!r.ok) throw new Error(`Loengo: HTTP ${r.status}`);
  const player = await r.json();
  // Token de outro jogo.
  if (player.game_id !== process.env.LOENGO_CLIENT_ID) return null;
  return player;
}
```

Python:

```python
import httpx

def jogador_loengo(access_token: str) -> dict | None:
    r = httpx.get(
        "https://api.loengo.app/v1/oauth/me",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    if r.status_code == 401:
        return None
    r.raise_for_status()
    player = r.json()
    return player if player["game_id"] == LOENGO_CLIENT_ID else None
```

Confirma **sempre o `game_id`**: um token emitido para outro jogo não deve abrir contas no teu.

Depois de confirmares, cria a tua própria sessão (cookie, JWT teu…) associada ao `player_id`. Não precisas de chamar `/me` em cada pedido.

## Tempo de jogo (jogos fora do Loengo)

Os jogos que correm no Loengo (versão web na sandbox e Loengo Launcher) contam o tempo de jogo sozinhos. Se o teu jogo corre **no teu site**, o Loengo não consegue ver quando o jogador está a jogar: é o teu jogo que o diz. Com isso, o tempo aparece no perfil e na biblioteca do jogador, nas tuas estatísticas e na lista de "Mais jogados", e o jogador pode avaliar o jogo.

O teu jogo **não envia durações**:

- Abre uma sessão quando o jogador começa a jogar.
- Envia um sinal de vida a cada `heartbeat_interval_s` segundos (60, por omissão).
- Fecha a sessão quando o jogador sai.

O Loengo mede o tempo do início ao último sinal. Uma sessão sem sinais há mais de 3 minutos é fechada sozinha, por isso um separador esquecido ou um portátil suspenso não contam.

| Pedido | Autenticação | Resposta |
| --- | --- | --- |
| `POST /v1/oauth/sessions` | `Authorization: Bearer <access_token>` | `201 { session_id, heartbeat_interval_s }` |
| `POST /v1/oauth/sessions/{session_id}/heartbeat` | nenhuma (o `session_id` é a chave) | `204` |
| `POST /v1/oauth/sessions/{session_id}/end` | nenhuma | `204` |

```js
const API = "https://api.loengo.app";

/** Conta o tempo de jogo enquanto o separador do jogo está visível. */
function contarTempoDeJogo(accessToken) {
  let sessionId = null;
  let timer = null;

  async function abrir() {
    const r = await fetch(`${API}/v1/oauth/sessions`, {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!r.ok) return; // sem rede: tenta outra vez no próximo ciclo
    const s = await r.json();
    sessionId = s.session_id;
    clearInterval(timer);
    timer = setInterval(sinal, s.heartbeat_interval_s * 1000);
  }

  async function sinal() {
    if (!sessionId) return abrir();
    const url = `${API}/v1/oauth/sessions/${sessionId}/heartbeat`;
    const r = await fetch(url, { method: "POST" });
    // 404/409: a sessão foi fechada (ex.: portátil suspenso). Abre outra.
    if (r.status === 404 || r.status === 409) {
      sessionId = null;
      await abrir();
    }
  }

  function fechar() {
    clearInterval(timer);
    timer = null;
    // keepalive: o pedido sai mesmo com o separador a fechar.
    if (!sessionId) return;
    const url = `${API}/v1/oauth/sessions/${sessionId}/end`;
    fetch(url, { method: "POST", keepalive: true });
    sessionId = null;
  }

  // Só conta com o jogo à vista: separador escondido = pausa.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) fechar();
    else abrir();
  });
  addEventListener("pagehide", fechar);
  if (!document.hidden) abrir();
}
```

Para abrir a sessão chega o token de jogador. Os sinais de vida e o fim só precisam do `session_id`, por isso a sessão continua para lá da hora de validade do token. Para abrir uma sessão nova depois disso, pede um token novo (o login repete-se sem perguntar nada ao jogador).

Cada jogador só tem **uma sessão aberta por jogo**: abrir outra fecha a anterior. Assim, o mesmo jogador em dois separadores não conta a dobrar.

As sessões reportadas por estúdios ficam marcadas como tal. Só envia sinais enquanto o jogador está mesmo a jogar: tempo inflacionado leva à suspensão do login do jogo e pode levar à sua retirada do Loengo.

## Erros

| Onde | Erro | Significado |
| --- | --- | --- |
| Ecrã de autorização | "Endereço de retorno não registado" | O `redirect_uri` não coincide exatamente com nenhum dos registados no portal (atenção à `/` final e ao `?`). |
| Ecrã de autorização | "Jogo não encontrado" | `client_id` errado, ou o jogo ainda não está publicado (só o dono do estúdio o vê). |
| Volta ao teu site | `error=access_denied` | O jogador carregou em Cancelar. |
| `POST /v1/oauth/token` | `400 invalid_grant` | O código é inválido, já foi usado ou expirou; ou o `code_verifier`, o `redirect_uri` ou o `client_id` não coincidem. |
| Ecrã de autorização, `POST /v1/oauth/token` | "Login suspenso" / `403 login_suspended` | A equipa Loengo suspendeu o login do jogo (ex.: tempo de jogo inflacionado). O motivo aparece no portal de criadores, na página do jogo. |
| `POST /v1/oauth/token` | `400 invalid_request` | Faltam campos ou estão mal formados. |
| `POST /v1/oauth/token` | `429` | Demasiados pedidos: espera os segundos indicados em `Retry-After`. |
| `GET /v1/oauth/me` | `401 invalid_token` | O token expirou (1 h), foi revogado pelo jogador, o login do jogo foi suspenso, ou não é um token de jogador. |
| `POST /v1/oauth/sessions` | `401 invalid_token` / `409 no_release` | Token inválido ou expirado; ou o jogo não tem nenhuma plataforma ativa. |
| Sinais de vida | `404` / `409` | A sessão não existe ou já foi fechada (ex.: mais de 3 minutos sem sinais): abre outra. |
| Caminho A | `not_signed_in`, `denied`, `unavailable` | Sem sessão no Loengo, o jogador recusou, ou não foi possível falar com o Loengo. |

## Privacidade

- O jogador pode retirar o acesso ao teu jogo a qualquer momento. A partir daí, os tokens do teu jogo deixam de funcionar e, se voltar, o Loengo pergunta outra vez.
- O `player_id` continua o mesmo se o jogador autorizar outra vez. Se ele apagar a conta Loengo, o `player_id` deixa de existir.
- Guarda só o que precisas. O `display_name` pode ser mostrado a outros jogadores; o `player_id` não precisa de ser.

## Ainda não disponível

- **Jogos Desktop nativos (Loengo Launcher):** em breve, o launcher vai passar o token ao jogo quando o lança.
- **Refresh tokens:** por agora, quando o token expira, repete o login. Como o jogador já autorizou, é imediato.
