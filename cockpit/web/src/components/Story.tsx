import { AnimatePresence, motion } from 'framer-motion'
import type { FlightView, Step } from '../derive'
import { downloadFlightJson, flightLink, useS } from '../store'
import { fmtMs, fmtNum } from '../ui'
import { plainGuard } from './Overlays'

// The receipt in plain words: one short line per thing that happened, newest at the bottom.
// Everything here is derived from the same events as the Technical view; nothing is invented.

type Beat = { key: string; icon: string; color: string; title: React.ReactNode; detail?: React.ReactNode; steps?: Step[]; live?: boolean; big?: boolean }

const q = (s?: string) => (s ? `“${s}”` : '')
export function sayStep(s: Step): string {
  const what = s.name ? q(s.name) : 'the page'
  switch (s.op) {
    case 'click': return `Clicked ${what}`
    case 'type': case 'fill': return `Typed ${q(s.value)} into ${what}`
    case 'select': return `Chose ${q(s.value)} in ${what}`
    case 'check': return `Ticked ${what}`
    case 'uncheck': return `Unticked ${what}`
    case 'press': return `Pressed ${s.value || 'a key'}`
    default: return `${s.op[0]?.toUpperCase()}${s.op.slice(1)} ${what}`
  }
}

function Steps({ steps, color }: { steps: Step[]; color: string }) {
  const shown = steps.slice(0, 7)
  return (
    <ul className="mt-1.5 space-y-0.5">
      {shown.map((s, i) => (
        <motion.li key={i} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }}
          className={`flex items-start gap-2 text-[12.5px] leading-snug ${s.state === 'pending' || s.state === 'notrun' ? 'opacity-40' : ''}`}>
          <span className="w-3.5 shrink-0 text-center">
            {s.state === 'ok' ? <span className="text-emerald-400">✓</span> : s.state === 'failed' ? <span className="text-rose-400">✕</span>
              : s.state === 'running' ? <span className="inline-block size-2.5 rounded-full border-2 animate-spin" style={{ borderColor: color, borderTopColor: 'transparent' }} />
                : <span className="text-dim">·</span>}
          </span>
          <span className={`${s.state === 'failed' ? 'text-rose-200' : 'text-white/85'} ${s.state === 'notrun' ? 'line-through' : ''}`}>{sayStep(s)}</span>
        </motion.li>
      ))}
      {steps.length > shown.length && <li className="text-[11.5px] text-dim pl-5">+ {steps.length - shown.length} more</li>}
    </ul>
  )
}

export function statusOf(v: FlightView): { text: string; cls: string } {
  if (v.phase === 'landed') {
    const st = v.metrics?.status
    if (st === 'done') return { text: 'Done ✓', cls: 'bg-emerald-400/15 text-emerald-200' }
    if (st === 'unverified') return { text: 'Ran, not confirmed', cls: 'bg-amber-400/15 text-amber-200' }
    if (st === 'denied') return { text: 'Stopped by you', cls: 'bg-rose-400/15 text-rose-200' }
    return { text: 'Not done', cls: 'bg-rose-400/15 text-rose-200' }
  }
  if (v.phase === 'guard') return { text: 'Waiting for you', cls: 'bg-rose-400/20 text-rose-100' }
  return { text: 'Working…', cls: 'bg-white/8 text-white/80' }
}

function beats(v: FlightView): Beat[] {
  const m = v.meta
  const out: Beat[] = []
  const expect = m.expect && Object.keys(m.expect).length ? m.expect : null
  out.push({
    key: 'ask', icon: '💬', color: '#c7d2fe', title: <span className="text-white">{m.task}</span>,
    detail: m.mission?.startsWith('demo:') ? 'Success is checked against the app’s own saved data afterwards.'
      : expect?.text ? <>Done when the page shows {q(expect.text)}.</> : expect?.url ? <>Done when the address contains {q(expect.url)}.</> : undefined,
  })
  if (v.setup) out.push({ key: 'setup', icon: '🧰', color: '#94a3b8', title: <span className="text-dim">The app was reset to a fresh state first (not counted).</span> })

  if (m.mode !== 'direct') {
    const tok = v.captain.reduce((a, c) => a + c.promptTokens + c.completionTokens, 0)
    const delegated = v.mcp.some(c => c.tool === 'jev_task' || c.tool === 'jev_act')
    out.push({
      key: 'captain', icon: '🧑‍✈️', color: 'var(--color-captain)', live: v.phase === 'flying' && !v.plans.some(p => p.pending) && !v.autopilot,
      title: m.mode === 'baseline'
        ? <>The big AI model ({m.captain}) worked the browser <b>itself</b>, one click per call</>
        : <>The big AI model ({m.captain}) {delegated ? <>handed the chore to <b>JEV</b></> : 'is reading the request'}</>,
      detail: <>{v.captain.length} call{v.captain.length === 1 ? '' : 's'} · {fmtNum(tok)} tokens{v.captainWait ? <span className="text-amber-300"> · ⏳ {v.captainWait}</span> : ''}</>,
      steps: m.mode === 'baseline' && v.freeSteps.length ? v.freeSteps : undefined,
    })
  }

  if (v.autopilot) {
    const broke = v.autopilot.failedAt != null
    out.push({
      key: 'auto', icon: '⚡', color: 'var(--color-auto)', big: !broke, live: v.phase === 'flying' && !v.plans.length,
      title: broke ? <><b className="text-amber-200">JEV tried the steps it remembered</b> for this kind of chore.</> : <><b className="text-amber-200">JEV remembered this chore.</b> It replayed the saved steps, no AI needed.</>,
      steps: v.autopilot.steps,
    })
    if (broke) out.push({
      key: 'broke', icon: '🔀', color: '#fdba74',
      title: <>The page had changed, so saved step {(v.autopilot.failedAt ?? 0) + 1} didn’t fit. JEV asked the small AI model to take over from there.</>,
    })
  }

  if (v.plans.length) {
    const pending = v.plans.some(p => p.pending)
    const steps = v.plans.flatMap(p => p.steps)
    const ms = v.plans.reduce((a, p) => a + (p.ms || 0), 0)
    out.push({
      key: 'copilot', icon: '🧠', color: 'var(--color-copilot)', live: pending,
      title: <><b className="text-cyan-200">A small AI model on this machine</b> {pending && !steps.length ? 'is working out the clicks…' : 'worked out the clicks'}</>,
      detail: <>{v.plans.length} round{v.plans.length === 1 ? '' : 's'} of thinking · {fmtMs(ms)} · free, runs locally</>,
      steps,
    })
  }

  if (v.guard) out.push({
    key: 'guard', icon: '🛡', color: 'var(--color-guard)', live: !v.guard.decided,
    title: v.guard.decided
      ? (v.guard.approved ? <>Paused before an irreversible click, and <b className="text-emerald-300">you approved it</b>.</> : <>Paused before an irreversible click, and <b className="text-rose-300">you said no</b>. Nothing was done.</>)
      : <><b className="text-rose-200">Paused for you.</b> This click can’t be undone, so JEV asks first.</>,
    detail: <>Held: {plainGuard(v.guard.text)}</>,
  })

  const refused = !!v.guard?.decided && !v.guard.approved
  if (v.verify && refused && !v.verify.ok) out.push({ key: 'verify', icon: '🙅', color: '#94a3b8', title: <>Checked on the page: <b className="text-white">nothing changed</b>, as you asked.</> })
  else if (v.verify) out.push({
    key: 'verify', icon: v.verify.ok ? '✅' : '❌', color: v.verify.ok ? 'var(--color-ok)' : '#fb7185',
    title: v.verify.ok ? <><b className="text-emerald-200">Checked on the page:</b> it worked.</> : <><b className="text-rose-200">Checked on the page:</b> not done.</>,
    detail: <>{v.verify.expect?.text ? <>The page shows “{v.verify.expect.text}”.</> : v.verify.expect?.url ? <>The address contains “{v.verify.expect.url}”.</> : /cached skill|replayed/i.test(v.verify.why) ? 'Every saved step ran and found its button.' : <>{v.verify.why[0]?.toUpperCase()}{v.verify.why.slice(1)}.</>} A plain check, not an AI’s opinion.</>,
  })

  for (const [i, c] of v.skillChanges.entries()) {
    if (c.kind === 'learned') out.push({ key: 'sk' + i, icon: '💾', color: 'var(--color-auto)', big: true, title: <><b className="text-amber-200">Saved as a skill.</b> Next time, even with different values, it replays in about a second.</> })
    if (c.kind === 'branched') out.push({ key: 'sk' + i, icon: '🌿', color: 'var(--color-auto)', big: true, title: <><b className="text-amber-200">Learned a second way</b> to do this chore. Both routes are kept, so either situation is now instant.</> })
  }
  if (v.error) out.push({ key: 'err', icon: '⚠️', color: '#fb7185', title: <span className="text-rose-200">{v.error}</span> })
  return out
}

export default function Story({ v }: { v: FlightView }) {
  const bs = beats(v)
  const m = v.metrics
  return (
    <div className="pt-1">
      <ol className="relative">
        <span className="absolute left-[15px] top-3 bottom-3 w-px bg-white/10" />
        <AnimatePresence initial={false}>
          {bs.map(b => (
            <motion.li key={b.key} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .25 }}
              className="relative flex gap-3 pb-3.5">
              <span className={`relative z-10 size-8 shrink-0 grid place-items-center rounded-full text-[15px] ${b.live ? 'pulse-dot' : ''}`}
                style={{ background: `color-mix(in oklab, ${b.color} 20%, #0e1325)`, border: `1px solid color-mix(in oklab, ${b.color} 55%, transparent)`, boxShadow: b.big ? `0 0 18px color-mix(in oklab, ${b.color} 40%, transparent)` : undefined }}>{b.icon}</span>
              <div className="min-w-0 flex-1 pt-1">
                <div className="text-[13.5px] leading-snug text-white/90">{b.title}</div>
                {b.detail && <div className="text-[12px] text-dim leading-snug mt-0.5">{b.detail}</div>}
                {b.steps && b.steps.length > 0 && <Steps steps={b.steps} color={b.color} />}
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ol>
      {m && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="soft-card px-3 py-2.5 mt-1">
          <div className="flex items-center gap-2">
            <span className={`text-[12px] font-bold rounded-full px-2.5 py-0.5 ${statusOf(v).cls}`}>{statusOf(v).text}</span>
            <span className="text-[12.5px] text-white/80">in <b className="text-white">{fmtMs(m.wall_ms)}</b> · {m.local_calls ? `${m.local_calls} small-model call${m.local_calls === 1 ? '' : 's'}` : 'no AI calls'}{m.frontier_tokens ? ` · ${fmtNum(m.frontier_tokens)} big-model tokens` : ''}</span>
          </div>
          <ShareRow />
        </motion.div>
      )}
    </div>
  )
}

function ShareRow() {
  const id = useS(s => s.view === 'replay' ? s.replay?.id : (s.live.find((e: any) => e.flight) as any)?.flight)
  const toast = useS(s => s.toast)
  if (!id) return null
  const btn = 'rounded-md px-2 py-0.5 text-[11.5px] text-dim hover:text-white hover:bg-white/10 border border-white/8'
  return (
    <div className="flex gap-1.5 mt-2">
      <button className={btn} onClick={async () => { try { await navigator.clipboard.writeText(flightLink(id)); toast('Link to this run copied', 'idle') } catch { prompt('Link to this run', flightLink(id)) } }}>🔗 Copy link to this run</button>
      <button className={btn} onClick={downloadFlightJson}>⤓ Raw data</button>
    </div>
  )
}
