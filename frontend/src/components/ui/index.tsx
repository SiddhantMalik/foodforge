// Small shadcn-style primitives (hand-rolled with Tailwind; no runtime dependency).
import clsx from "clsx";
import React from "react";

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "outline" | "cream";
  size?: "sm" | "md" | "lg";
};
export function Button({ variant = "primary", size = "md", className, ...p }: BtnProps) {
  return (
    <button
      {...p}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-full font-medium transition-all duration-200 disabled:opacity-40 disabled:pointer-events-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-saffron-400",
        size === "sm" && "h-8 px-3 text-xs", size === "md" && "h-10 px-5 text-sm", size === "lg" && "h-12 px-7 text-[15px]",
        variant === "primary" && "bg-saffron-400 text-coal-900 hover:bg-saffron-300",
        variant === "secondary" && "bg-forest-600 text-cream-50 hover:bg-forest-500",
        variant === "ghost" && "text-cream-200 hover:bg-coal-700",
        variant === "outline" && "border border-cream-100/15 text-cream-100 hover:border-cream-100/40 hover:bg-coal-800",
        variant === "cream" && "bg-cream-100 text-coal-900 hover:bg-cream-50",
        className,
      )}
    />
  );
}

export function Badge({ className, children, tone = "default" }: { className?: string; children: React.ReactNode; tone?: "default" | "green" | "saffron" | "ember" | "dark" }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
      tone === "default" && "border-cream-100/15 text-cream-200",
      tone === "green" && "border-forest-500/50 bg-forest-800/50 text-forest-300",
      tone === "saffron" && "border-saffron-500/40 bg-saffron-500/10 text-saffron-300",
      tone === "ember" && "border-ember-500/40 bg-ember-500/10 text-ember-300",
      tone === "dark" && "border-coal-900/15 text-coal-800",
      className)}>{children}</span>
  );
}

export function Card({ className, children, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...p} className={clsx("rounded-2xl border hairline bg-coal-850", className)}>{children}</div>;
}

export function Chip({ active, onClick, children, className }: { active?: boolean; onClick?: () => void; children: React.ReactNode; className?: string }) {
  return (
    <button type="button" onClick={onClick}
      className={clsx("rounded-full border px-3 py-1 text-xs transition-colors",
        active ? "border-forest-400 bg-forest-700/60 text-cream-50" : "border-cream-100/12 text-cream-300 hover:border-cream-100/30 hover:text-cream-100",
        className)}>
      {children}
    </button>
  );
}

export function Label({ children, hint }: { children: React.ReactNode; hint?: string }) {
  return (
    <div className="mb-2 flex items-baseline justify-between">
      <span className="eyebrow">{children}</span>
      {hint && <span className="text-[11px] text-cream-400/70">{hint}</span>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={clsx("inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent", className)} />;
}

export function ScoreBar({ label, value, color = "#e6b84f", hint }: { label: string; value: number; color?: string; hint?: string }) {
  return (
    <div title={hint}>
      <div className="mb-1 flex justify-between text-[12px]"><span className="text-cream-300">{label}</span><span className="font-mono text-cream-100">{Math.round(value * 100)}</span></div>
      <div className="h-1.5 rounded-full bg-coal-700"><div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.max(2, value * 100)}%`, background: color }} /></div>
    </div>
  );
}

export function ScoreRing({ value, label, color = "#e6b84f", size = 64 }: { value: number; label: string; color?: string; size?: number }) {
  const r = size / 2 - 5, c = 2 * Math.PI * r;
  return (
    <div className="flex flex-col items-center gap-1">
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#2e2a22" strokeWidth="4" fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="4" fill="none" strokeLinecap="round" transform={`rotate(-90 ${size / 2} ${size / 2})`}
          strokeDasharray={c} strokeDashoffset={c * (1 - value)} style={{ transition: "stroke-dashoffset .9s ease" }} />
        <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="fill-cream-50 font-mono" style={{ fontSize: size / 4.2 }}>{Math.round(value * 100)}</text>
      </svg>
      <span className="text-[10px] uppercase tracking-[0.14em] text-cream-400">{label}</span>
    </div>
  );
}
