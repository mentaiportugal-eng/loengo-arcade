import { useId } from "react";

/**
 * Logótipo Loengo: o fruto silvestre (Anisophyllea) — oval, roxo-ameixa quase preto, com o
 * reflexo da casca e uma folha verde —, com o direcional recortado em claro.
 */
export function LoengoMark({ size = 28 }: { size?: number }) {
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
      <path d="M21 7.2c.4-2.6 2.6-4.6 5.9-4.9-.2 3-2.5 4.9-5.9 4.9z" fill="#6cc08a" />
      <ellipse cx="20" cy="23" rx="14" ry="15.5" fill="#4a2140" stroke="#9c4673" strokeWidth="1.5" />
      <path d="M11.5 15.5c1.6-3.2 4.6-5.2 8-5.5" fill="none" stroke="#d27aa6" strokeWidth="2" strokeLinecap="round" />
      <path
        d="M17.6 15.5h4.8a.8.8 0 0 1 .8.8v4.5h4.5a.8.8 0 0 1 .8.8v4.8a.8.8 0 0 1-.8.8h-4.5v4.5a.8.8 0 0 1-.8.8h-4.8a.8.8 0 0 1-.8-.8v-4.5h-4.5a.8.8 0 0 1-.8-.8v-4.8a.8.8 0 0 1 .8-.8h4.5v-4.5a.8.8 0 0 1 .8-.8z"
        fill="#f3d6e4"
      />
    </svg>
  );
}

/*
 * Letras do logótipo "LOENGO", desenhadas à medida (não é uma fonte): blocos pesados com
 * cantos cortados a 45° e contraformas retangulares estreitas. Cada letra tem 100 de altura;
 * a palavra é inclinada no SVG. Um único caminho (evenodd) para o degradê cobrir a palavra.
 */
const GLYPHS: [number, string][] = [
  // L
  [70, "M10 0H32V72H70V100H12L0 88V10Z"],
  // O
  [88, "M16 0H72L88 16V84L72 100H16L0 84V16ZM35 26L30 31V69L35 74H53L58 69V31L53 26Z"],
  // E
  [72, "M10 0H72V26H32V38H64V62H32V74H72V100H10L0 90V10Z"],
  // N
  [92, "M10 0H32L62 52V0H92V90L82 100H60L30 48V100H0V10Z"],
  // G
  [88, "M16 0H72L88 16V34H58V26H35L30 31V69L35 74H53L58 69V64H46V42H88V84L72 100H16L0 84V16Z"],
  // O
  [88, "M16 0H72L88 16V84L72 100H16L0 84V16ZM35 26L30 31V69L35 74H53L58 69V31L53 26Z"],
];
const GAP = 8;

/** Desloca um caminho com comandos absolutos (M/H/V/L/Z) em x. */
function shift(d: string, dx: number): string {
  return d.replace(/([MLHV])([^MLHVZ]*)/g, (_m, cmd: string, args: string) => {
    const nums = args.trim().split(/[\s,]+/).filter(Boolean).map(Number);
    if (cmd === "V") return `V${nums.join(" ")}`;
    if (cmd === "H") return `H${nums.map((n) => n + dx).join(" ")}`;
    return cmd + nums.map((n, i) => (i % 2 === 0 ? n + dx : n)).join(" ");
  });
}

const WORD_PATH = (() => {
  let x = 0;
  return GLYPHS.map(([w, d]) => {
    const out = shift(d, x);
    x += w + GAP;
    return out;
  }).join("");
})();

/**
 * Texto do logótipo "LOENGO": degradê roxo → ciano → laranja → vermelho, contorno claro por
 * fora, contorno escuro por dentro, faixa de brilho e halo suave. SVG: nítido em qualquer
 * tamanho e sem fundo (assenta em qualquer tema).
 */
export function LoengoWordmark({ className = "loengo-wordmark" }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  const ids = { word: `${id}-w`, fill: `${id}-f`, rim: `${id}-r`, gloss: `${id}-g`, glow: `${id}-b` };
  const word = `#${ids.word}`;
  return (
    <svg className={className} viewBox="0 0 584 136" role="img" aria-label="Loengo">
      <defs>
        <linearGradient id={ids.fill} x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#b14df5" />
          <stop offset="0.3" stopColor="#7c4dff" />
          <stop offset="0.5" stopColor="#1fc8ee" />
          <stop offset="0.74" stopColor="#ff8a3d" />
          <stop offset="1" stopColor="#f0303a" />
        </linearGradient>
        <linearGradient id={ids.rim} x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#f39bff" />
          <stop offset="0.5" stopColor="#ff9ccf" />
          <stop offset="0.8" stopColor="#ffb36b" />
          <stop offset="1" stopColor="#ff6a5c" />
        </linearGradient>
        <linearGradient id={ids.gloss} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0.3" stopColor="#ffffff" stopOpacity="0.38" />
          <stop offset="0.48" stopColor="#ffffff" stopOpacity="0.12" />
          <stop offset="0.5" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
        <filter id={ids.glow} x="-10%" y="-30%" width="120%" height="160%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
        <path id={ids.word} d={WORD_PATH} fillRule="evenodd" />
      </defs>
      <g transform="translate(32 18) skewX(-10)" strokeLinejoin="round" aria-hidden="true">
        <use href={word} fill="none" stroke={`url(#${ids.rim})`} strokeWidth="14" opacity="0.6" filter={`url(#${ids.glow})`} />
        <use href={word} fill="none" stroke={`url(#${ids.rim})`} strokeWidth="14" />
        <use href={word} fill="none" stroke="#1a0d1f" strokeWidth="8" />
        <use href={word} fill={`url(#${ids.fill})`} />
        <use href={word} fill={`url(#${ids.gloss})`} />
        <use href={word} fill="none" stroke="#ffffff" strokeOpacity="0.28" strokeWidth="1.5" />
      </g>
    </svg>
  );
}

/** Fruto + "LOENGO"; com `tagline`, a linha "Plataforma de jogos" por baixo (ecrãs de entrada). */
export function LoengoLogo({ tagline = false }: { tagline?: boolean }) {
  if (tagline) {
    return (
      <span className="loengo-lockup">
        <LoengoWordmark />
        <span className="loengo-tagline">Plataforma de jogos</span>
      </span>
    );
  }
  return (
    <>
      <LoengoMark />
      <LoengoWordmark />
    </>
  );
}
