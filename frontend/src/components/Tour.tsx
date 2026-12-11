// First-visit guided tour. Each step opens a page and points at one thing on it.
// Hand-rolled: a spotlight box (its huge box-shadow dims the rest of the page) and a small card beside it.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { X } from "lucide-react";

type Step = { route?: string; target?: string; title: string; body: string };

const STEPS: Step[] = [
  { route: "/", title: "Welcome to FoodForge",
    body: "FoodForge finds allergens that hide inside the foods a dish is made from, and shows the chain of ingredients that proves it. This tour takes about a minute. You can leave it at any point and reopen it from Tour in the top bar." },
  { route: "/check", target: '[data-tour="check-examples"]', title: "1. Check a dish",
    body: "Type a dish or a menu line, choose the allergies, and run the check. Or click one of these examples. Try the Caesar salad: the answer is unsafe, and the path below it shows exactly where the fish comes from." },
  { route: "/whats-in", target: '[data-tour="whats-in-search"]', title: "2. Look inside a food",
    body: "Name any food to see everything it is made of, layer by layer, and every allergen those layers reach. Ponzu is a good one to try." },
  { route: "/me", target: '[data-tour="households"]', title: "3. Save a household",
    body: "Store a household's allergies and diets once. Safety checks can then apply them automatically, and so can an AI agent that uses the same household." },
  { route: "/explore", target: '[data-tour="explorer"]', title: "4. Browse the graph",
    body: "Everything FoodForge knows is a node or an edge in this graph. Search for an ingredient and expand it to see how it connects." },
  { route: "/connect", target: '[data-tour="key-form"]', title: "5. Get an API key",
    body: "Want your own AI assistant to run these checks? Generate a key here. It is shown once, so copy it somewhere safe." },
  { route: "/connect", target: '[data-tour="client-setup"]', title: "6. Plug it into your MCP client",
    body: "Pick your client and copy the snippet. Your key is already filled in. Then ask your assistant about a dish and it will call check_safety for you." },
  { target: '[data-tour="tour-button"]', title: "That's it",
    body: "You can replay this tour any time from Tour in the top bar, or from the menu on a phone." },
];

export const TOUR_KEY = "ff-tour-done";
const PAD = 8;

function visibleRect(sel?: string): DOMRect | null {
  if (!sel) return null;
  for (const el of Array.from(document.querySelectorAll(sel))) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return r;
  }
  return null;
}

export default function Tour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [ready, setReady] = useState(false);
  const nav = useNavigate();
  const { pathname } = useLocation();
  const cardRef = useRef<HTMLDivElement>(null);
  const step = STEPS[i];
  const last = i === STEPS.length - 1;

  useEffect(() => { if (open) setI(0); }, [open]);

  const finish = useCallback(() => {
    try { localStorage.setItem(TOUR_KEY, "1"); } catch {}
    onClose();
  }, [onClose]);

  // Go to the step's page, then wait for its target to render (pages load lazily).
  useEffect(() => {
    if (!open) return;
    setReady(false);
    if (step.route && step.route !== pathname) { nav(step.route); return; }
    let tries = 0, timer = 0;
    const find = () => {
      const el = step.target ? document.querySelector(step.target) : null;
      const r = visibleRect(step.target);
      if (r || !step.target || tries++ > 25) {
        if (el && r) {
          el.scrollIntoView({ block: "center", behavior: "auto" });
          setRect(visibleRect(step.target));
        } else setRect(null);
        setReady(true);
      } else timer = window.setTimeout(find, 80);
    };
    find();
    return () => window.clearTimeout(timer);
  }, [open, i, pathname, step.route, step.target, nav]);

  // Follow the target on scroll and resize.
  useEffect(() => {
    if (!open || !step.target) return;
    const update = () => setRect(visibleRect(step.target));
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => { window.removeEventListener("resize", update); window.removeEventListener("scroll", update, true); };
  }, [open, step.target]);

  // Keyboard: Esc closes, arrows move. Focus the card so screen readers announce each step.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight") setI((x) => Math.min(x + 1, STEPS.length - 1));
      else if (e.key === "ArrowLeft") setI((x) => Math.max(x - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, finish]);
  useLayoutEffect(() => { if (open && ready) cardRef.current?.focus(); }, [open, ready, i]);

  if (!open) return null;

  // Place the card under the target, or above it when there's no room, or centred when there's no target.
  const W = Math.min(360, window.innerWidth - 24);
  let style: React.CSSProperties;
  if (rect) {
    const below = rect.bottom + PAD + 12;
    const roomBelow = window.innerHeight - below > 230;
    const left = Math.min(Math.max(12, rect.left), window.innerWidth - W - 12);
    style = roomBelow ? { top: below, left, width: W } : { bottom: window.innerHeight - rect.top + PAD + 12, left, width: W };
  } else {
    style = { top: "50%", left: "50%", width: Math.min(420, window.innerWidth - 24), transform: "translate(-50%, -50%)" };
  }

  return (
    <div className="fixed inset-0 z-[60]" aria-live="polite">
      {rect ? (
        <div aria-hidden className="pointer-events-none fixed rounded-lg ring-2 ring-cream-50 transition-all duration-200"
          style={{ top: rect.top - PAD, left: rect.left - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2,
            boxShadow: "0 0 0 9999px rgba(17,17,16,.45)" }} />
      ) : <div aria-hidden className="fixed inset-0 bg-[rgba(17,17,16,.45)]" />}
      {/* clicks outside the card do nothing, so the tour isn't lost by accident */}
      <div className="fixed inset-0" onClick={(e) => e.stopPropagation()} />
      {ready && (
        <div className="fixed" style={style}>
        <div key={i} ref={cardRef} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body"
          className="rounded-lg border hairline bg-white p-5 shadow-[0_12px_40px_-12px_rgba(0,0,0,.35)] outline-none animate-rise">
          <div className="flex items-start justify-between gap-3">
            <h2 id="tour-title" className="text-[16px] font-semibold tracking-tight text-cream-50">{step.title}</h2>
            <button type="button" onClick={finish} aria-label="Close the tour" className="-mr-1 -mt-1 grid h-7 w-7 place-items-center rounded text-cream-400 hover:bg-coal-800 hover:text-cream-50"><X size={15} /></button>
          </div>
          <p id="tour-body" className="mt-2 text-[13.5px] leading-relaxed text-cream-300">{step.body}</p>
          <div className="mt-5 flex items-center justify-between gap-3">
            <span className="text-[12px] tabular-nums text-cream-400">{i + 1} of {STEPS.length}</span>
            <div className="flex items-center gap-2">
              {i === 0 ? <button type="button" onClick={finish} className="rounded-md px-3 py-1.5 text-[13px] text-cream-400 hover:text-cream-50">Skip</button>
                : <button type="button" onClick={() => setI(i - 1)} className="rounded-md px-3 py-1.5 text-[13px] text-cream-300 hover:bg-coal-800">Back</button>}
              <button type="button" onClick={() => (last ? finish() : setI(i + 1))}
                className="rounded-md bg-cream-50 px-4 py-1.5 text-[13px] font-medium text-white hover:bg-cream-200">{last ? "Done" : i === 0 ? "Show me around" : "Next"}</button>
            </div>
          </div>
          <div className="mt-4 flex gap-1" aria-hidden>{STEPS.map((_, k) => <span key={k} className={`h-1 flex-1 rounded-full ${k <= i ? "bg-cream-50" : "bg-coal-700"}`} />)}</div>
        </div>
        </div>
      )}
    </div>
  );
}
