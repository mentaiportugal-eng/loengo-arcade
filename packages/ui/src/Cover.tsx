/**
 * Capas geradas quando o estúdio ainda não enviou arte.
 *
 * Em vez de degradês, cada jogo recebe um campo de cor sólida (o loengo e tons de terra)
 * com um desenho sona (plural lusona), a tradição cokwe do leste de Angola: uma grelha de
 * pontos e uma linha contínua que os contorna sem nunca os tocar. A linha é uma "curva
 * espelho": anda a 45°, reflete nas margens e volta ao início — por isso fecha sempre.
 * Tudo é determinístico a partir do slug: o mesmo jogo tem sempre a mesma capa.
 */
import { useMemo } from "react";

/** [fundo, linha] — fundos escuros o bastante para texto claro (≥ 7:1). */
const PALETTE: [string, string][] = [
  ["#3d1a33", "#e3a1c2"], // loengo maduro
  ["#5a2340", "#f2b8d2"], // loengo ao sol
  ["#7a3322", "#f0b08f"], // terracota
  ["#6b4c12", "#f0cf7a"], // ocre
  ["#24452f", "#9fd6a8"], // floresta (miombo)
  ["#1f3a5f", "#9cc2ee"], // índigo (pano)
  ["#6a2b3b", "#f0a6b6"], // barro rosado
  ["#1d4a4c", "#8fd4cf"], // lagoa
  ["#3d3a35", "#e0d6c4"], // carvão
];

/** Grelhas (colunas × linhas de pontos) com mdc 1: uma só linha cobre o desenho todo. */
const GRIDS: [number, number][] = [
  [3, 4],
  [4, 5],
  [3, 5],
  [2, 3],
  [5, 4],
];

function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return h >>> 0;
}

/** Só aceita imagens https/http (nunca javascript:/data: vindos da API). */
export function safeImage(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}

/**
 * Curva espelho numa grelha m×n: pontos em (2i+1, 2j+1); a linha parte de (0, 1) a 45° e
 * reflete nas margens x∈{0, 2m}, y∈{0, 2n}. Devolve os vértices (pontos de reflexão).
 */
export function mirrorCurve(m: number, n: number): [number, number][] {
  const W = 2 * m;
  const H = 2 * n;
  let x = 0;
  let y = 1;
  let dx = 1;
  let dy = 1;
  const points: [number, number][] = [[x, y]];
  for (let guard = 0; guard < 4 * W * H; guard++) {
    const tx = dx > 0 ? W - x : x;
    const ty = dy > 0 ? H - y : y;
    const t = Math.min(tx, ty);
    x += dx * t;
    y += dy * t;
    if (tx === t) dx = -dx;
    if (ty === t) dy = -dy;
    if (x === points[0]![0] && y === points[0]![1]) break;
    points.push([x, y]);
  }
  return points;
}

/** Caminho SVG com as reflexões arredondadas (como o traço feito com o dedo na areia). */
function roundedPath(points: [number, number][], r: number): string {
  const n = points.length;
  const at = (i: number) => points[((i % n) + n) % n]!;
  const toward = (a: [number, number], b: [number, number], d: number): [number, number] => {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    return [a[0] + ((b[0] - a[0]) * d) / len, a[1] + ((b[1] - a[1]) * d) / len];
  };
  const parts: string[] = [];
  for (let i = 0; i < n; i++) {
    const p = at(i);
    const before = toward(p, at(i - 1), r);
    const after = toward(p, at(i + 1), r);
    parts.push(`${i === 0 ? "M" : "L"}${before[0].toFixed(3)} ${before[1].toFixed(3)}`);
    parts.push(`Q${p[0]} ${p[1]} ${after[0].toFixed(3)} ${after[1].toFixed(3)}`);
  }
  return parts.join("") + "Z";
}

function Sona({ seed, line }: { seed: number; line: string }) {
  const [m, n] = GRIDS[hash(String(seed)) % GRIDS.length]!;
  const d = useMemo(() => roundedPath(mirrorCurve(m, n), 0.45), [m, n]);
  const dots: [number, number][] = [];
  for (let i = 0; i < m; i++) for (let j = 0; j < n; j++) dots.push([2 * i + 1, 2 * j + 1]);
  const pad = 0.9;
  return (
    <svg
      className="baga-cover-art"
      viewBox={`${-pad} ${-pad} ${2 * m + 2 * pad} ${2 * n + 2 * pad}`}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <path d={d} fill="none" stroke={line} strokeOpacity="0.5" strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      {dots.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="0.11" fill={line} fillOpacity="0.75" />
      ))}
    </svg>
  );
}

/** Cores da capa gerada de um jogo (fundo, linha): servem também para tingir o destaque e a página. */
export function coverColors(slug: string): { bg: string; line: string } {
  const [bg, line] = PALETTE[hash(slug) % PALETTE.length]!;
  return { bg, line };
}

export function CoverArt({
  slug,
  title,
  coverUrl,
  showTitle = true,
}: {
  slug: string;
  title: string;
  coverUrl?: string | null;
  showTitle?: boolean;
}) {
  const seed = hash(slug);
  const { bg, line } = coverColors(slug);
  const image = safeImage(coverUrl);
  return (
    <div className={showTitle && !image ? "baga-cover baga-cover--titled" : "baga-cover"} style={{ "--cover-bg": bg } as React.CSSProperties}>
      {image ? (
        <img src={image} alt="" loading="lazy" referrerPolicy="no-referrer" />
      ) : (
        <>
          <Sona seed={seed} line={line} />
          {showTitle && <span className="baga-cover-title">{title}</span>}
        </>
      )}
    </div>
  );
}
