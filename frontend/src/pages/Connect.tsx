import { useEffect, useState } from "react";
import { Check, Copy, KeyRound } from "lucide-react";
import clsx from "clsx";
import { api, getHousehold, IssuedKey, KeyInfo } from "../lib/api";
import { Button, Card, Spinner } from "../components/ui";

const PLACEHOLDER = "YOUR_API_KEY";

function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" onClick={() => navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); })}
      className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-white/15 px-2.5 py-1 text-[12px] text-[#e4e4e7] hover:bg-white/10"
      aria-label={done ? "Copied" : `${label} to clipboard`}>
      {done ? <Check size={13} /> : <Copy size={13} />}{done ? "Copied" : label}
    </button>
  );
}

function Snippet({ title, code }: { title: string; code: string }) {
  return (
    <div className="overflow-hidden rounded-lg bg-[#16161a]">
      <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-2">
        <span className="font-mono text-[12px] text-[#a1a1aa]">{title}</span>
        <CopyButton text={code} />
      </div>
      <pre className="overflow-x-auto p-4 font-mono text-[12.5px] leading-relaxed text-[#e4e4e7]">{code}</pre>
    </div>
  );
}

type Client = { id: string; name: string; steps: string[]; file: string; code: (url: string, key: string) => string };

const CLIENTS: Client[] = [
  { id: "claude-code", name: "Claude Code", file: "terminal",
    steps: ["Run this in a terminal.", "Start Claude Code and type /mcp to check that foodforge is connected."],
    code: (u, k) => `claude mcp add --transport http foodforge ${u} \\\n  --header "Authorization: Bearer ${k}"` },
  { id: "claude-desktop", name: "Claude Desktop", file: "claude_desktop_config.json",
    steps: ["In Claude Desktop, open Settings, then Developer, then Edit Config.",
      "Paste the foodforge entry inside mcpServers (keep any servers you already have).",
      "Save the file and restart Claude Desktop. This uses mcp-remote, so Node.js needs to be installed."],
    code: (u, k) => JSON.stringify({ mcpServers: { foodforge: { command: "npx", args: ["-y", "mcp-remote", u, "--header", "Authorization:${FOODFORGE_AUTH}"], env: { FOODFORGE_AUTH: `Bearer ${k}` } } } }, null, 2) },
  { id: "cursor", name: "Cursor", file: "~/.cursor/mcp.json",
    steps: ["Open ~/.cursor/mcp.json (all projects) or .cursor/mcp.json in one project. Create it if it doesn't exist.",
      "Paste this, save, and check Settings, then MCP, for a green dot next to foodforge."],
    code: (u, k) => JSON.stringify({ mcpServers: { foodforge: { url: u, headers: { Authorization: `Bearer ${k}` } } } }, null, 2) },
  { id: "vscode", name: "VS Code", file: ".vscode/mcp.json",
    steps: ["Create .vscode/mcp.json in your project.", "Paste this and click Start above the server entry. Use Copilot Chat in Agent mode to call the tools."],
    code: (u, k) => JSON.stringify({ servers: { foodforge: { type: "http", url: u, headers: { Authorization: `Bearer ${k}` } } } }, null, 2) },
  { id: "windsurf", name: "Windsurf", file: "~/.codeium/windsurf/mcp_config.json",
    steps: ["Open Windsurf Settings, then Cascade, then Manage MCPs, then View raw config.", "Paste the foodforge entry, save, and refresh the server list."],
    code: (u, k) => JSON.stringify({ mcpServers: { foodforge: { serverUrl: u, headers: { Authorization: `Bearer ${k}` } } } }, null, 2) },
  { id: "curl", name: "Any client / curl", file: "terminal",
    steps: ["Any MCP client that speaks streamable HTTP works: give it the URL and the Authorization header.",
      "To test from a terminal, this calls check_safety directly. The answer should say unsafe and show the path to fish."],
    code: (u, k) => `curl -s ${u} \\\n  -H "Authorization: Bearer ${k}" \\\n  -H "Content-Type: application/json" \\\n  -H "Accept: application/json, text/event-stream" \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"check_safety","arguments":{"food":"Caesar salad, hold the anchovies","allergens":["fish"]}}}'` },
];

const EXPIRY: [number, string][] = [[30, "30 days"], [90, "90 days"], [365, "1 year"], [0, "Never"]];

function StepHead({ n, title, children }: { n: number; title: string; children?: React.ReactNode }) {
  return (
    <div className="flex gap-4">
      <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full border border-cream-100/20 bg-white text-[13px] font-medium tabular-nums text-cream-50">{n}</span>
      <div><h2 className="text-[19px] font-semibold tracking-tight text-cream-50">{title}</h2>{children && <div className="mt-1 max-w-2xl text-[14px] leading-relaxed text-cream-400">{children}</div>}</div>
    </div>
  );
}

export default function Connect() {
  const [info, setInfo] = useState<KeyInfo | null>(null);
  const [label, setLabel] = useState("My assistant");
  const [household, setHh] = useState(getHousehold());
  const [days, setDays] = useState(365);
  const [issued, setIssued] = useState<IssuedKey | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [test, setTest] = useState<"" | "ok" | string>("");
  const [client, setClient] = useState(CLIENTS[0].id);
  useEffect(() => { api.keyInfo().then(setInfo).catch(() => {}); }, []);

  const url = `${window.location.origin}/mcp/`;
  const key = issued?.key ?? PLACEHOLDER;
  const c = CLIENTS.find((x) => x.id === client)!;

  const generate = async () => {
    setBusy(true); setErr(""); setTest("");
    try { setIssued(await api.createKey({ label, household: household.trim() || undefined, days })); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  const verify = async () => {
    if (!issued) return;
    try { await api.verifyKey(issued.key); setTest("ok"); } catch (e: any) { setTest(e.message); }
  };

  return (
    <main className="mx-auto max-w-[1100px] px-5 pb-24 pt-10">
      <p className="eyebrow">Connect an agent</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Use FoodForge from your AI assistant</h1>
      <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-cream-400">
        FoodForge is an MCP server. Once your assistant is connected, it can run the same safety checks as this site before it suggests food, and quote the
        ingredient path behind each answer. Setup takes three steps.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-2 text-[13px]">
        <span className="text-cream-400">Server URL</span>
        <code className="rounded-md border hairline bg-white px-2 py-1 font-mono text-[12.5px] text-cream-50">{url}</code>
        <button type="button" onClick={() => navigator.clipboard?.writeText(url)} className="inline-flex items-center gap-1 text-[12.5px] text-accent-500 hover:underline"><Copy size={12} />Copy</button>
      </div>

      <ol className="mt-10 space-y-12">
        {/* 1. key */}
        <li>
          <StepHead n={1} title="Generate an API key">
            {info?.required ? "This server only accepts calls that carry a key." : "Keys are optional on this server, but they tie your assistant to a household, so you don't have to repeat your allergies."}
          </StepHead>
          <Card data-tour="key-form" className="ml-11 mt-5 p-5">
            {!issued ? <>
              <div className="grid gap-4 sm:grid-cols-3">
                <label className="block text-[13px]"><span className="text-cream-400">Name</span>
                  <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={60} placeholder="e.g. Claude Desktop"
                    className="mt-1 w-full rounded-md border hairline bg-white px-3 py-2 text-[14px] text-cream-100 outline-none" /></label>
                <label className="block text-[13px]"><span className="text-cream-400">Household (optional)</span>
                  <input value={household} onChange={(e) => setHh(e.target.value)} maxLength={64} placeholder="e.g. garcia-family"
                    className="mt-1 w-full rounded-md border hairline bg-white px-3 py-2 font-mono text-[13.5px] text-cream-100 outline-none" /></label>
                <label className="block text-[13px]"><span className="text-cream-400">Expires</span>
                  <select value={days} onChange={(e) => setDays(Number(e.target.value))}
                    className="mt-1 w-full rounded-md border hairline bg-white px-3 py-2 text-[14px] text-cream-100 outline-none">
                    {EXPIRY.map(([d, l]) => <option key={d} value={d}>{l}</option>)}
                  </select></label>
              </div>
              <p className="mt-3 text-[12.5px] text-cream-400">When your assistant doesn't name a household, it uses this one. Set up its allergies on the Households page.</p>
              <div className="mt-4 flex items-center gap-3">
                <Button onClick={generate} disabled={busy}>{busy ? <Spinner className="h-4 w-4" /> : <KeyRound size={16} />}Generate key</Button>
                {err && <span role="alert" className="text-[13px] text-ember-300">{err}</span>}
              </div>
            </> : <>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-[14px] font-medium text-cream-50">Your key for “{issued.label || "untitled"}”</span>
                <span className="text-[12.5px] text-cream-400">{issued.household ? <>household <span className="font-mono">{issued.household}</span> · </> : null}
                  {issued.expires_at ? `expires ${new Date(issued.expires_at * 1000).toLocaleDateString()}` : "never expires"}</span>
              </div>
              <div className="mt-3 flex items-center gap-2 rounded-lg bg-[#16161a] p-3">
                <code className="min-w-0 flex-1 break-all font-mono text-[12.5px] text-[#e4e4e7]">{issued.key}</code>
                <CopyButton text={issued.key} />
              </div>
              <p className="mt-3 text-[12.5px] leading-relaxed text-cream-400">Copy it now: this page is the only place it is shown. The server keeps no copy. It checks a key by its signature,
                so treat the key like a password.</p>
              {!info?.stable && <p className="mt-3 rounded-md border border-saffron-400/30 px-3 py-2 text-[12.5px] text-saffron-300">
                This deployment has no fixed signing secret, so keys stop working when the server restarts. The site owner can fix that by setting FOODFORGE_KEY_SECRET.</p>}
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <Button size="sm" variant="outline" onClick={verify}>Test this key</Button>
                {test === "ok" && <span className="flex items-center gap-1 text-[13px] text-forest-400"><Check size={14} />The server accepts this key.</span>}
                {test && test !== "ok" && <span role="alert" className="text-[13px] text-ember-300">{test}</span>}
                <button type="button" onClick={() => { setIssued(null); setTest(""); }} className="ml-auto text-[12.5px] text-cream-400 hover:text-cream-50">Generate another</button>
              </div>
            </>}
          </Card>
        </li>

        {/* 2. client */}
        <li>
          <StepHead n={2} title="Add FoodForge to your MCP client">
            Choose your client and copy the snippet. {issued ? "Your key is already filled in." : <>Generate a key first and it will be filled in here, or replace <code className="font-mono text-cream-300">{PLACEHOLDER}</code> yourself.</>}
          </StepHead>
          <div data-tour="client-setup" className="ml-11 mt-5">
            <div role="tablist" aria-label="MCP client" className="flex flex-wrap gap-1 border-b hairline">
              {CLIENTS.map((x) => (
                <button key={x.id} type="button" role="tab" aria-selected={x.id === client} onClick={() => setClient(x.id)}
                  className={clsx("relative -mb-px border-b-2 px-3 py-2 text-[13.5px] transition-colors",
                    x.id === client ? "border-cream-50 font-medium text-cream-50" : "border-transparent text-cream-400 hover:text-cream-50")}>{x.name}</button>
              ))}
            </div>
            <div role="tabpanel" className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
              <ol className="list-decimal space-y-2 pl-5 text-[14px] leading-relaxed text-cream-300 marker:text-cream-400">
                {c.steps.map((s) => <li key={s}>{s}</li>)}
              </ol>
              <Snippet title={c.file} code={c.code(url, key)} />
            </div>
          </div>
        </li>

        {/* 3. try */}
        <li>
          <StepHead n={3} title="Ask your assistant">
            Ask it something like this. It should call <code className="font-mono text-cream-300">check_safety</code>, answer that the salad is not safe, and show the path.
          </StepHead>
          <div className="ml-11 mt-5 max-w-2xl rounded-lg border hairline bg-white p-4 text-[14.5px] text-cream-50">
            “I'm allergic to fish. Is a Caesar salad without anchovies safe for me?”
          </div>
          <p className="ml-11 mt-3 max-w-2xl text-[13px] text-cream-400">Other good questions: “What's in ponzu?”, “Make a pesto pasta I can eat with a tree nut allergy”,
            “Remember that our household is coeliac.”</p>
        </li>
      </ol>

      <section className="mt-16 border-t hairline pt-8">
        <h2 className="text-[15px] font-semibold text-cream-50">Good to know</h2>
        <ul className="mt-3 max-w-3xl list-disc space-y-1.5 pl-5 text-[13.5px] leading-relaxed text-cream-400">
          <li>A wrong or expired key is refused with a clear error. It never falls back to calls without a key.</li>
          <li>The key is a signed token, so it works on a serverless host where nothing is stored between requests. The flip side: a single key can't be revoked. Keys expire,
            and the site owner can revoke every key at once by changing the signing secret.</li>
          <li>Running FoodForge on your own machine over stdio needs no key. See the README for that setup.</li>
          <li>FoodForge is not medical advice. Recipes and brands vary, so always read the label.</li>
        </ul>
      </section>
    </main>
  );
}
