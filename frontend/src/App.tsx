import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import clsx from "clsx";
import { useEffect, useState } from "react";
import Landing from "./pages/Landing";
import Studio from "./pages/Studio";
import DishPage from "./pages/DishPage";
import Explorer from "./pages/Explorer";
import Saved from "./pages/Saved";
import RecipeCheck from "./pages/RecipeCheck";
import Profile from "./pages/Profile";
import Guardrail from "./pages/Guardrail";
import WhatsIn from "./pages/WhatsIn";
import { api } from "./lib/api";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={clsx("flex items-center gap-2.5", className)}>
      <svg width="26" height="26" viewBox="0 0 64 64" aria-hidden>
        <circle cx="20" cy="22" r="7" fill="#d99a2b" /><circle cx="44" cy="22" r="7" fill="#3f7d5a" /><circle cx="32" cy="44" r="7" fill="#c8643b" />
        <path d="M20 22L44 22L32 44Z" fill="none" stroke="#f4efe6" strokeWidth="2.5" />
      </svg>
      <span className="font-serif text-[21px] tracking-tight">FoodForge</span>
    </span>
  );
}

function Nav() {
  const { pathname } = useLocation();
  const [health, setHealth] = useState<{ nodes: number; llm: string } | null>(null);
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  const link = (to: string, label: string) => (
    <NavLink to={to} className={({ isActive }) => clsx("rounded-full px-3.5 py-1.5 text-[13px] transition-colors",
      isActive ? "bg-cream-100 text-coal-900" : "text-cream-300 hover:text-cream-50")}>{label}</NavLink>
  );
  const small = (to: string, label: string) => (
    <NavLink to={to} className={({ isActive }) => clsx("rounded-full px-2 py-1 text-[12px] transition-colors",
      isActive ? "text-cream-50" : "text-cream-500 hover:text-cream-200")}>{label}</NavLink>
  );
  return (
    <header className={clsx("sticky top-0 z-40 border-b hairline backdrop-blur-md", pathname === "/" ? "bg-coal-900/70" : "bg-coal-900/90")}>
      <div className="mx-auto flex h-14 max-w-[1500px] items-center justify-between px-5">
        <NavLink to="/"><Logo /></NavLink>
        <nav className="flex items-center gap-1">
          {link("/check", "Safety check")}
          {link("/whats-in", "What's in it")}
          {link("/me", "Household")}
          {link("/explore", "Food graph")}
          <span className="mx-2 h-4 w-px bg-cream-100/15" />
          <span className="hidden text-[11px] uppercase tracking-wider text-cream-500 lg:inline">More</span>
          {small("/recipe", "Recipe notes")}
          {small("/studio", "Invent")}
          {small("/saved", "Saved")}
        </nav>
        <div className="hidden items-center gap-2 font-mono text-[10.5px] text-cream-400 md:flex" title={health?.llm}>
          <span className={clsx("h-1.5 w-1.5 rounded-full", health ? "bg-forest-400" : "bg-ember-500")} />
          {health ? `Relate · ${health.nodes} nodes` : "backend offline"}
        </div>
      </div>
    </header>
  );
}

export default function App() {
  return (
    <div className="min-h-full">
      <Nav />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/studio" element={<Studio />} />
        <Route path="/dish/:id" element={<DishPage />} />
        <Route path="/explore" element={<Explorer />} />
        <Route path="/saved" element={<Saved />} />
        <Route path="/check" element={<Guardrail />} />
        <Route path="/whats-in" element={<WhatsIn />} />
        <Route path="/recipe" element={<RecipeCheck />} />
        <Route path="/me" element={<Profile />} />
      </Routes>
    </div>
  );
}
