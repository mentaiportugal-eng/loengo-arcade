# Publicar um jogo no Loengo

Este guia mostra como pôr o teu jogo no Loengo: no browser, no PC (através do Loengo Launcher) ou com links para as lojas de telemóvel. Tudo se faz no **portal de criadores**, em [loengo.ao/dev](https://loengo.ao/dev).

## Resumo

1. Cria uma conta Loengo e abre o portal de criadores.
2. Cria o teu **estúdio** (o nome que os jogadores veem).
3. Cria o **jogo** (fica em rascunho).
4. Acrescenta uma **plataforma** (Web, Desktop ou Mobile) e envia a build.
5. Testa a build na pré-visualização.
6. **Submete para revisão.** Depois de aprovado, o jogo aparece no catálogo.

## 1. Estúdio e jogo

No portal, cria um estúdio. O identificador do estúdio aparece no URL da página dele (`loengo.ao/studios?studio=o-teu-estudio`).

Depois cria o jogo:

| Campo | Para que serve |
| --- | --- |
| Título | O nome do jogo no catálogo. |
| Identificador | Usado no URL (`loengo.ao/games/o-teu-jogo`) e no subdomínio onde a versão web corre (`o-teu-jogo.play.loengo-jogos.ao`). Só letras minúsculas, números e hífens. Não muda depois de criado. |
| Descrição curta | Uma frase. Aparece nos cartões e no destaque. |
| Descrição | O texto completo da página do jogo. |
| Géneros e etiquetas | Ajudam os jogadores a encontrar o jogo. |
| Preço | 0 = grátis. Jogos pagos custam no mínimo 50 Kz e são vendidos por Multicaixa Express. |

Enquanto o jogo está em **rascunho** podes mudar tudo. Depois de submetido, os dados ficam bloqueados até à decisão da revisão.

## 2. Plataformas e builds

Cada jogo pode ter várias plataformas. Cada plataforma recebe **builds** (versões). Cada build é verificada por antivírus e revista pela equipa Loengo antes de chegar aos jogadores.

### Web (browser)

Envia um ficheiro **.zip** com o jogo (HTML5, WebGL, WebAssembly…):

- O ficheiro de entrada é `index.html` por omissão (podes indicar outro, ex.: `build/index.html`).
- Usa **caminhos relativos** (`./assets/sprite.png`, não `/assets/sprite.png`).
- Tamanho máximo do zip: 2 GB. O upload é retomável: se a rede cair, continua de onde parou.

O jogo corre numa **iframe isolada**, no seu próprio subdomínio (`o-teu-jogo.play.loengo-jogos.ao`), separado do site do Loengo. Por isso:

| Funciona | Não funciona |
| --- | --- |
| JavaScript, WebGL, WebAssembly, áudio | Abrir janelas ou separadores novos (`window.open`) |
| `localStorage` e `IndexedDB` (só do teu jogo) | Navegar a página de cima (`top.location`) |
| Ecrã inteiro, gamepad, captura do rato | Enviar formulários HTML (`<form>` com submit) |
| Pedidos `fetch` ao teu próprio servidor (com CORS) | `alert`, `confirm`, `prompt` |

Se o teu jogo precisa de threads (`SharedArrayBuffer`), marca "requer cross-origin isolation" ao enviar a build. Esta funcionalidade ainda não é suportada; a página do jogo avisa os jogadores.

Jogos **pagos**: a versão web não é pública. Só quem comprou recebe um link temporário para jogar.

### Desktop (PC, através do Loengo Launcher)

Cria uma plataforma por sistema operativo (Windows, Linux ou macOS) e envia um **.zip** com o jogo já compilado. Indica também:

| Campo | Exemplo |
| --- | --- |
| Executável (caminho dentro do zip) | `bin/o-meu-jogo.exe` |
| Argumentos | `--fullscreen` |
| Pasta de trabalho | `.` |
| Arquitetura | `x86_64` ou `aarch64` |
| Requisitos mínimos (opcional) | SO, CPU, RAM, GPU, espaço em disco |

O Loengo gera um **manifesto assinado** com o SHA-256 de cada ficheiro. O launcher confirma a assinatura e os hashes ao instalar e quando o jogador escolhe "Verificar ficheiros". As atualizações só descarregam os ficheiros que mudaram.

**Canal beta:** podes enviar uma build para o canal `beta`. Só a recebem os jogadores que ativam as betas desse jogo na biblioteca. Quando estiver pronta, promove-a para estável.

### Mobile (lojas)

O Loengo não aloja jogos de telemóvel: indica o link da **Google Play** ou da **App Store** (ou outro link https). A página do jogo mostra o botão da loja certa para o telemóvel do jogador, e o Loengo conta os cliques.

### Jogos alojados no teu próprio site

Se o jogo já está num site teu e o site não pode correr dentro de uma iframe, pede à equipa Loengo para o registar como **jogo web externo**:

- **No Loengo Launcher**, o jogo abre numa janela própria e o tempo de jogo conta.
- **No browser**, o jogo abre no teu site, num separador novo. Para o tempo de jogo contar também aí, o teu jogo tem de o enviar ao Loengo: vê [Entrar com Loengo](entrar-com-loengo.md), secção "Tempo de jogo".

## 3. Revisão e publicação

1. Envia pelo menos uma build e testa-a. As builds web têm um link de pré-visualização.
2. Carrega em **Submeter para revisão**.
3. A equipa Loengo verifica:
   - que o jogo arranca;
   - que a descrição corresponde ao jogo;
   - o resultado do antivírus;
   - as regras de conteúdo.
4. Se for aprovado, o jogo fica **publicado**. Se for recusado, recebes uma nota a explicar o porquê; corriges e submetes outra vez.

As **novas versões** de um jogo já publicado também passam por revisão. Até serem aprovadas, os jogadores continuam a receber a versão anterior.

## 4. Depois de publicar

- **Estatísticas:** no portal vês sessões, jogadores, tempo de jogo por dia e cliques nas lojas. Estes números são agregados; nunca há dados pessoais dos jogadores.
- **Avaliações:** os jogadores avaliam de 1 a 5 estrelas depois de jogar. A média só aparece a partir de 3 avaliações.
- **Entrar com Loengo:** se o teu jogo precisa de saber quem é o jogador (gravar progresso, multijogador, rankings), usa o login do Loengo. Vê [Entrar com Loengo](entrar-com-loengo.md).
