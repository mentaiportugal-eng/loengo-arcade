/**
 * Logótipo Loengo — conceito "O com folha" (docs/brand/loengo-brand-board.html).
 *
 * O nome é o logótipo: lettering próprio, pesado, com cantos cortados a 45° e inclinado 10°,
 * numa só cor (o loengo, a casca ameixa do fruto). A folha verde presa ao último O faz desse O
 * o fruto. O símbolo (ícones, favicon, perfil) é esse O com a folha.
 *
 * As cores vêm do CSS (`color` e `--loengo-leaf`): em fundos de cor ou fotos usa-se a versão
 * branca (`color: #fff`), e a uma cor a folha herda a cor do nome.
 */

/*
 * Letras de "LOENGO", desenhadas à medida (não é uma fonte): cada letra tem 100 de altura e
 * contraformas retangulares estreitas. Um único caminho (evenodd) para a palavra inteira.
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
const O_GLYPH = GLYPHS[1]![1];

/** Folha presa ao canto chanfrado do O, deitada para a direita (não se lê como acento). */
const LEAF = "M-4 2C0-12 12-22 30-22C28-7 16 2-4 2Z";
const LEAF_AT = "translate(80 8) rotate(28)";

/** Desloca um caminho com comandos absolutos (M/H/V/L/Z) em x. */
function shift(d: string, dx: number): string {
  return d.replace(/([MLHV])([^MLHVZ]*)/g, (_m, cmd: string, args: string) => {
    const nums = args.trim().split(/[\s,]+/).filter(Boolean).map(Number);
    if (cmd === "V") return `V${nums.join(" ")}`;
    if (cmd === "H") return `H${nums.map((n) => n + dx).join(" ")}`;
    return cmd + nums.map((n, i) => (i % 2 === 0 ? n + dx : n)).join(" ");
  });
}

const { WORD_PATH, WORD_WIDTH, LAST_O_X } = (() => {
  let x = 0;
  const parts: string[] = [];
  let lastStart = 0;
  for (const [w, d] of GLYPHS) {
    lastStart = x;
    parts.push(shift(d, x));
    x += w + GAP;
  }
  return { WORD_PATH: parts.join(""), WORD_WIDTH: x - GAP, LAST_O_X: lastStart };
})();

/** Proporção do nome (largura / altura), para o CSS reservar o espaço certo. */
export const WORDMARK_VIEWBOX = `0 -22 ${WORD_WIDTH + 62} 134`;

/** Símbolo: o O com a folha. `mono` = tudo na cor do texto (uma cor). */
export function LoengoMark({ size = 28, mono = false }: { size?: number; mono?: boolean }) {
  return (
    <svg className="loengo-mark" viewBox="-8 -28 136 136" width={size} height={size} aria-hidden="true">
      <g transform="skewX(-10) translate(14 0)">
        <path fillRule="evenodd" fill="currentColor" d={O_GLYPH} />
        <path transform={LEAF_AT} fill={mono ? "currentColor" : "var(--loengo-leaf, #6cc08a)"} d={LEAF} />
      </g>
    </svg>
  );
}

/** O nome "LOENGO" com a folha no último O. */
export function LoengoWordmark({ className = "loengo-wordmark", mono = false }: { className?: string; mono?: boolean }) {
  return (
    <svg className={className} viewBox={WORDMARK_VIEWBOX} role="img" aria-label="Loengo">
      <g transform="translate(20 6) skewX(-10)">
        <path fillRule="evenodd" fill="currentColor" d={WORD_PATH} />
        <path
          transform={`translate(${LAST_O_X} 0) ${LEAF_AT}`}
          fill={mono ? "currentColor" : "var(--loengo-leaf, #6cc08a)"}
          d={LEAF}
        />
      </g>
    </svg>
  );
}

/** O nome; com `tagline`, a linha "Plataforma de jogos" por baixo (ecrãs de entrada). */
export function LoengoLogo({ tagline = false }: { tagline?: boolean }) {
  if (tagline) {
    return (
      <span className="loengo-lockup">
        <LoengoWordmark />
        <span className="loengo-tagline">Plataforma de jogos</span>
      </span>
    );
  }
  return <LoengoWordmark />;
}
