// Candongueiro Rush — jogo web de exemplo do Loengo (grátis).
// Conduz o candongueiro pelas avenidas de Luanda: apanha passageiros (+Kz), foge do trânsito
// e dos buracos. A velocidade aumenta com a distância.
// Controlos: setas/A-D ou toque/clique nos lados do ecrã · Espaço/Enter/toque para começar · P pausa.
(() => {
  "use strict";

  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;

  const LANES = 3;
  const ROAD_X = 60;
  const ROAD_W = W - ROAD_X * 2;
  const LANE_W = ROAD_W / LANES;
  const laneCenter = (lane) => ROAD_X + LANE_W * lane + LANE_W / 2;

  const BUS = { w: 64, h: 112, y: H - 150 };
  const CAR_COLORS = ["#e11d48", "#f97316", "#64748b", "#0ea5e9", "#f5f5f4", "#16a34a"];
  const BEST_KEY = "candongueiro-rush:best";

  let state;
  let best = Number(localStorage.getItem(BEST_KEY) || 0);

  function reset() {
    state = {
      mode: "menu", // menu | playing | paused | over
      lane: 1,
      x: laneCenter(1),
      speed: 260, // px/s
      distance: 0,
      fares: 0,
      passengers: 0,
      lives: 3,
      hitCooldown: 0,
      objects: [],
      spawnIn: 0.8,
      stripe: 0,
      buildings: makeBuildings(),
    };
  }

  function makeBuildings() {
    const list = [];
    for (const side of [0, 1]) {
      let y = -40;
      while (y < H + 200) {
        const h = 50 + Math.random() * 70;
        list.push({ side, y, h, color: ["#9333ea", "#22d3ee", "#fbbf24", "#f472b6", "#a3a3a3"][(Math.random() * 5) | 0] });
        y += h + 10;
      }
    }
    return list;
  }

  // ---------- Entrada ----------
  const press = (dir) => {
    if (state.mode !== "playing") return;
    state.lane = Math.max(0, Math.min(LANES - 1, state.lane + dir));
  };
  const startOrResume = () => {
    if (state.mode === "menu" || state.mode === "over") {
      const keepBest = best;
      reset();
      best = keepBest;
      state.mode = "playing";
    } else if (state.mode === "paused") {
      state.mode = "playing";
    }
  };

  window.addEventListener("keydown", (e) => {
    if (["ArrowLeft", "a", "A"].includes(e.key)) press(-1);
    else if (["ArrowRight", "d", "D"].includes(e.key)) press(1);
    else if ([" ", "Enter"].includes(e.key)) startOrResume();
    else if (["p", "P", "Escape"].includes(e.key) && state.mode === "playing") state.mode = "paused";
    else return;
    e.preventDefault();
  });

  canvas.addEventListener("pointerdown", (e) => {
    if (state.mode !== "playing") return startOrResume();
    const rect = canvas.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * W;
    press(x < W / 2 ? -1 : 1);
  });

  // Pausa automática ao mudar de separador.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && state.mode === "playing") state.mode = "paused";
  });

  // ---------- Lógica ----------
  function spawn() {
    const lane = (Math.random() * LANES) | 0;
    const roll = Math.random();
    let obj;
    if (roll < 0.3) obj = { kind: "passenger", w: 26, h: 26, fare: 100 + ((Math.random() * 3) | 0) * 50 };
    else if (roll < 0.45) obj = { kind: "pothole", w: 50, h: 30 };
    else obj = { kind: "car", w: 58, h: 96, color: CAR_COLORS[(Math.random() * CAR_COLORS.length) | 0], drift: 40 + Math.random() * 80 };
    obj.lane = lane;
    obj.x = laneCenter(lane);
    obj.y = -obj.h;
    // Nada nasce em cima de outro objeto da mesma faixa.
    if (state.objects.some((o) => o.lane === lane && o.y < 140)) return;
    // Não deixar as 3 faixas bloqueadas ao mesmo tempo.
    const blocking = state.objects.filter((o) => o.kind !== "passenger" && o.y < 120).map((o) => o.lane);
    if (obj.kind !== "passenger" && new Set([...blocking, lane]).size >= LANES) return;
    state.objects.push(obj);
  }

  const overlap = (a, b) =>
    Math.abs(a.x - b.x) * 2 < a.w + b.w - 10 && Math.abs(a.y - b.y) * 2 < a.h + b.h - 10;

  function update(dt) {
    state.x += (laneCenter(state.lane) - state.x) * Math.min(1, dt * 14);
    if (state.mode !== "playing") return;

    state.speed = Math.min(720, state.speed + dt * 9);
    state.distance += state.speed * dt;
    state.stripe = (state.stripe + state.speed * dt) % 60;
    state.hitCooldown = Math.max(0, state.hitCooldown - dt);
    for (const b of state.buildings) {
      b.y += state.speed * dt * 0.6;
      if (b.y > H) b.y -= H + 260;
    }

    state.spawnIn -= dt;
    if (state.spawnIn <= 0) {
      spawn();
      state.spawnIn = Math.max(0.35, 1.0 - state.speed / 1400) * (0.7 + Math.random() * 0.6);
    }

    const bus = { x: state.x, y: BUS.y + BUS.h / 2, w: BUS.w, h: BUS.h };
    for (const o of state.objects) {
      // Carros vão no mesmo sentido, mais devagar: aproximam-se a (speed - drift).
      o.y += (o.kind === "car" ? state.speed - o.drift : state.speed) * dt;
      if (o.hit) continue;
      if (overlap(bus, { x: o.x, y: o.y + o.h / 2, w: o.w, h: o.h })) {
        if (o.kind === "passenger") {
          o.hit = true;
          state.fares += o.fare;
          state.passengers += 1;
        } else if (state.hitCooldown === 0) {
          o.hit = true;
          state.lives -= 1;
          state.hitCooldown = 1.2;
          state.speed = Math.max(260, state.speed * 0.7);
          if (state.lives <= 0) gameOver();
        }
      }
    }
    state.objects = state.objects.filter((o) => o.y < H + 40 && !(o.hit && o.kind === "passenger"));
  }

  function score() {
    return Math.floor(state.distance / 10) + state.fares;
  }

  function gameOver() {
    state.mode = "over";
    best = Math.max(best, score());
    try {
      localStorage.setItem(BEST_KEY, String(best));
    } catch {
      /* armazenamento indisponível: não guarda o recorde */
    }
  }

  // ---------- Desenho ----------
  function roundRect(x, y, w, h, r, fill) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
    ctx.fillStyle = fill;
    ctx.fill();
  }

  function drawScene() {
    // Passeios e prédios.
    ctx.fillStyle = "#3f3f46";
    ctx.fillRect(0, 0, W, H);
    for (const b of state.buildings) {
      const x = b.side === 0 ? 4 : W - ROAD_X + 8;
      roundRect(x, b.y, ROAD_X - 12, b.h, 4, b.color);
      ctx.fillStyle = "rgba(20,20,24,0.45)";
      for (let wy = b.y + 8; wy < b.y + b.h - 10; wy += 16) ctx.fillRect(x + 8, wy, ROAD_X - 28, 7);
    }
    // Estrada.
    ctx.fillStyle = "#26262c";
    ctx.fillRect(ROAD_X, 0, ROAD_W, H);
    ctx.fillStyle = "#fbbf24";
    ctx.fillRect(ROAD_X, 0, 4, H);
    ctx.fillRect(ROAD_X + ROAD_W - 4, 0, 4, H);
    ctx.fillStyle = "#e4e4e7";
    for (let lane = 1; lane < LANES; lane++) {
      const x = ROAD_X + LANE_W * lane - 2;
      for (let y = -60 + state.stripe; y < H; y += 60) ctx.fillRect(x, y, 4, 32);
    }
  }

  function drawObject(o) {
    if (o.kind === "passenger") {
      ctx.fillStyle = "#10b981";
      ctx.beginPath();
      ctx.arc(o.x, o.y + 13, 15, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.font = "bold 13px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Kz", o.x, o.y + 18);
    } else if (o.kind === "pothole") {
      ctx.fillStyle = "#0c0c0f";
      ctx.beginPath();
      ctx.ellipse(o.x, o.y + o.h / 2, o.w / 2, o.h / 2, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#52525b";
      ctx.lineWidth = 2;
      ctx.stroke();
    } else {
      roundRect(o.x - o.w / 2, o.y, o.w, o.h, 10, o.color);
      roundRect(o.x - o.w / 2 + 7, o.y + 16, o.w - 14, 20, 4, "rgba(15,23,42,0.75)");
      roundRect(o.x - o.w / 2 + 7, o.y + o.h - 30, o.w - 14, 16, 4, "rgba(15,23,42,0.6)");
    }
  }

  function drawBus() {
    const x = state.x - BUS.w / 2;
    const y = BUS.y;
    if (state.hitCooldown > 0 && Math.floor(state.hitCooldown * 10) % 2) return;
    // Candongueiro azul e branco.
    roundRect(x, y, BUS.w, BUS.h, 12, "#f8fafc");
    roundRect(x, y + 34, BUS.w, BUS.h - 34, 10, "#1d4ed8");
    roundRect(x + 6, y + 8, BUS.w - 12, 22, 5, "#0f172a");
    ctx.fillStyle = "#93c5fd";
    for (let i = 0; i < 3; i++) ctx.fillRect(x + 4, y + 44 + i * 22, 8, 14);
    for (let i = 0; i < 3; i++) ctx.fillRect(x + BUS.w - 12, y + 44 + i * 22, 8, 14);
    roundRect(x + 14, y + BUS.h - 18, BUS.w - 28, 10, 3, "#fbbf24");
  }

  function drawHud() {
    ctx.textAlign = "left";
    roundRect(10, 10, W - 20, 46, 10, "rgba(20,20,24,0.8)");
    ctx.fillStyle = "#fff";
    ctx.font = "bold 18px system-ui, sans-serif";
    ctx.fillText(`${score()} pts`, 22, 40);
    ctx.fillStyle = "#10b981";
    ctx.fillText(`${state.fares.toLocaleString("pt-AO")} Kz`, 150, 40);
    ctx.fillStyle = "#f87171";
    ctx.textAlign = "right";
    ctx.fillText("♥".repeat(Math.max(0, state.lives)), W - 22, 40);
  }

  function overlay(title, lines) {
    ctx.fillStyle = "rgba(10,10,14,0.78)";
    ctx.fillRect(0, 0, W, H);
    ctx.textAlign = "center";
    ctx.fillStyle = "#fbbf24";
    ctx.font = "800 38px system-ui, sans-serif";
    ctx.fillText(title, W / 2, H / 2 - 70);
    ctx.fillStyle = "#e4e4e7";
    ctx.font = "16px system-ui, sans-serif";
    lines.forEach((line, i) => ctx.fillText(line, W / 2, H / 2 - 20 + i * 28));
  }

  function draw() {
    drawScene();
    for (const o of state.objects) drawObject(o);
    drawBus();
    drawHud();
    if (state.mode === "menu") {
      overlay("Candongueiro Rush", [
        "Apanha passageiros (Kz) e foge do trânsito.",
        "← → / A D, ou toca nos lados do ecrã.",
        "Espaço, Enter ou toque para arrancar.",
        best ? `Recorde: ${best} pts` : "",
      ]);
    } else if (state.mode === "paused") {
      overlay("Pausa", ["Espaço, Enter ou toque para continuar."]);
    } else if (state.mode === "over") {
      overlay("Fim da viagem!", [
        `${score()} pts · ${state.passengers} passageiros · ${state.fares.toLocaleString("pt-AO")} Kz`,
        `Recorde: ${best} pts`,
        "Espaço, Enter ou toque para voltar a conduzir.",
      ]);
    }
  }

  // ---------- Ciclo ----------
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    update(dt);
    draw();
    requestAnimationFrame(frame);
  }

  reset();
  requestAnimationFrame(frame);
})();
