import { AnimatePresence, motion } from 'framer-motion'
import { Trash2, X, GitBranch, Play } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, openReplay, useS } from '../store'
import { Btn, Chip, JsonCode, fmtMs, fmtNum, useFlight } from '../ui'

function Slot({ s }: { s: string }) {
  const parts = (s || '').split(/(\{\d+\})/)
  return <>{parts.map((p, i) => /^\{\d+\}$/.test(p) ? <span key={i} className="num rounded bg-amber-300/15 border border-amber-300/40 text-amber-200 px-1 text-[10.5px]">{p}</span> : <span key={i}>{p}</span>)}</>
}

const VERB: Record<string, string> = { fill: 'type', click: 'click', press: 'press', select: 'select', check: 'check', uncheck: 'uncheck' }

function PathSteps({ steps, from = 0 }: { steps: any[]; from?: number }) {
  return (
    <ol className="space-y-0.5">
      {steps.slice(from).map((s, i) => (
        <li key={i} className="flex gap-2 text-[11.5px]">
          <span className="num text-dim w-4 text-right">{from + i + 1}</span>
          <span><b>{VERB[s.op] || s.op}</b> <span className="text-dim">{s.role}</span> “<Slot s={s.name} />”{s.value && s.op !== 'click' ? <> ← “<Slot s={s.value} />”</> : null}{s.optional && <span className="text-dim"> (optional)</span>}</span>
        </li>
      ))}
    </ol>
  )
}

function Hangar() {
  const { skills, conn, missions, busy } = useS()
  const icon = (app: string) => missions?.apps.find((a: any) => app.includes(a.page.replace('.html', '')) || app.includes(a.id))?.icon || '🗂'
  return (
    <div className="space-y-3">
      <p className="text-[12.5px] text-dim leading-relaxed">Every chore JEV finishes and verifies becomes a <b className="text-amber-300">skill</b>: the route with the values turned into slots. A skill can hold several paths. When one breaks, the co-pilot finds another and it is saved as a <b className="text-amber-300">branch</b>.</p>
      {conn === 'live' && skills.length > 0 && (
        <Btn disabled={busy} onClick={() => { if (confirm('Forget every skill? The next flights will be learned again by the co-pilot.')) api('api/reset', { skills: true }) }}><Trash2 size={13} /> Clear hangar</Btn>
      )}
      {!skills.length && <div className="rounded-xl border border-dashed border-white/10 p-4 text-center text-dim text-[12.5px]">Empty. Fly any mission and it lands here.</div>}
      <AnimatePresence>
        {skills.map((s: any) => (
          <motion.div layout key={s.key} initial={{ opacity: 0, scale: .96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
            className="rounded-2xl border border-amber-300/25 bg-gradient-to-b from-amber-300/[0.07] to-transparent p-3">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-[16px]">{icon(s.app)}</span>
              <div className="text-[12.5px] font-semibold text-white flex-1 leading-snug"><Slot s={s.template} /></div>
              {conn === 'live' && <button title="forget this skill" disabled={busy} onClick={() => api('api/reset', { skills: true, key: s.key })} className="text-dim hover:text-rose-300"><Trash2 size={13} /></button>}
            </div>
            <div className="space-y-2">
              {s.paths.map((p: any, i: number) => (
                <div key={i} className={`relative rounded-xl bg-black/25 p-2 ${i > 0 ? 'ml-4 border-l-2 border-amber-300/50' : ''}`}>
                  <div className="flex items-center gap-2 mb-1 text-[11px]">
                    {i === 0 ? <Chip role="autopilot">path 1 · tried first</Chip> : <span className="flex items-center gap-1 text-amber-300 font-semibold"><GitBranch size={12} /> path {i + 1} · {p.branch_at != null ? `differs from path 1 at step ${p.branch_at + 1}` : 'branch'}</span>}
                    <span className="ml-auto num text-dim">✓{p.wins} ✕{p.fails}</span>
                  </div>
                  {i > 0 && p.branch_at > 0 && <div className="text-[11px] text-dim mb-0.5">steps 1–{p.branch_at} shared with path 1</div>}
                  <PathSteps steps={p.steps} from={i > 0 ? p.branch_at || 0 : 0} />
                </div>
              ))}
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

function Logbook() {
  const { flights, replay, view } = useS()
  const ROUTE: Record<string, string> = { autopilot: '⚡', copilot: '🧠', 'autopilot→copilot': '⚡→🧠', manual: '🧑‍✈️', none: '·' }
  return (
    <div className="space-y-2">
      <p className="text-[12.5px] text-dim leading-relaxed">Every flight is recorded: page video, MCP calls, prompts, steps. Replay any of them with a scrubber, exactly as it happened.</p>
      {!flights.length && <div className="rounded-xl border border-dashed border-white/10 p-4 text-center text-dim text-[12.5px]">No flights recorded yet.</div>}
      {flights.map(f => (
        <button key={(f.curated ? 'c' : 'l') + f.id} onClick={() => openReplay(f)}
          className={`w-full text-left rounded-xl border px-3 py-2 transition ${view === 'replay' && replay?.id === f.id ? 'border-amber-300/50 bg-amber-300/10' : 'border-white/5 bg-white/[0.02] hover:bg-white/[0.05]'}`}>
          <div className="flex items-center gap-2">
            <span className="text-[14px] w-6 text-center">{ROUTE[f.route] || '·'}</span>
            <div className="flex-1 min-w-0">
              <div className="text-[12.5px] font-medium truncate text-white">{f.task}</div>
              <div className="text-[10.5px] text-dim num">{f.curated ? '★ curated · ' : ''}{f.mode} · {fmtMs(f.ms)} · {f.local_calls ?? 0} model calls{f.frontier_tokens ? ` · ${fmtNum(f.frontier_tokens)} frontier tok` : ''}</div>
            </div>
            <span className={`text-[11px] ${f.status === 'done' ? 'text-emerald-300' : 'text-rose-300'}`}>{f.status === 'done' ? '✓' : '✕'}</span>
            <Play size={13} className="text-dim" />
          </div>
        </button>
      ))}
    </div>
  )
}

const ROUTE_ROWS: [string, string, string][] = [
  ['direct_copilot', '🧠 JEV · co-pilot learns it', 'var(--color-copilot)'],
  ['direct_autopilot→copilot', '⚡→🧠 JEV · path broke, co-pilot branched', 'var(--color-copilot)'],
  ['direct_autopilot', '⚡ JEV · autopilot replay', 'var(--color-auto)'],
  ['captain', '🧑‍✈️ Captain + JEV', 'var(--color-captain)'],
  ['baseline', '🧑‍✈️ Captain alone (no JEV)', '#94a3b8'],
]

function Measured() {
  const { ghosts, missions } = useS()
  const titles: Record<string, string> = {}
  missions?.apps.forEach((a: any) => a.missions.forEach((m: any) => { titles[m.id] = `${a.icon} ${m.title}` }))
  const ids = Object.keys(ghosts).filter(k => Object.keys(ghosts[k]).length > 1)
  if (!ids.length) return null
  return (
    <div className="rounded-xl border border-white/10 p-2.5 space-y-3">
      <div className="label">Measured in this cockpit · same mission, different routes</div>
      <div className="text-[10.5px] text-dim -mt-2">Times exclude waits imposed by free-tier API rate limits.</div>
      {ids.map(id => {
        const g = ghosts[id]
        const rows = ROUTE_ROWS.filter(([k]) => g[k])
        const net = (r: any) => Math.max(0, r.wall_ms - (r.api_wait_ms || 0))
        const maxT = Math.max(...rows.map(([k]) => net(g[k])))
        const maxF = Math.max(1, ...rows.map(([k]) => g[k].frontier_tokens || 0))
        return (
          <div key={id}>
            <div className="text-[12px] font-semibold text-white mb-1">{titles[id] || id}</div>
            <div className="space-y-1">
              {rows.map(([k, label, c]) => (
                <div key={k} className="grid grid-cols-[150px_1fr] gap-2 items-center text-[10.5px]">
                  <span className="text-dim truncate" title={label}>{label}</span>
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-1.5"><div className="h-1.5 rounded-full" style={{ width: `${Math.max(2, 100 * net(g[k]) / maxT)}%`, background: c }} /><span className="num text-white/80 whitespace-nowrap">{fmtMs(net(g[k]))} · {g[k].local_calls} local</span></div>
                    {g[k].frontier_tokens > 0 && <div className="flex items-center gap-1.5"><div className="h-1.5 rounded-full opacity-60" style={{ width: `${Math.max(2, 100 * g[k].frontier_tokens / maxF)}%`, background: c }} /><span className="num text-white/60 whitespace-nowrap">{fmtNum(g[k].frontier_tokens)} frontier tok</span></div>}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )
      })}
    </div>
  )
}

function Scorecard() {
  const [b, setB] = useState<any>(null)
  useEffect(() => { fetch('bench.json').then(r => r.json()).then(setB).catch(() => {}) }, [])
  const crit = [
    { k: 'Technical execution', c: '#60a5fa', pts: ['One MCP call per chore. JEV resolves, executes and verifies locally.', 'Grammar-constrained JSON: the 4B model can only name element ids that exist on the page.', 'A plan audit holds back the commit click until every value in the task has been entered.', 'A deterministic `expect` check: success is read from the page, not guessed by a model.'] },
    { k: 'Practical utility', c: '#34d399', pts: ['Real chores: messages, forms, admin tables, shopping, settings, multi-step wizards.', 'Repeat chores run on autopilot: 0 model calls, about 1 s.', 'Runs a 4B model on a 12 GB consumer GPU: private and $0 per call.', 'Works from any MCP agent (Claude, GPT, Gemini…) with 10 tools.'] },
    { k: 'Innovation', c: '#f472b6', pts: ['Three routes, cheapest first: semantic batch (no inference) → skill replay (no inference) → local model.', 'Skills are parameterised and screen-fingerprinted. A broken path hands its history to the model, and the fix is stored as a branch.', 'Stable element ids and per-document tokens: an id from an old page can never hit the new one.'] },
    { k: 'Human + AI trust', c: '#fb7185', pts: ['An irreversible-action guard: send, delete or pay waits for a human (jev_confirm).', 'Every flight leaves a receipt: the prompts, raw model output and every executed step.'] },
  ]
  return (
    <div className="space-y-3">
      <p className="text-[12.5px] text-dim leading-relaxed">How this project maps to the judging criteria. Every number below is generated from result files in the repo (<span className="num">RESULTS.md</span>, <span className="num">results/agent_compare</span>).</p>
      {b && (
        <div className="grid grid-cols-2 gap-2">
          {b.tiles.map((t: any) => (
            <div key={t.label} className="rounded-xl border border-white/10 bg-white/[0.03] p-2.5">
              <div className="num text-[20px] font-semibold" style={{ color: t.color }}>{t.value}</div>
              <div className="text-[11.5px] text-white/90 leading-snug">{t.label}</div>
              <div className="text-[10.5px] text-dim leading-snug mt-0.5">{t.sub}</div>
            </div>
          ))}
        </div>
      )}
      <Measured />
      {crit.map(c => (
        <div key={c.k} className="rounded-xl border p-2.5" style={{ borderColor: c.c + '55', background: c.c + '10' }}>
          <div className="text-[12.5px] font-bold mb-1" style={{ color: c.c }}>⚖ {c.k}</div>
          <ul className="space-y-1">{c.pts.map(p => <li key={p} className="text-[12px] text-white/85 leading-snug flex gap-1.5"><span style={{ color: c.c }}>›</span>{p}</li>)}</ul>
        </div>
      ))}
      {b?.table && (
        <div className="rounded-xl border border-white/10 overflow-hidden">
          <div className="label px-2.5 pt-2">Benchmark · {b.table.title}</div>
          <table className="w-full text-[11.5px] num mt-1">
            <thead className="text-dim"><tr>{b.table.cols.map((c: string) => <th key={c} className="text-left font-normal px-2.5 py-1">{c}</th>)}</tr></thead>
            <tbody>{b.table.rows.map((r: string[], i: number) => <tr key={i} className="border-t border-white/5">{r.map((c, j) => <td key={j} className={`px-2.5 py-1 ${j === 0 ? 'font-sans text-white/90' : ''}`}>{c}</td>)}</tr>)}</tbody>
          </table>
          <div className="text-[10.5px] text-dim px-2.5 py-1.5">{b.table.note}</div>
        </div>
      )}
    </div>
  )
}

function About() {
  return (
    <div className="space-y-3 text-[12.5px] leading-relaxed text-white/85">
      <p><b className="text-white">JEV</b> is an MCP server that lets a big model delegate browser chores. Instead of sending one tool call per click and reading the whole page back each time, the big model sends <b>one</b> call: <span className="num text-sky-300">jev_task("Send the message \"hi\" to \"Bob\"")</span>.</p>
      <p>Inside, JEV picks the cheapest route that works:</p>
      <ol className="space-y-1.5 pl-1">
        <li><Chip role="autopilot" /> a remembered skill, replayed with the new values. No inference.</li>
        <li><Chip role="copilot" /> a 4B model on a local GPU, planning batches of actions from a compact page snapshot, with grammar-constrained ids.</li>
        <li><Chip role="guard" /> irreversible clicks wait for a human.</li>
        <li><Chip role="ok" /> success is checked on the page.</li>
      </ol>
      <p>This cockpit only watches. It reads the real browser over CDP, the MCP traffic, and the local model's prompts through a pass-through proxy. Nothing is mocked: the recorded flights are the event streams of real runs.</p>
      <div className="rounded-xl border border-white/10 p-3 space-y-1.5">
        <div className="label">Things to try (5 minutes)</div>
        <ol className="list-decimal pl-4 space-y-1 text-[12px]">
          <li><b>▶ Guided flight</b>: five real runs with captions (learn → autopilot → repair → guard).</li>
          <li>Fly any preset, change a value, fly it again: the second run is the autopilot, with 0 model calls.</li>
          <li>Switch <b>Turbulence</b> on and fly a known chore: a cookie banner breaks the route and the co-pilot repairs it.</li>
          <li>Open a <b>realistic demo app</b> (Mailpost, Basketly, Huddle): each run is scored by the app's own saved state.</li>
          <li>Fly the same chore as <b>Captain + JEV</b> and <b>Captain, no JEV</b>: compare frontier tokens in the instruments.</li>
          <li>Press <b>👁</b> on any plan in the receipt to see exactly what the 4B model was asked and what it answered.</li>
        </ol>
        <button className="text-[11.5px] text-sky-300 hover:underline" onClick={() => { localStorage.removeItem('jev-intro'); location.reload() }}>Show the intro again</button>
      </div>
      <p className="text-dim">Keyboard: <span className="num">G</span> guided flight · <span className="num">H</span> hangar · <span className="num">L</span> logbook · <span className="num">J</span> judge's lens · <span className="num">Space</span> play or pause a replay.</p>
    </div>
  )
}

export function Drawer() {
  const { panel, set } = useS()
  const titles: Record<string, string> = { hangar: '⚡ Memory · chores JEV has learned', logbook: '📒 Past runs · every run is recorded', score: '⚖ For judges · how JEV meets each criterion', about: 'ℹ What am I looking at?' }
  return (
    <AnimatePresence>
      {panel && (
        <motion.aside key="drawer" initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }} transition={{ type: 'spring', stiffness: 340, damping: 32 }}
          className="glass absolute right-3 top-16 bottom-3 w-[430px] z-40 rounded-2xl flex flex-col shadow-2xl" style={{ background: 'rgba(10,14,28,.94)' }}>
          <header className="flex items-center justify-between px-4 py-3 border-b border-white/5">
            <div className="font-semibold text-[14px] text-white">{titles[panel]}</div>
            <button onClick={() => set({ panel: null })} className="text-dim hover:text-white"><X size={16} /></button>
          </header>
          <div className="flex-1 overflow-y-auto scroll-thin p-4">
            {panel === 'hangar' && <Hangar />}{panel === 'logbook' && <Logbook />}{panel === 'score' && <Scorecard />}{panel === 'about' && <About />}
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  )
}

export function Inspector() {
  const { inspect, set } = useS()
  const { v } = useFlight()
  if (!inspect) return null
  let title = '', body: React.ReactNode = null
  if (inspect.kind === 'plan') {
    const p = v.plans[inspect.index]
    if (!p) return null
    title = `🧠 Co-pilot call #${inspect.index + 1} · ${fmtMs(p.ms)} · ${p.promptTokens} prompt → ${p.outputTokens} output tokens`
    body = (
      <div className="grid grid-cols-2 gap-3 min-h-0 h-full">
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Input: what the 4B model saw</div>
          <div className="flex-1 overflow-y-auto scroll-thin space-y-2 pr-1">
            {(p.messages || []).map((m, i) => <div key={i} className="rounded-lg bg-black/30 border border-white/5 p-2"><div className="label mb-1" style={{ color: m.role === 'system' ? '#a5b4fc' : '#22d3ee' }}>{m.role}</div><pre className="code text-white/85">{m.content}</pre></div>)}
          </div></div>
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Output: grammar-constrained JSON</div>
          <div className="flex-1 overflow-y-auto scroll-thin rounded-lg bg-black/30 border border-cyan-300/20 p-2"><JsonCode text={p.raw || ''} /></div>
          <div className="text-[11px] text-dim mt-1.5">The JSON schema only allows element ids that exist on the current page, so the model cannot invent a target.</div></div>
      </div>
    )
  } else if (inspect.kind === 'captain') {
    const c = v.captain[inspect.index]
    if (!c) return null
    title = `🧑‍✈️ Captain turn ${inspect.index + 1} · ${fmtMs(c.ms)} · ${c.promptTokens} prompt → ${c.completionTokens} output tokens`
    body = (
      <div className="grid grid-cols-2 gap-3 h-full min-h-0">
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Latest input (tail)</div><div className="flex-1 overflow-y-auto scroll-thin rounded-lg bg-black/30 p-2"><JsonCode text={c.inputTail || ''} /></div></div>
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Output</div><div className="flex-1 overflow-y-auto scroll-thin rounded-lg bg-black/30 p-2 space-y-2">
          {c.content && <pre className="code text-white/90">{c.content}</pre>}
          {c.toolCalls.map((t, i) => <div key={i}><div className="num text-violet-300 text-[12px] mb-1">{t.name}</div><JsonCode text={t.args} /></div>)}
        </div></div>
      </div>
    )
  } else {
    const m = v.mcp[inspect.index]
    if (!m) return null
    title = `🔌 MCP ${m.tool} · ${fmtMs(m.ms)} · ${m.chars ?? 0} chars back to the caller`
    body = (
      <div className="grid grid-cols-2 gap-3 h-full min-h-0">
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Request</div><div className="rounded-lg bg-black/30 p-2"><JsonCode text={JSON.stringify({ tool: m.tool, arguments: m.args })} /></div></div>
        <div className="min-h-0 flex flex-col"><div className="label mb-1.5">Result: what the big model reads</div><div className="flex-1 overflow-y-auto scroll-thin rounded-lg bg-black/30 p-2"><pre className="code text-white/85">{m.result}</pre></div></div>
      </div>
    )
  }
  return (
    <AnimatePresence>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="absolute inset-0 z-50 bg-black/60 backdrop-blur-sm grid place-items-center p-8" onClick={() => set({ inspect: null })}>
        <motion.div initial={{ scale: .96, y: 10 }} animate={{ scale: 1, y: 0 }} onClick={e => e.stopPropagation()}
          className="glass rounded-2xl w-full max-w-[1100px] h-[78vh] flex flex-col" style={{ background: 'rgba(10,14,28,.97)' }}>
          <header className="flex items-center justify-between px-4 py-3 border-b border-white/5">
            <div className="font-semibold text-[13.5px] text-white">{title}</div>
            <button onClick={() => set({ inspect: null })} className="text-dim hover:text-white"><X size={16} /></button>
          </header>
          <div className="flex-1 min-h-0 p-4">{body}</div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  )
}
