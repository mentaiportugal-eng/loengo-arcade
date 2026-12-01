// Kianda Catch — jogo de exemplo da AnharaArcade.
// Apanha conchas (+1), evita rochas (-1 vida). Setas, rato ou toque.
// O recorde fica no localStorage da origem do jogo (isolada da plataforma).
(() => {
  "use strict";

  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  const BEST_KEY = "kianda-catch.best";

  const readBest = () => {
    try {
      return Number(localStorage.getItem(BEST_KEY)) || 0;
    } catch {
      return 0;
    }
  };

  const state = {
    boatX: W / 2,
    items: [],
    score: 0,
    lives: 3,
    best: readBest(),
    spawnIn: 0,
    speed: 140,
    over: false,
    keys: new Set(),
  };

  function reset() {
    Object.assign(state, { items: [], score: 0, lives: 3, spawnIn: 0, speed: 140, over: false });
  }

  function spawn() {
    const rock = Math.random() < 0.3;
    state.items.push({ x: 20 + Math.random() * (W - 40), y: -20, r: rock ? 16 : 11, rock });
  }

  function update(dt) {
    if (state.over) return;
    if (state.keys.has("ArrowLeft")) state.boatX -= 320 * dt;
    if (state.keys.has("ArrowRight")) state.boatX += 320 * dt;
    state.boatX = Math.max(40, Math.min(W - 40, state.boatX));

    state.speed += 4 * dt;
    state.spawnIn -= dt;
    if (state.spawnIn <= 0) {
      spawn();
      state.spawnIn = Math.max(0.25, 0.9 - state.score * 0.01);
    }

    for (const item of state.items) item.y += state.speed * dt;

    const boatY = H - 50;
    state.items = state.items.filter((item) => {
      const caught = item.y > boatY - 14 && item.y < boatY + 14 && Math.abs(item.x - state.boatX) < 44;
      if (caught) {
        if (item.rock) state.lives -= 1;
        else state.score += 1;
        return false;
      }
      return item.y < H + 30;
    });

    if (state.lives <= 0) {
      state.over = true;
      if (state.score > state.best) {
        state.best = state.score;
        try {
          localStorage.setItem(BEST_KEY, String(state.best));
        } catch {
          /* storage indisponível: ignora */
        }
      }
    }
  }

  function draw() {
    ctx.clearRect(0, 0, W, H);

    for (const item of state.items) {
      ctx.beginPath();
      ctx.fillStyle = item.rock ? "#5b5b5b" : "#ffd36e";
      ctx.arc(item.x, item.y, item.r, 0, Math.PI * 2);
      ctx.fill();
    }

    // barco
    const y = H - 50;
    ctx.fillStyle = "#c8553d";
    ctx.beginPath();
    ctx.moveTo(state.boatX - 44, y);
    ctx.lineTo(state.boatX + 44, y);
    ctx.lineTo(state.boatX + 30, y + 18);
    ctx.lineTo(state.boatX - 30, y + 18);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#fff";
    ctx.font = "18px system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`Conchas: ${state.score}`, 12, 26);
    ctx.fillText(`Vidas: ${"♥".repeat(Math.max(0, state.lives))}`, 12, 50);
    ctx.textAlign = "right";
    ctx.fillText(`Recorde: ${state.best}`, W - 12, 26);

    if (state.over) {
      ctx.fillStyle = "rgba(0,0,0,0.55)";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#fff";
      ctx.textAlign = "center";
      ctx.font = "32px system-ui, sans-serif";
      ctx.fillText("Fim de jogo", W / 2, H / 2 - 10);
      ctx.font = "18px system-ui, sans-serif";
      ctx.fillText("Clica, toca ou carrega Enter para recomeçar", W / 2, H / 2 + 24);
    }
  }

  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    update(dt);
    draw();
    requestAnimationFrame(frame);
  }

  function pointerToBoat(clientX) {
    const rect = canvas.getBoundingClientRect();
    state.boatX = ((clientX - rect.left) / rect.width) * W;
  }

  window.addEventListener("keydown", (e) => {
    state.keys.add(e.key);
    if (state.over && e.key === "Enter") reset();
  });
  window.addEventListener("keyup", (e) => state.keys.delete(e.key));
  canvas.addEventListener("pointermove", (e) => pointerToBoat(e.clientX));
  canvas.addEventListener("pointerdown", (e) => {
    if (state.over) reset();
    pointerToBoat(e.clientX);
  });

  requestAnimationFrame(frame);
})();
