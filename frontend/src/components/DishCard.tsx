import { Link } from "react-router-dom";
import { Clock, ChefHat, ArrowUpRight } from "lucide-react";
import type { Dish } from "../lib/api";
import PlateArt from "./PlateArt";
import { Badge, ScoreRing } from "./ui";

export const NOVELTY_TONE: Record<string, "green" | "saffron" | "ember" | "default"> = {
  Familiar: "green", Unexpected: "saffron", Experimental: "ember", "Highly unconventional": "ember",
};

export default function DishCard({ dish, index = 0 }: { dish: Dish; index?: number }) {
  const mech = dish.paths.find((p) => ["flavor_balance", "umami_synergy", "compound_to_flavor", "shared_compound", "flavor_harmony"].includes(p.kind)) ?? dish.paths[0];
  return (
    <article className="group flex animate-rise flex-col overflow-hidden rounded-lg border hairline bg-coal-850 transition-colors hover:border-cream-100/20"
      style={{ animationDelay: `${index * 110}ms` }}>
      <div className="relative flex justify-center border-b hairline bg-coal-900 pb-2 pt-6">
        <PlateArt seed={dish.id} ingredients={dish.ingredients} size={230} />
        <div className="absolute left-4 top-4"><Badge tone={NOVELTY_TONE[dish.novelty.label]}>{dish.novelty.label}</Badge></div>
        <div className="absolute right-4 top-4 font-mono text-[11px] text-cream-400">{dish.cuisine_inspiration || dish.cuisine_names.join(" · ")}</div>
      </div>
      <div className="flex flex-1 flex-col p-6">
        <h3 className="font-semibold tracking-tight text-[24px] leading-tight text-cream-50">{dish.name}</h3>
        <p className="mt-2 line-clamp-3 text-[13.5px] leading-relaxed text-cream-300">{dish.description}</p>
        <div className="mt-5 flex justify-between">
          <ScoreRing value={dish.scores.novelty} label="Novelty" color="#cf4a2c" size={58} />
          <ScoreRing value={dish.scores.flavor_coherence} label="Flavor" color="#c98a1a" size={58} />
          <ScoreRing value={dish.scores.graph_support} label="Graph" color="#2e8a5a" size={58} />
          <ScoreRing value={dish.scores.compatibility} label="Overall" color="#111110" size={58} />
        </div>
        {mech && (
          <div className="mt-5 rounded-md border hairline bg-coal-900/60 p-3">
            <div className="eyebrow mb-1 text-[12px]">{mech.label}</div>
            <div className="font-mono text-[11px] leading-relaxed text-cream-200">{mech.text}</div>
          </div>
        )}
        {dish.coverage && dish.coverage.of > 0 && (
          <div className="mt-4 text-[12px] text-cream-300" title={dish.coverage.missing.length ? `Not used: ${dish.coverage.missing.join(", ")}` : "Uses everything you listed"}>
            Uses <b className="text-saffron-300">{dish.coverage.used.length}/{dish.coverage.of}</b> of your ingredients
            {dish.coverage.missing.length > 0 && <span className="text-cream-400"> · skips {dish.coverage.missing.join(", ")}</span>}
          </div>)}
        {dish.feedback && dish.feedback.pairs > 0 && (
          <div className={`mt-1 text-[12px] ${dish.feedback.score > 0 ? "text-forest-300" : "text-ember-300"}`}>
            {dish.feedback.score > 0 ? "Boosted" : "Lowered"} by ratings on {dish.feedback.pairs} ingredient pair{dish.feedback.pairs > 1 ? "s" : ""}
          </div>)}
        {dish.shopping_list && (
          <div className="mt-1 text-[12px] text-cream-400">
            {dish.shopping_list.length === 0 ? <span className="text-forest-300">Nothing to buy</span>
              : <>To buy: <span className="text-cream-200">{dish.shopping_list.map((x) => x.name.split(" (")[0]).join(", ")}</span></>}
          </div>)}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {dish.ingredients.map((i) => (
            <span key={i.id} className={i.anchor ? "rounded-full bg-saffron-400/15 px-2 py-0.5 text-[11px] text-saffron-300" : "rounded-full bg-coal-700 px-2 py-0.5 text-[11px] text-cream-300"}>{i.name}</span>
          ))}
        </div>
        <div className="mt-auto flex items-center justify-between pt-6">
          <div className="flex gap-4 text-[12px] text-cream-400">
            <span className="flex items-center gap-1"><Clock size={13} />{dish.minutes} min</span>
            <span className="flex items-center gap-1"><ChefHat size={13} />{dish.difficulty}</span>
          </div>
          <Link to={`/dish/${dish.id}`} className="flex items-center gap-1 text-[13px] font-medium text-saffron-300 hover:text-saffron-200">
            Open recipe & graph <ArrowUpRight size={14} />
          </Link>
        </div>
      </div>
    </article>
  );
}
