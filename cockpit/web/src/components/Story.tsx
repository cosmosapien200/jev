import { AnimatePresence, motion } from 'framer-motion'
import type { FlightView, Step } from '../derive'
import { downloadFlightJson, flightLink, useS } from '../store'
import { fmtMs, fmtNum } from '../ui'
import { plainGuard } from './Overlays'
import { IDEA, IdeaDot, type Idea } from '../icons'

// The receipt in plain words: one short line per thing that happened, newest at the bottom.
// Everything here is derived from the same events as the Technical view; nothing is invented.

type Beat = { key: string; idea: Idea; title: React.ReactNode; detail?: React.ReactNode; steps?: Step[]; live?: boolean; strong?: boolean }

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
            {s.state === 'ok' ? <span className="text-emerald-600">✓</span> : s.state === 'failed' ? <span className="text-rose-600">✕</span>
              : s.state === 'running' ? <span className="inline-block size-2.5 rounded-full border-2 animate-spin" style={{ borderColor: color, borderTopColor: 'transparent' }} />
                : <span className="text-dim">·</span>}
          </span>
          <span className={`${s.state === 'failed' ? 'text-rose-700' : 'text-slate-900'} ${s.state === 'notrun' ? 'line-through' : ''}`}>{sayStep(s)}</span>
        </motion.li>
      ))}
      {steps.length > shown.length && <li className="text-[11.5px] text-dim pl-5">+ {steps.length - shown.length} more</li>}
    </ul>
  )
}

export function statusOf(v: FlightView): { text: string; cls: string } {
  if (v.phase === 'landed') {
    const st = v.metrics?.status
    if (st === 'done') return { text: 'Done ✓', cls: 'bg-emerald-50 text-emerald-700' }
    if (st === 'unverified') return { text: 'Ran, not confirmed', cls: 'bg-amber-50 text-amber-700' }
    if (st === 'denied') return { text: 'Stopped by you', cls: 'bg-rose-50 text-rose-700' }
    return { text: 'Not done', cls: 'bg-rose-50 text-rose-700' }
  }
  if (v.phase === 'guard') return { text: 'Waiting for you', cls: 'bg-rose-100 text-rose-700' }
  return { text: 'Working…', cls: 'bg-slate-100 text-slate-700' }
}

function beats(v: FlightView): Beat[] {
  const m = v.meta
  const out: Beat[] = []
  out.push({ key: 'ask', idea: 'ask', title: <span className="text-slate-900 font-medium">{m.task}</span> })
  if (v.setup) out.push({ key: 'setup', idea: 'reset', title: <span className="text-dim">App reset first</span> })

  if (m.mode !== 'direct') {
    const tok = v.captain.reduce((a, c) => a + c.promptTokens + c.completionTokens, 0)
    const delegated = v.mcp.some(c => c.tool === 'jev_task' || c.tool === 'jev_act')
    out.push({
      key: 'captain', idea: 'bigai', live: v.phase === 'flying' && !v.plans.some(p => p.pending) && !v.autopilot,
      title: m.mode === 'baseline' ? <><b>Cloud AI</b> clicked through it alone</> : delegated ? <><b>Cloud AI</b> handed it to JEV</> : <><b>Cloud AI</b> is reading…</>,
      detail: <>{m.captain} · {fmtNum(tok)} tokens{v.captainWait ? <span className="text-amber-700"> · waiting on API</span> : ''}</>,
      steps: m.mode === 'baseline' && v.freeSteps.length ? v.freeSteps : undefined,
    })
  }

  if (v.autopilot) {
    const broke = v.autopilot.failedAt != null
    out.push({
      key: 'auto', idea: 'memory', strong: !broke, live: v.phase === 'flying' && !v.plans.length,
      title: broke ? <>Tried <b>from memory</b></> : <><b>From memory</b> · no AI needed</>,
      steps: v.autopilot.steps,
    })
    if (broke) out.push({ key: 'broke', idea: 'changed', title: <>Page was different · <b>Local AI</b> took over</> })
  }

  if (v.plans.length) {
    const pending = v.plans.some(p => p.pending)
    const steps = v.plans.flatMap(p => p.steps)
    const ms = v.plans.reduce((a, p) => a + (p.ms || 0), 0)
    out.push({
      key: 'copilot', idea: 'smallai', live: pending,
      title: <><b>Local AI</b> {pending && !steps.length ? 'is figuring it out…' : 'figured out the clicks'}</>,
      detail: <>{v.plans.length} step{v.plans.length === 1 ? '' : 's'} of thinking · {fmtMs(ms)} · free</>,
      steps,
    })
  }

  if (v.guard) out.push({
    key: 'guard', idea: v.guard.decided && !v.guard.approved ? 'refused' : 'guard', live: !v.guard.decided,
    title: !v.guard.decided ? <><b>Asked you first</b> · can’t be undone</> : v.guard.approved ? <><b>You approved</b> it</> : <><b>You said no</b> · nothing done</>,
    detail: <>{plainGuard(v.guard.text)}</>,
  })

  const refused = !!v.guard?.decided && !v.guard.approved
  if (v.verify && !(refused && !v.verify.ok)) out.push({
    key: 'verify', idea: v.verify.ok ? 'check' : 'fail', strong: v.verify.ok,
    title: v.verify.ok ? <><b>It worked</b> · checked on the page</> : <><b>Not done</b> · checked on the page</>,
    detail: v.verify.expect?.text ? <>Page shows “{v.verify.expect.text}”</> : v.verify.expect?.url ? <>Address contains “{v.verify.expect.url}”</> : m.mission?.startsWith('demo:') ? 'Checked against the app’s own data' : undefined,
  })

  for (const [i, c] of v.skillChanges.entries()) {
    if (c.kind === 'learned') out.push({ key: 'sk' + i, idea: 'saved', title: <><b>Saved for next time</b> · will be instant</> })
    if (c.kind === 'branched') out.push({ key: 'sk' + i, idea: 'branch', title: <><b>Learned a second way</b> · both kept</> })
  }
  if (v.error) out.push({ key: 'err', idea: 'error', title: <span className="text-rose-700">{v.error}</span> })
  return out
}

export default function Story({ v }: { v: FlightView }) {
  const bs = beats(v)
  const m = v.metrics
  return (
    <div className="pt-1">
      <ol className="relative">
        <span className="absolute left-[15px] top-4 bottom-4 w-px bg-slate-200" />
        <AnimatePresence initial={false}>
          {bs.map(b => (
            <motion.li key={b.key} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .25 }}
              className="relative flex gap-3 pb-4">
              <IdeaDot idea={b.idea} live={b.live} strong={b.strong} />
              <div className="min-w-0 flex-1 pt-1.5">
                <div className="text-[14px] leading-snug text-slate-800">{b.title}</div>
                {b.detail && <div className="text-[12.5px] text-dim leading-snug mt-0.5">{b.detail}</div>}
                {b.steps && b.steps.length > 0 && <Steps steps={b.steps} color={IDEA[b.idea].c} />}
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ol>
      {m && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-2 pt-1">
          <span className={`text-[12.5px] font-semibold rounded-full px-3 py-1 ${statusOf(v).cls}`}>{statusOf(v).text}</span>
          <span className="text-[13px] text-slate-600"><b className="text-slate-900">{fmtMs(m.wall_ms)}</b></span>
          <span className="flex-1" />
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
  const btn = 'rounded-md px-2 py-0.5 text-[11.5px] text-dim hover:text-slate-900 hover:bg-slate-100 border border-slate-200'
  return (
    <div className="flex gap-1">
      <button className={btn} onClick={async () => { try { await navigator.clipboard.writeText(flightLink(id)); toast('Link to this run copied', 'idle') } catch { prompt('Link to this run', flightLink(id)) } }} title="Copy a link to this run">🔗 Link</button>
      <button className={btn} onClick={downloadFlightJson} title="Download the raw data of this run">⤓ Data</button>
    </div>
  )
}
