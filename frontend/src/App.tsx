import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import clsx from "clsx";
import { Suspense, lazy, useEffect, useState } from "react";
import { Compass, Menu, X } from "lucide-react";
import Landing from "./pages/Landing";
import { api } from "./lib/api";
import Tour, { TOUR_KEY } from "./components/Tour";

// Landing ships in the main bundle; every other page (and React Flow with it) loads on demand.
const Studio = lazy(() => import("./pages/Studio"));
const DishPage = lazy(() => import("./pages/DishPage"));
const Explorer = lazy(() => import("./pages/Explorer"));
const Saved = lazy(() => import("./pages/Saved"));
const RecipeCheck = lazy(() => import("./pages/RecipeCheck"));
const Profile = lazy(() => import("./pages/Profile"));
const Guardrail = lazy(() => import("./pages/Guardrail"));
const WhatsIn = lazy(() => import("./pages/WhatsIn"));
const Connect = lazy(() => import("./pages/Connect"));

export function Logo({ className }: { className?: string }) {
  return (
    <span className={clsx("flex items-center gap-2", className)}>
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden>
        <rect width="24" height="24" rx="5" fill="#111110" />
        <circle cx="7" cy="8" r="2.2" fill="#fff" /><circle cx="17" cy="8" r="2.2" fill="#fff" /><circle cx="12" cy="17" r="2.2" fill="#e5533a" />
        <path d="M7 8h10M7 8l5 9M17 8l-5 9" stroke="#fff" strokeWidth="1.3" />
      </svg>
      <span className="text-[15px] font-semibold tracking-tight text-cream-50">FoodForge</span>
    </span>
  );
}

const PRIMARY = [["/check", "Safety check"], ["/whats-in", "What's in it"], ["/me", "Households"], ["/explore", "Food graph"], ["/connect", "Connect"]];
const SECONDARY = [["/recipe", "Recipe check"], ["/studio", "Invent"], ["/saved", "Saved"]];

function Nav({ onTour }: { onTour: () => void }) {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState<{ nodes: number; llm: string } | null>(null);
  const [checked, setChecked] = useState(false);
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)).finally(() => setChecked(true)); }, []);
  useEffect(() => setOpen(false), [pathname]);
  const link = (to: string, label: string, muted = false) => (
    <NavLink key={to} to={to} data-tour={`nav${to}`} className={({ isActive }) => clsx("relative whitespace-nowrap px-2.5 py-1.5 text-[13.5px] transition-colors",
      isActive ? "font-medium text-cream-50 after:absolute after:inset-x-2.5 after:-bottom-[13px] after:h-[2px] after:bg-cream-50"
        : muted ? "text-cream-400 hover:text-cream-50" : "text-cream-300 hover:text-cream-50")}>{label}</NavLink>
  );
  const status = (
    <span className="flex items-center gap-1.5 text-[12px] text-cream-400" title={health?.llm}>
      <span className={clsx("h-1.5 w-1.5 rounded-full", health ? "bg-forest-400" : checked ? "bg-ember-500" : "bg-coal-500")} />
      {health ? `${health.nodes.toLocaleString()} nodes` : checked ? "API offline" : "Connecting"}
    </span>
  );
  return (
    <header className="sticky top-0 z-40 border-b hairline bg-white/95 backdrop-blur">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-1.5 focus:text-[13px] focus:shadow">Skip to content</a>
      <div className="mx-auto flex h-14 max-w-[1240px] items-center justify-between gap-6 px-5">
        <NavLink to="/" aria-label="FoodForge home"><Logo /></NavLink>
        <nav aria-label="Main" className="hidden flex-1 items-center gap-0.5 lg:flex">
          {PRIMARY.map(([to, l]) => link(to, l))}
          <span className="mx-2 h-4 w-px bg-cream-100/15" aria-hidden />
          {SECONDARY.map(([to, l]) => link(to, l, true))}
        </nav>
        <div className="hidden items-center gap-4 lg:flex">
          <button type="button" data-tour="tour-button" onClick={onTour} className="flex items-center gap-1.5 rounded-md px-2 py-1 text-[13px] text-cream-300 hover:bg-coal-800 hover:text-cream-50">
            <Compass size={14} aria-hidden />Tour</button>
          <span className="hidden xl:block">{status}</span>
        </div>
        <button type="button" className="-mr-2 grid h-9 w-9 place-items-center rounded-md text-cream-200 hover:bg-coal-800 lg:hidden"
          aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen(!open)}>
          {open ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Main" className="border-t hairline bg-white px-5 pb-4 pt-2 lg:hidden">
          {[...PRIMARY, ...SECONDARY].map(([to, l]) => (
            <NavLink key={to} to={to} className={({ isActive }) => clsx("block border-b hairline py-3 text-[15px]", isActive ? "font-medium text-cream-50" : "text-cream-300")}>{l}</NavLink>
          ))}
          <div className="flex items-center justify-between pt-3">{status}
            <button type="button" onClick={() => { setOpen(false); onTour(); }} className="flex items-center gap-1.5 text-[14px] text-cream-200"><Compass size={15} aria-hidden />Take the tour</button>
          </div>
        </nav>
      )}
    </header>
  );
}

function NotFound() {
  return (
    <main className="mx-auto max-w-[1240px] px-5 py-24">
      <h1 className="text-3xl font-semibold tracking-tight text-cream-50">Page not found</h1>
      <p className="mt-2 text-cream-400">There is nothing at this address.</p>
      <NavLink to="/check" className="mt-6 inline-block text-[14px] font-medium text-accent-500 hover:underline">Go to the safety check</NavLink>
    </main>
  );
}

function Footer() {
  return (
    <footer className="border-t hairline bg-white">
      <div className="mx-auto flex max-w-[1240px] flex-col gap-2 px-5 py-8 text-[12.5px] text-cream-400 md:flex-row md:justify-between">
        <span>FoodForge runs on Relate, the embedded graph database by Neo4j.</span>
        <span>Not medical advice. Recipes and brands vary, so always read the label.</span>
      </div>
    </footer>
  );
}

export default function App() {
  // The tour opens by itself on a first visit; afterwards it's one click away in the top bar.
  const [tour, setTour] = useState(false);
  useEffect(() => {
    let seen = true;
    try { seen = !!localStorage.getItem(TOUR_KEY); } catch {}
    if (!seen && !navigator.webdriver) { const t = setTimeout(() => setTour(true), 700); return () => clearTimeout(t); }
  }, []);
  return (
    <div className="flex min-h-full flex-col">
      <Nav onTour={() => setTour(true)} />
      <Tour open={tour} onClose={() => setTour(false)} />
      <div id="main" className="flex-1">
      <Suspense fallback={<div className="mx-auto max-w-[1240px] px-5 py-16 text-[14px] text-cream-400">Loading…</div>}>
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
        <Route path="/connect" element={<Connect />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
      </div>
      <Footer />
    </div>
  );
}
