import { AnimatePresence, motion } from 'framer-motion'
import { Eye, GitBranch, Save, ShieldAlert, CheckCircle2, XCircle } from 'lucide-react'
import type { Step, FlightView } from '../derive'
import { downloadFlightJson, flightLink, useS } from '../store'
import { Panel, ROLE, fmtMs, fmtNum, useFlight } from '../ui'
import Story from './Story'

function StateIcon({ s, color }: { s: Step['state']; color: string }) {
  if (s === 'ok') return <span className="text-emerald-400">✓</span>
  if (s === 'failed') return <span className="text-rose-400">✕</span>
  if (s === 'running') return <span className="inline-block size-3 rounded-full border-2 border-t-transparent animate-spin" style={{ borderColor: color, borderTopColor: 'transparent' }} />
  if (s === 'skipped') return <span className="text-dim">↷</span>
  if (s === 'notrun') return <span className="text-dim">–</span>
  return <span className="inline-block size-2 rounded-full border border-white/25" />
}

function StepRow({ s, i, color }: { s: Step; i: number; color: string }) {
  const dim = s.state === 'pending' || s.state === 'notrun'
  return (
    <motion.li layout initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: .2 }}
      className={`flex items-start gap-2.5 py-1 text-[12.5px] ${dim ? 'opacity-45' : ''} ${s.state === 'notrun' ? 'line-through' : ''}`}>
      <span className="num text-[10.5px] text-dim w-4 text-right pt-0.5">{i + 1}</span>
      <span className="w-4 grid place-items-center pt-0.5"><StateIcon s={s.state} color={color} /></span>
      <span className="min-w-0 flex-1">
        <b className="font-semibold" style={{ color: s.state === 'failed' ? '#fb7185' : undefined }}>{s.op}</b>{' '}
        {s.role && <span className="text-dim">{s.role} </span>}
        <span className="text-white">“{s.name}”</span>
        {s.value && s.op !== 'click' && <span className="text-amber-200/90"> ← “{s.value}”</span>}
        {s.error && <div className="text-[11px] text-rose-300/90 mt-0.5 no-underline">{s.error}</div>}
      </span>
    </motion.li>
  )
}

function Section({ role, title, right, children, glow }: { role: keyof typeof ROLE; title: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; glow?: boolean }) {
  const c = ROLE[role].color
  return (
    <motion.div layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      className={`rounded-xl border bg-black/20 px-3 py-2 ${glow ? (role === 'autopilot' ? 'glow-auto' : role === 'copilot' ? 'glow-copilot' : role === 'captain' ? 'glow-captain' : role === 'guard' ? 'glow-guard' : '') : ''}`}
      style={{ borderColor: `color-mix(in oklab, ${c} 28%, transparent)` }}>
      <div className="flex items-center justify-between gap-2 mb-1">
        <div className="flex items-center gap-2 text-[12px] font-semibold" style={{ color: c }}>{title}</div>
        <div className="flex items-center gap-1.5">{right}</div>
      </div>
      {children}
    </motion.div>
  )
}

function EyeBtn({ onClick, label = 'prompt & output' }: { onClick: () => void; label?: string }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 text-[10.5px] text-dim hover:text-white hover:bg-white/10 transition">
      <Eye size={11} /> {label}
    </button>
  )
}

function RouteBanner({ v }: { v: FlightView }) {
  const r = v.route || v.predicted
  if (!r) return null
  const failed = !!v.autopilot && v.autopilot.failedAt != null
  const role = r.startsWith('autopilot') && !failed ? 'autopilot' : r === 'manual' ? 'captain' : 'copilot'
  const text = role === 'autopilot' ? 'AUTOPILOT · skill replay · 0 inference'
    : failed ? 'AUTOPILOT → CO-PILOT · recovered and branched'
      : r === 'manual' ? 'NO JEV · captain clicks by itself' : 'CO-PILOT · 4B local model plans'
  const c = ROLE[role].color
  return (
    <motion.div layout initial={{ scale: .96, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
      className="rounded-xl px-3 py-2 flex items-center gap-2.5 text-[12px] font-bold tracking-wide"
      style={{ background: `linear-gradient(90deg, color-mix(in oklab, ${c} 22%, transparent), transparent)`, border: `1px solid color-mix(in oklab, ${c} 40%, transparent)`, color: c }}>
      <span className="text-[16px]">{ROLE[role].icon}</span>{text}
      {failed && <span className="ml-auto">{ROLE.copilot.icon}</span>}
    </motion.div>
  )
}

function ReceiptTools() {
  const id = useS(s => s.view === 'replay' ? s.replay?.id : (s.live.find((e: any) => e.flight) as any)?.flight)
  const landed = useS(s => s.view === 'replay' || !s.busy)
  const toast = useS(s => s.toast)
  if (!id || !landed) return null
  const btn = 'rounded-md px-1.5 py-0.5 text-[10.5px] text-dim hover:text-white hover:bg-white/10 border border-white/5'
  return (
    <>
      <button className={btn} title="Copy a link that opens this exact flight as a replay"
        onClick={async () => { try { await navigator.clipboard.writeText(flightLink(id)); toast('Link to this flight copied', 'idle') } catch { prompt('Link to this flight', flightLink(id)) } }}>🔗 link</button>
      <button className={btn} title="Download every event of this flight (MCP calls, prompts, steps, checks) as JSON lines" onClick={downloadFlightJson}>⤓ json</button>
    </>
  )
}

export default function Receipt() {
  const { v } = useFlight()
  const set = useS(s => s.set)
  const meta = v.meta
  const task = v.mcp.find(m => m.tool === 'jev_task')
  const lastCaptain = v.captain.length - 1
  const tech = useS(s => s.tech)

  return (
    <Panel step={3} title="What happened" accent="#6ee7b7"
      sub={tech ? 'Every tool call, model prompt and step, as evidence.' : 'In plain words. Switch to Technical for the raw evidence.'}
      lens="Technical execution: every MCP call, model prompt and executed step is shown as evidence"
      right={<div className="flex rounded-lg bg-black/30 p-0.5 text-[11.5px] font-semibold">
        {([false, true] as const).map(t => <button key={String(t)} onClick={() => { localStorage.setItem('jev-tech', t ? '1' : '0'); set({ tech: t }) }}
          className={`px-2 py-0.5 rounded-md transition ${tech === t ? 'bg-white/12 text-white' : 'text-dim hover:text-white'}`}>{t ? 'Technical' : 'Story'}</button>)}
      </div>}
      bodyClass="overflow-y-auto scroll-thin px-3 pb-3">
      {!meta ? <Legend /> : !tech ? <Story v={v} /> : (
        <div className="space-y-2.5">
          <div className="flex justify-end gap-1.5 -mt-1"><ReceiptTools /></div>
          {/* the request */}
          <div className="rounded-xl bg-white/[0.03] border border-white/5 px-3 py-2">
            <div className="label mb-1">{meta.mode === 'direct' ? 'Chore sent to JEV' : 'Task given to the captain'}</div>
            <div className="text-[13px] text-white leading-snug">{meta.task}</div>
            {meta.expect && Object.keys(meta.expect).length > 0 && <div className="text-[11px] text-dim mt-1">success check: <span className="num text-emerald-300/90">{JSON.stringify(meta.expect)}</span></div>}
            {meta.mission?.startsWith('demo:') && <div className="text-[11px] text-dim mt-1">success check: <span className="text-emerald-300/90">the app's own saved state (ground truth, after the flight)</span></div>}
            {v.setup && <div className="text-[11px] text-dim mt-1">🧰 app reset{v.setup.steps ? ` + ${v.setup.steps} set-up step${v.setup.steps > 1 ? 's' : ''}` : ''} before the flight (not counted)</div>}
          </div>

          {/* captain turns */}
          {meta.mode !== 'direct' && (
            <Section role="captain" title={<>🧑‍✈️ Captain · {meta.captain}</>} glow={v.phase === 'flying' && !v.plans.some(p => p.pending)}
              right={<span className="num text-[10.5px] text-dim">{v.captain.length} call{v.captain.length === 1 ? '' : 's'} · {fmtNum(v.captain.reduce((a, c) => a + c.promptTokens + c.completionTokens, 0))} tok</span>}>
              <ul className="space-y-1">
                {v.captain.map((c, i) => (
                  <li key={i} className={`flex items-center gap-2 text-[12px] ${i === lastCaptain ? '' : 'opacity-75'}`}>
                    <span className="num text-[10.5px] text-dim w-4 text-right">{i + 1}</span>
                    <span className="flex-1 min-w-0 truncate">{c.toolCalls.length ? c.toolCalls.map(t => <span key={t.name} className="num text-[11.5px]"><b className="text-violet-300">{t.name}</b>({shortArgs(t.args)})</span>) : <span className="text-white">{c.content.slice(0, 90)}</span>}</span>
                    <EyeBtn label="" onClick={() => set({ inspect: { kind: 'captain', index: i } })} />
                  </li>
                ))}
                {v.captainWait && <li className="text-[11.5px] text-amber-300">⏳ {v.captainWait}</li>}
              </ul>
              {v.freeSteps.length > 0 && meta.mode === 'baseline' && (
                <ul className="mt-1.5 border-t border-white/5 pt-1.5">{v.freeSteps.map((s, i) => <StepRow key={i} s={s} i={i} color={ROLE.captain.color} />)}</ul>
              )}
            </Section>
          )}

          {/* MCP request */}
          {task && (
            <Section role="tool" title={<>🔌 MCP tool call <span className="text-dim font-normal">by {task.by}</span></>}
              right={<><span className="num text-[10.5px] text-dim">{fmtMs(task.ms)}</span><EyeBtn label="result" onClick={() => set({ inspect: { kind: 'mcp', index: v.mcp.indexOf(task) } })} /></>}>
              <div className="num text-[11.5px] leading-relaxed"><span className="text-sky-300">jev_task</span>(<span className="text-amber-200">goal</span>=<span className="text-white">“{task.args?.goal}”</span>{task.args?.expect && <>, <span className="text-amber-200">expect</span>=<span className="text-emerald-300">{JSON.stringify(task.args.expect)}</span></>})</div>
            </Section>
          )}

          <RouteBanner v={v} />

          {/* autopilot */}
          {v.autopilot && (
            <Section role="autopilot" glow={v.phase === 'flying' && !v.plans.length}
              title={<>⚡ Autopilot · remembered path {v.autopilot.path}</>}
              right={<span className="text-[10.5px] text-dim">{v.autopilot.steps.length} steps known up front</span>}>
              <ul>{v.autopilot.steps.map((s, i) => <StepRow key={i} s={s} i={i} color={ROLE.autopilot.color} />)}</ul>
              {v.autopilot.failedAt != null && (
                <div className="mt-1 text-[11.5px] text-amber-200/90 border-t border-white/5 pt-1.5">↳ Path broke. JEV hands the history to the co-pilot, who continues from here.</div>
              )}
            </Section>
          )}

          {/* co-pilot plans */}
          {v.plans.length > 0 && (
            <Section role="copilot" glow={v.plans.some(p => p.pending)}
              title={<>🧠 Co-pilot · Qwen3.5-4B</>}
              right={<span className="num text-[10.5px] text-dim">{v.plans.length} call{v.plans.length === 1 ? '' : 's'} · {fmtNum(v.plans.reduce((a, p) => a + (p.promptTokens || 0) + (p.outputTokens || 0), 0))} tok</span>}>
              <div className="space-y-1.5">
                {v.plans.map((p, pi) => (
                  <div key={pi} className="rounded-lg bg-black/20 px-2 py-1.5">
                    <div className="flex items-center gap-2 text-[11.5px]">
                      <span className="font-semibold text-cyan-300">Plan #{pi + 1}</span>
                      {p.pending ? <span className="text-dim flex-1"><span className="inline-block w-20 h-2 rounded shimmer bg-cyan-400/10 align-middle" /> thinking…</span>
                        : <span className="text-dim num flex-1">{fmtMs(p.ms)} · {p.promptTokens}→{p.outputTokens} tok · {p.actions.length} action{p.actions.length === 1 ? '' : 's'}{p.status === 'done' ? ' · says done' : ''}</span>}
                      {!p.pending && <EyeBtn onClick={() => set({ inspect: { kind: 'plan', index: pi } })} />}
                    </div>
                    {p.steps.length > 0 && <ul className="mt-0.5">{p.steps.map((s, i) => <StepRow key={i} s={s} i={i} color={ROLE.copilot.color} />)}</ul>}
                  </div>
                ))}
              </div>
            </Section>
          )}

          {/* guard */}
          {v.guard && (
            <Section role="guard" glow={!v.guard.decided} title={<><ShieldAlert size={13} /> Guard held an irreversible click</>}>
              <div className="text-[12px] text-rose-100/90">{v.guard.text}</div>
              {v.guard.decided && <div className={`mt-1 text-[12px] font-semibold ${v.guard.approved ? 'text-emerald-300' : 'text-rose-300'}`}>{v.guard.approved ? '✓ Approved by the human' : '✕ Denied by the human'}</div>}
            </Section>
          )}

          {/* verify + learning */}
          <AnimatePresence>
            {v.verify && (
              <motion.div layout initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
                className={`rounded-xl px-3 py-2 flex items-center gap-2 text-[12.5px] ${v.verify.ok ? 'bg-emerald-400/10 border border-emerald-400/30 text-emerald-200' : 'bg-rose-400/10 border border-rose-400/30 text-rose-200'}`}>
                {v.verify.ok ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
                <span><b>{v.verify.ok ? 'Verified' : 'Not verified'}</b> on the page{v.verify.expect?.text ? <>: “{v.verify.expect.text}”</> : ''} <span className="text-dim">· deterministic check, no model</span></span>
              </motion.div>
            )}
            {v.skillChanges.filter(c => c.kind === 'learned' || c.kind === 'branched').map((c, i) => (
              <motion.div key={'sc' + i} layout initial={{ opacity: 0, scale: .9, rotate: -2 }} animate={{ opacity: 1, scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 300, damping: 18 }}
                className="rounded-xl px-3 py-2 flex items-center gap-2 text-[12.5px] bg-amber-300/10 border border-amber-300/40 text-amber-100 glow-auto">
                {c.kind === 'learned' ? <Save size={15} /> : <GitBranch size={15} />}
                <span>{c.kind === 'learned' ? <><b>Skill learned</b> · “{c.template}” · {c.steps} steps</> : <><b>Branch saved</b> · splits from the old path at step {(c.branch_at ?? 0) + 1} · {c.steps} steps</>}
                  <div className="text-[11px] text-amber-100/70">Next time: replayed by the autopilot, zero inference.</div></span>
              </motion.div>
            ))}
          </AnimatePresence>

          {v.metrics && <Totals v={v} />}
          {v.error && <div className="text-[12px] text-rose-300">⚠ {v.error}</div>}
        </div>
      )}
    </Panel>
  )
}

function Totals({ v }: { v: FlightView }) {
  const m = v.metrics
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="rounded-xl border border-dashed border-white/10 px-3 py-2 grid grid-cols-4 gap-2 text-center">
      {[['time', fmtMs(m.wall_ms)], ['co-pilot calls', m.local_calls], ['MCP calls', m.mcp_calls], ['frontier tok', m.frontier_tokens ? fmtNum(m.frontier_tokens) : '0']].map(([k, val]) => (
        <div key={k as string}><div className="num text-[15px] text-white">{val}</div><div className="text-[10px] text-dim">{k}</div></div>
      ))}
    </motion.div>
  )
}

function shortArgs(a: string) {
  try {
    const j = JSON.parse(a || '{}')
    return Object.entries(j).map(([k, v]) => `${k}=${typeof v === 'string' ? `"${(v as string).slice(0, 40)}${(v as string).length > 40 ? '…' : ''}"` : JSON.stringify(v).slice(0, 30)}`).join(', ')
  } catch { return a.slice(0, 60) }
}

function Legend() {
  const rows: [string, string, string, string][] = [
    ['🧑‍✈️', 'var(--color-captain)', 'A big AI model', 'understands you, then hands the whole chore to JEV in one go.'],
    ['🧠', 'var(--color-copilot)', 'A small AI model', 'on this machine works out the clicks the first time. Free.'],
    ['⚡', 'var(--color-auto)', 'Memory', 'replays a chore JEV has done before, with new values, no AI at all.'],
    ['🛡', 'var(--color-guard)', 'Safety', 'send, delete and pay wait for a human to approve.'],
    ['✅', 'var(--color-ok)', 'Proof', 'the result is checked on the page, not guessed.'],
  ]
  return (
    <div className="space-y-4 pt-1">
      <div className="soft-card px-3.5 py-3 text-[13.5px] text-white/85 leading-relaxed">Nothing has run yet. Run a chore and this panel tells you, step by step, <b className="text-white">who did what</b> and <b className="text-white">how we know it worked</b>.</div>
      <div className="space-y-2.5">
        {rows.map(([i, c, t, d]) => (
          <div key={t} className="flex items-start gap-3">
            <span className="size-8 shrink-0 grid place-items-center rounded-full text-[15px]" style={{ background: `color-mix(in oklab, ${c} 18%, #0e1325)`, border: `1px solid color-mix(in oklab, ${c} 50%, transparent)` }}>{i}</span>
            <span className="text-[13px] leading-snug pt-1"><b style={{ color: c }}>{t}</b> <span className="text-white/70">{d}</span></span>
          </div>
        ))}
      </div>
    </div>
  )
}
