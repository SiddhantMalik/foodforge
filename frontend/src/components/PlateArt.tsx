import { useMemo } from "react";
import { CATEGORY_COLORS } from "../lib/theme";

type Ing = { id: string; name: string; category?: string; component: string };

function rng(seed: string) {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619);
  return () => {
    h += 0x6d2b79f5;
    let t = h;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const colorOf = (i: Ing, r: () => number) => {
  const c = CATEGORY_COLORS[i.category || ""] || ["#c9b48a"];
  return c[Math.floor(r() * c.length)];
};

/** Procedural top-down plating: one visual vocabulary per dish component. */
export default function PlateArt({ seed, ingredients, size = 320, dark = false, className }: {
  seed: string; ingredients: Ing[]; size?: number; dark?: boolean; className?: string;
}) {
  const shapes = useMemo(() => {
    const r = rng(seed);
    const out: JSX.Element[] = [];
    const by = (c: string) => ingredients.filter((i) => i.component === c);
    const cx = 200, cy = 200;
    const rot = r() * 360;
    // base: a swoosh (or grain bed)
    by("base").forEach((ing, k) => {
      const col = colorOf(ing, r);
      if (ing.category === "grain" && r() > 0.3) {
        for (let n = 0; n < 140; n++) {
          const a = r() * Math.PI * 2, d = Math.sqrt(r()) * 62;
          out.push(<ellipse key={`g${k}${n}`} cx={cx - 20 + Math.cos(a) * d} cy={cy + 10 + Math.sin(a) * d * 0.8} rx={3.4} ry={1.5}
            transform={`rotate(${r() * 180} ${cx - 20 + Math.cos(a) * d} ${cy + 10 + Math.sin(a) * d * 0.8})`} fill={col} opacity={0.9} />);
        }
      } else {
        out.push(<path key={`b${k}`} d={`M ${cx - 95} ${cy + 40} C ${cx - 40} ${cy - 70}, ${cx + 60} ${cy - 60}, ${cx + 100} ${cy + 15}`}
          stroke={col} strokeWidth={46} strokeLinecap="round" fill="none" opacity={0.92} transform={`rotate(${rot} ${cx} ${cy})`} />);
      }
    });
    // sauce: dots along an arc + a smear
    by("sauce").concat(by("fat")).forEach((ing, k) => {
      const col = colorOf(ing, r);
      const start = r() * Math.PI * 2;
      out.push(<path key={`sm${k}`} d={`M ${cx + 70} ${cy - 70} q 40 40 10 95`} stroke={col} strokeWidth={14} strokeLinecap="round" fill="none" opacity={0.75}
        transform={`rotate(${rot + k * 120} ${cx} ${cy})`} />);
      for (let n = 0; n < 7; n++) {
        const a = start + n * 0.32, d = 108 - k * 14;
        out.push(<circle key={`s${k}${n}`} cx={cx + Math.cos(a) * d} cy={cy + Math.sin(a) * d} r={7 - n * 0.75} fill={col} />);
      }
    });
    // mains: seared pieces
    by("protein").concat(by("vegetable"), by("dessert")).forEach((ing, k) => {
      const col = colorOf(ing, r);
      const n = 3 + Math.floor(r() * 3);
      for (let j = 0; j < n; j++) {
        const a = (j / n) * Math.PI * 1.3 + k * 1.7 + r() * 0.4, d = 22 + r() * 30;
        const x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d, w = 30 + r() * 16, h = 18 + r() * 10, rr = r() * 180;
        out.push(<g key={`m${k}${j}`} transform={`rotate(${rr} ${x} ${y})`}>
          <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={h / 2.2} fill={col} />
          <rect x={x - w / 2} y={y - h / 2} width={w} height={h * 0.38} rx={h / 4} fill="#000" opacity={0.18} />
        </g>);
      }
    });
    // acid: glossy drops
    by("acid").forEach((ing, k) => {
      const col = colorOf(ing, r);
      for (let j = 0; j < 5; j++) {
        const a = r() * Math.PI * 2, d = 50 + r() * 55;
        const x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d;
        out.push(<g key={`a${k}${j}`}><circle cx={x} cy={y} r={5.5} fill={col} /><circle cx={x - 1.8} cy={y - 1.8} r={1.6} fill="#fff" opacity={0.7} /></g>);
      }
    });
    // aromatic: fine specks
    by("aromatic").forEach((ing, k) => {
      const col = colorOf(ing, r);
      for (let j = 0; j < 40; j++) {
        const a = r() * Math.PI * 2, d = Math.sqrt(r()) * 95;
        out.push(<circle key={`ar${k}${j}`} cx={cx + Math.cos(a) * d} cy={cy + Math.sin(a) * d} r={0.8 + r() * 1.2} fill={col} opacity={0.85} />);
      }
    });
    // crunch: shards
    by("crunch").forEach((ing, k) => {
      const col = colorOf(ing, r);
      for (let j = 0; j < 14; j++) {
        const a = r() * Math.PI * 2, d = 15 + r() * 60;
        const x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d, s = 3 + r() * 5;
        out.push(<polygon key={`c${k}${j}`} points={`${x},${y - s} ${x + s},${y + s * 0.6} ${x - s * 0.8},${y + s * 0.4}`} fill={col}
          transform={`rotate(${r() * 360} ${x} ${y})`} />);
      }
    });
    // garnish: leaves / petals
    by("garnish").forEach((ing, k) => {
      const col = colorOf(ing, r);
      for (let j = 0; j < 6; j++) {
        const a = r() * Math.PI * 2, d = 10 + r() * 55;
        const x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d;
        out.push(<g key={`l${k}${j}`} transform={`rotate(${r() * 360} ${x} ${y})`}>
          <ellipse cx={x} cy={y} rx={9} ry={4} fill={col} />
          <line x1={x - 8} y1={y} x2={x + 8} y2={y} stroke="#000" strokeOpacity={0.2} strokeWidth={0.8} />
        </g>);
      }
    });
    return out;
  }, [seed, ingredients]);

  return (
    <svg viewBox="0 0 400 400" width={size} height={size} className={className} role="img"
      aria-label={`Illustrated plating of ${ingredients.map((i) => i.name).join(", ")}`}>
      <defs>
        <radialGradient id={`plate-${seed}`} cx="45%" cy="40%" r="60%">
          <stop offset="0%" stopColor={dark ? "#2e2a22" : "#fbf8f2"} />
          <stop offset="100%" stopColor={dark ? "#1c1a15" : "#e9e1d2"} />
        </radialGradient>
        <filter id={`sh-${seed}`} x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="14" stdDeviation="14" floodColor="#000" floodOpacity="0.45" />
        </filter>
        <clipPath id={`clip-${seed}`}><circle cx="200" cy="200" r="150" /></clipPath>
      </defs>
      <circle cx="200" cy="200" r="182" fill={`url(#plate-${seed})`} filter={`url(#sh-${seed})`} />
      <circle cx="200" cy="200" r="150" fill="none" stroke={dark ? "#3d382e" : "#d6cbb5"} strokeWidth="1.2" />
      <g clipPath={`url(#clip-${seed})`}>{shapes}</g>
      <ellipse cx="150" cy="120" rx="80" ry="34" fill="#fff" opacity={dark ? 0.03 : 0.25} transform="rotate(-30 150 120)" />
    </svg>
  );
}
