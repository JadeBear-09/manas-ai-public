/*
 * Original line-art lotus glyphs for the seven chakras, drawn from geometry (petal count + inner shape).
 * They are decoration only: the chakras come from the yoga/tantra tradition, not from Charaka's
 * Manas Prakriti, so nothing here is tied to a Guna, a type or a result, and no meaning is shown in the UI.
 * Every glyph is aria-hidden. Colours are the --chakra-* tokens in globals.css.
 */

type Inner = "square" | "crescent" | "triangle" | "hexagram" | "triangle-circle" | "eye" | "crown" | "dot" | "none";

interface Glyph {
  petals: number;
  inner: Inner;
  color: string; // CSS colour, usually a token
  rings?: number; // extra inner petal rings (the crown has two)
}

/** Root (1) to crown (7), the classical petal counts and inner figures. */
export const CHAKRAS: Glyph[] = [
  { petals: 4, inner: "square", color: "var(--chakra-1)" },
  { petals: 6, inner: "crescent", color: "var(--chakra-2)" },
  { petals: 10, inner: "triangle", color: "var(--chakra-3)" },
  { petals: 12, inner: "hexagram", color: "var(--chakra-4)" },
  { petals: 16, inner: "triangle-circle", color: "var(--chakra-5)" },
  { petals: 2, inner: "eye", color: "var(--chakra-6)" },
  { petals: 20, inner: "crown", color: "var(--chakra-7)", rings: 1 },
];

const R0 = 22; // radius of the central circle
const TIP = 46; // radius the petal tips reach

const pt = (r: number, a: number) => `${(r * Math.cos(a)).toFixed(2)} ${(r * Math.sin(a)).toFixed(2)}`;

/** One ring of pointed petals around the centre; the first petal points straight up. */
function petalRing(n: number, base: number, tip: number, offset = 0): string {
  const half = Math.min(Math.PI / n, 0.75) * 0.92;
  let d = "";
  for (let i = 0; i < n; i++) {
    const a = -Math.PI / 2 + offset + (i * 2 * Math.PI) / n;
    const bulge = base + (tip - base) * 0.62;
    d +=
      `M${pt(base, a - half)}` +
      `Q${pt(bulge, a - half * 1.05)} ${pt(tip, a)}` +
      `Q${pt(bulge, a + half * 1.05)} ${pt(base, a + half)}`;
  }
  return d;
}

/** A regular polygon path, `rot` in radians from pointing up. */
function polygon(sides: number, r: number, rot = 0): string {
  const pts = Array.from({ length: sides }, (_, i) => pt(r, -Math.PI / 2 + rot + (i * 2 * Math.PI) / sides));
  return `M${pts.join("L")}Z`;
}

const DOWN = Math.PI; // rotate a triangle to point down

function InnerShape({ inner }: { inner: Inner }) {
  switch (inner) {
    case "square":
      return (
        <>
          <rect x={-14} y={-14} width={28} height={28} />
          <path d={polygon(3, 8, DOWN)} />
        </>
      );
    case "crescent":
      return <path d="M-15 -4 A15 15 0 0 0 15 -4 A18 18 0 0 1 -15 -4Z" />;
    case "triangle":
      return <path d={polygon(3, 15, DOWN)} />;
    case "hexagram":
      return (
        <>
          <path d={polygon(3, 15)} />
          <path d={polygon(3, 15, DOWN)} />
        </>
      );
    case "triangle-circle":
      return (
        <>
          <path d={polygon(3, 16, DOWN)} />
          <circle r={6} />
        </>
      );
    case "eye":
      return (
        <>
          <path d={polygon(3, 13, DOWN)} />
          <circle r={4} />
        </>
      );
    case "crown":
      return (
        <>
          <circle r={11} />
          <circle r={3.5} fill="currentColor" />
        </>
      );
    case "dot":
      return <circle r={5} fill="currentColor" />;
    case "none":
      return null;
  }
}

/** A single glyph. Pass one of CHAKRAS, or your own petals/inner (the header mark uses 8 petals and a dot). */
export function Chakra({
  petals,
  inner,
  color,
  rings = 0,
  size = 48,
  strokeWidth = 2,
  className = "",
  style,
}: Glyph & { size?: number | string; strokeWidth?: number; className?: string; style?: React.CSSProperties }) {
  // Two petals (the brow chakra) are drawn as wide wings to the sides, not up and down.
  const ring = petals === 2 ? petalRing(2, R0, TIP + 4, Math.PI / 2) : petalRing(petals, R0, TIP);
  const inner2 = rings ? petalRing(petals, R0 * 0.7, R0 + 9, Math.PI / petals) : "";
  return (
    <svg
      viewBox="-50 -50 100 100"
      width={size}
      height={size}
      aria-hidden
      focusable="false"
      className={className}
      style={{ color, ...style }}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      <circle r={R0} fill="currentColor" fillOpacity={0.08} />
      <path d={ring} fill="currentColor" fillOpacity={0.06} />
      {inner2 && <path d={inner2} strokeWidth={strokeWidth * 0.75} />}
      <InnerShape inner={inner} />
    </svg>
  );
}

/** The app's small lotus mark (header, loader): not one of the seven, just a lotus. */
export function LotusMark({ size = 20, className = "" }: { size?: number | string; className?: string }) {
  return <Chakra petals={8} inner="dot" color="currentColor" size={size} strokeWidth={6} className={className} />;
}

/**
 * The seven glyphs in a column (crown on top, as in a seated figure) or a row (root to crown).
 * They rise in one after another from the root; reduced motion shows them at once.
 */
export function ChakraColumn({
  direction = "column",
  size = 40,
  className = "",
}: {
  direction?: "column" | "row";
  size?: number;
  className?: string;
}) {
  const list = direction === "column" ? [...CHAKRAS].reverse() : CHAKRAS;
  return (
    <div aria-hidden className={`flex items-center ${direction === "column" ? "flex-col" : "flex-row"} ${className}`}>
      {list.map((c, i) => {
        const fromRoot = direction === "column" ? list.length - 1 - i : i;
        return (
          <Chakra
            key={c.petals + c.inner}
            {...c}
            size={size}
            className="animate-rise"
            style={{ animationDelay: `${120 + fromRoot * 110}ms` }}
          />
        );
      })}
    </div>
  );
}
