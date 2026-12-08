# Publicar um jogo no Loengo

Este guia mostra como pôr o teu jogo no Loengo, em todas as plataformas: no **browser**, no **PC** (através do Loengo Launcher) e no **telemóvel** (com links para as lojas). Quase tudo se faz no **portal de criadores**, em [loengo.app/dev](https://loengo.app/dev).

## Que opção escolher

| O teu jogo é… | Publica como | Onde está o jogo | O tempo de jogo conta? |
| --- | --- | --- | --- |
| Um jogo HTML5/WebGL/WebAssembly que podes enviar num .zip | **Web (alojado no Loengo)** | Nos servidores do Loengo | Sim, sozinho |
| Um jogo que já está no teu site | **Web externo** | No teu site | Sim, se jogar dentro do Loengo |
| Um jogo para Windows, macOS ou Linux, com instalador teu | **Desktop com link de download** | No teu site, GitHub Releases, itch.io… | Não (o Loengo conta os cliques) |
| Um jogo para Windows, macOS ou Linux, instalado pelo launcher | **Desktop no launcher** | Nos servidores do Loengo | Sim, sozinho |
| Um jogo Android ou iOS | **Mobile** | Na Google Play ou na App Store | Não (o Loengo conta os cliques) |

Um jogo pode ter várias plataformas ao mesmo tempo. Por exemplo, Web e Desktop com a mesma página no catálogo.

> **Estado atual:** o envio de builds pelo portal (Web alojado e Desktop no launcher) ainda não está disponível na versão pública do Loengo. Para já, publica-se um jogo como **Web externo**, **Desktop com link de download** ou **Mobile**.

## Resumo

1. Cria uma conta Loengo e abre o portal de criadores.
2. Cria o teu **estúdio** (o nome que os jogadores veem).
3. Cria o **jogo** (fica em rascunho).
4. Acrescenta uma ou mais **plataformas** e envia a build ou o link de cada uma.
5. Testa a build na pré-visualização.
6. **Submete para revisão.** Depois de aprovado, o jogo aparece no catálogo.

## 1. Estúdio e jogo

No portal, cria um estúdio. O identificador do estúdio aparece no URL da página dele (`loengo.app/studios?studio=o-teu-estudio`).

Depois cria o jogo:

| Campo | Para que serve |
| --- | --- |
| Título | O nome do jogo no catálogo. |
| Identificador | Usado no URL (`loengo.app/games/o-teu-jogo`) e no subdomínio onde a versão web corre. Só letras minúsculas, números e hífens. Não muda depois de criado. |
| Descrição curta | Uma frase. Aparece nos cartões, no carrossel do topo e nas pré-visualizações de links (WhatsApp, Facebook…). |
| Descrição | O texto completo da página do jogo. |
| Capa | Imagem vertical, usada nos cartões do catálogo. |
| Banner (opcional) | Imagem larga (5:2), usada no topo da página do jogo e no carrossel. |
| Géneros e etiquetas | Ajudam os jogadores a encontrar o jogo na pesquisa. |
| Preço | 0 = grátis. Jogos pagos custam no mínimo 50 Kz e são vendidos por Multicaixa Express. |

Enquanto o jogo está em **rascunho** podes mudar tudo. Depois de submetido, os dados ficam bloqueados até à decisão da revisão.

## 2. Plataformas

Cada plataforma recebe **builds** (versões). Cada build é verificada por antivírus e revista pela equipa Loengo antes de chegar aos jogadores.

### Web, alojado no Loengo

Envia um ficheiro **.zip** com o jogo (HTML5, WebGL, WebAssembly…):

- O ficheiro de entrada é `index.html` por omissão. Podes indicar outro, por exemplo `build/index.html`.
- Usa **caminhos relativos** (`./assets/sprite.png`, não `/assets/sprite.png`).
- Tamanho máximo do zip: 2 GB. O upload é retomável: se a rede cair, continua de onde parou.

O jogo corre numa **iframe isolada**, no seu próprio subdomínio, separado do site do Loengo. O jogador pode maximizar a iframe. Por isso:

| Funciona | Não funciona |
| --- | --- |
| JavaScript, WebGL, WebAssembly, áudio | Abrir janelas ou separadores novos (`window.open`) |
| `localStorage` e `IndexedDB` (só do teu jogo) | Navegar a página de cima (`top.location`) |
| Ecrã inteiro, gamepad, captura do rato | Enviar formulários HTML (`<form>` com submit) |
| Pedidos `fetch` ao teu próprio servidor (com CORS) | `alert`, `confirm`, `prompt` |

Se o teu jogo precisa de threads (`SharedArrayBuffer`), marca "requer cross-origin isolation" ao enviar a build. Esta funcionalidade ainda não é suportada; a página do jogo avisa os jogadores.

No **Loengo Launcher**, o mesmo jogo abre numa janela própria e isolada, com o tempo de jogo a contar.

**Jogos pagos:** a versão web não é pública. Só quem comprou recebe um link temporário para jogar.

### Web externo (o jogo está no teu site)

Se o jogo já está num site teu, não precisas de enviar ficheiros:

1. No portal, em **Novo jogo**, marca **Web (browser)** e preenche o **Endereço** do jogo (https).
2. Num jogo que já existe, em **Plataformas**, escolhe **Web** e cola o endereço antes de **Adicionar plataforma**.
3. Submete o jogo para revisão.

Podes corrigir o endereço depois, com **Alterar**. Se deixares o endereço vazio, a plataforma Web fica à espera do .zip (Web alojado).

Os jogadores podem jogar de três formas:

| Onde | Como abre | O tempo de jogo conta? |
| --- | --- | --- |
| Site do Loengo, botão **Jogar no Loengo** | O teu site dentro de uma iframe no Loengo, que o jogador pode maximizar | Sim (se o jogador tiver conta) |
| Site do Loengo, **Abrir no site do estúdio** | O teu site num separador novo. O Loengo avisa que aí o tempo de jogo não fica guardado | Só se o teu jogo o enviar (ver abaixo) |
| Loengo Launcher | O teu site numa janela própria do launcher. O título da janela mostra sempre o domínio | Sim |

Para o botão **Jogar no Loengo** funcionar, o teu site tem de aceitar ser aberto dentro de uma iframe no Loengo:

- não envies `X-Frame-Options: DENY` nem `SAMEORIGIN`;
- se usas `Content-Security-Policy`, inclui o Loengo em `frame-ancestors`, por exemplo `frame-ancestors 'self' https://loengo.app`.

Dentro da iframe, o teu site pode usar formulários e abrir janelas novas. É o que costuma ser preciso para fazer login com Google ou Facebook. Se o site recusar a iframe, os jogadores continuam a poder abri-lo no separador novo e no launcher.

Para o tempo de jogo contar quando o jogo abre no teu site, fora do Loengo, o teu jogo tem de o enviar. Vê [Entrar com Loengo](entrar-com-loengo.md), secção "Tempo de jogo".

### Desktop com link de download

Se o teu jogo já tem instalador (.exe, .msi, .dmg, .AppImage, .deb…) publicado no teu site, no GitHub Releases ou no itch.io:

1. No portal, abre o jogo e em **Plataformas** escolhe **Desktop**.
2. Escolhe o **sistema operativo** (Windows, macOS ou Linux).
3. Cola o **link https** do instalador para esse sistema e carrega em **Adicionar plataforma**.
4. Repete para cada sistema que suportas. Cada sistema tem o seu link.

Na página do jogo, o jogador vê um botão **Baixar para Windows** (ou macOS, ou Linux) para cada sistema, com o do sistema dele em primeiro lugar e destacado. No Loengo Launcher, o botão abre o link no browser. O Loengo conta os cliques nas estatísticas, mas não verifica nem atualiza o instalador: as atualizações são contigo.

Enquanto o jogo está em rascunho, podes mudar o link em **Alterar**.

### Desktop no launcher (PC, através do Loengo Launcher)

Cria uma plataforma por sistema operativo (Windows, Linux ou macOS), sem link, e envia um **.zip** com o jogo já compilado. Indica também:

| Campo | Exemplo |
| --- | --- |
| Executável (caminho dentro do zip) | `bin/o-meu-jogo.exe` |
| Argumentos | `--fullscreen` |
| Pasta de trabalho | `.` |
| Arquitetura | `x86_64` ou `aarch64` |
| Requisitos mínimos (opcional) | SO, CPU, RAM, GPU, espaço em disco |

Os jogadores instalam o jogo pelo **Loengo Launcher**, que se descarrega em [loengo.app/download](https://loengo.app/download). Na página do jogo no site, o botão de jogos Desktop leva os jogadores a esse download.

O Loengo gera um **manifesto assinado** com o SHA-256 de cada ficheiro. O launcher confirma a assinatura e os hashes ao instalar e quando o jogador escolhe "Verificar ficheiros". As atualizações só descarregam os ficheiros que mudaram.

**Canal beta:** podes enviar uma build para o canal `beta`. Só a recebem os jogadores que ativam as betas desse jogo na biblioteca. Quando estiver pronta, promove-a para estável.

### Mobile (lojas)

O Loengo não aloja jogos de telemóvel. Indica o link da **Google Play** ou da **App Store** (ou outro link https). A página do jogo mostra o botão da loja certa para o telemóvel do jogador, e o Loengo conta os cliques.

## 3. Revisão e publicação

1. Envia pelo menos uma build (ou um link) e testa-a. As builds web têm um link de pré-visualização.
2. Carrega em **Submeter para revisão**.
3. A equipa Loengo verifica:
   - que o jogo arranca;
   - que a descrição corresponde ao jogo;
   - o resultado do antivírus;
   - as regras de conteúdo.
4. Se for aprovado, o jogo fica **publicado** e aparece no catálogo, na pesquisa e no carrossel dos jogos publicados recentemente. Se for recusado, recebes uma nota a explicar o porquê; corriges e submetes outra vez.

As **novas versões** de um jogo já publicado também passam por revisão. Até serem aprovadas, os jogadores continuam a receber a versão anterior.

## 4. Depois de publicar

- **Jogadores sem conta:** podem jogar os jogos web grátis sem entrar. O tempo de jogo, o histórico e as avaliações só ficam guardados para quem tem conta. Instalar jogos Desktop e comprar pedem sempre conta.
- **Estatísticas:** no portal vês sessões, jogadores, tempo de jogo por dia e cliques nas lojas. Estes números são agregados; nunca há dados pessoais dos jogadores.
- **Avaliações:** os jogadores avaliam de 1 a 5 estrelas depois de jogar. A média só aparece a partir de 3 avaliações.
- **Partilhar o jogo:** o link `loengo.app/games/o-teu-jogo` mostra o título, a descrição curta e a capa quando é partilhado no WhatsApp, Facebook, X, LinkedIn, Telegram, Discord e Slack.
- **Entrar com Loengo:** se o teu jogo precisa de saber quem é o jogador (gravar progresso, multijogador, rankings), usa o login do Loengo. Vê [Entrar com Loengo](entrar-com-loengo.md).
