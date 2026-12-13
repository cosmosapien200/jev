import { motion } from 'framer-motion'
import { useS } from '../store'
import { fmtMs, fmtNum, useFlight, LensTag } from '../ui'

function Gauge({ label, value, sub, color = '#111827', big }: { label: string; value: React.ReactNode; sub?: React.ReactNode; color?: string; big?: boolean }) {
  return (
    <div className="px-5 py-3 min-w-[120px]">
      <div className="label truncate">{label}</div>
      <motion.div key={String(value)} initial={{ opacity: .3, y: 4 }} animate={{ opacity: 1, y: 0 }} className={`font-display ${big ? 'text-[28px]' : 'text-[23px]'} leading-tight font-semibold tabular-nums`} style={{ color }}>{value}</motion.div>
      {sub && <div className="text-[11.5px] text-dim truncate">{sub}</div>}
    </div>
  )
}

export default function Instruments() {
  const { v } = useFlight()
  const { ghosts, skills } = useS()
  const m = v.metrics
  const meta = v.meta
  const g = meta?.mission ? ghosts[meta.mission] || {} : {}
  const learned = g['direct_copilot'] || g['direct_autopilot→copilot']

  // headline comparison for this flight
  let headline: React.ReactNode = <span className="text-slate-600">Run a chore <b className="text-slate-900">twice</b>: the second time is instant.</span>
  let bars: [string, number, string, string][] | null = null  // label, value, shown text, colour
  let headColor = '#4f46e5'
  if (m && m.status !== 'done' && meta?.mode === 'baseline') {
    headline = <>Without JEV the AI <b className="text-rose-700">did not finish</b> ({fmtNum(m.frontier_tokens)} tokens){g.captain ? <>. With JEV: <b className="text-violet-700">done</b> with {fmtNum(g.captain.frontier_tokens)}</> : ''}</>
    headColor = '#e11d48'
  } else if (m && m.status === 'done') {
    if (m.route === 'autopilot' && learned) {
      const x = learned.wall_ms / Math.max(1, m.wall_ms)
      headline = <><b className="text-amber-700">{x.toFixed(1)}× faster</b> · no AI needed</>
      bars = [['First time', learned.wall_ms, fmtMs(learned.wall_ms), 'var(--color-copilot)'], ['Now', m.wall_ms, fmtMs(m.wall_ms), 'var(--color-auto)']]
      headColor = 'var(--color-auto)'
    } else if (meta.mode === 'captain' && g.baseline?.frontier_tokens) {
      const d = 1 - m.frontier_tokens / g.baseline.frontier_tokens
      headline = <><b className="text-violet-700">{Math.abs(d * 100).toFixed(0)}% {d >= 0 ? 'fewer' : 'more'}</b> AI tokens than without JEV</>
      bars = [['Without JEV', g.baseline.frontier_tokens, fmtNum(g.baseline.frontier_tokens), '#94a3b8'], ['With JEV', m.frontier_tokens, fmtNum(m.frontier_tokens), 'var(--color-captain)']]
      headColor = 'var(--color-captain)'
    } else if (meta.mode === 'baseline' && g.captain?.frontier_tokens) {
      const d = m.frontier_tokens / g.captain.frontier_tokens
      headline = <>Without JEV: <b className="text-slate-900">{d.toFixed(1)}×</b> the AI tokens</>
      bars = [['Without JEV', m.frontier_tokens, fmtNum(m.frontier_tokens), '#94a3b8'], ['With JEV', g.captain.frontier_tokens, fmtNum(g.captain.frontier_tokens), 'var(--color-captain)']]
    } else if (m.route?.includes('copilot')) {
      headline = <><b className="text-cyan-700">Learned</b> · run it again to see it instant →</>
      headColor = 'var(--color-copilot)'
    }
  }


  return (
    <section className="glass rounded-2xl shrink-0 flex items-stretch divide-x divide-slate-200 relative">
      <LensTag text="Practical utility: speed, model calls and API spend, measured on every flight" />
      <div className="px-5 py-3 flex flex-col justify-center flex-1 min-w-[300px] max-w-[520px]">
        <div className="label">Result</div>
        <div className="text-[14px] leading-snug mt-0.5" style={{ color: headColor }}>{headline}</div>
        {bars && <Bars rows={bars} />}
      </div>
      <Gauge label="Time" value={m ? fmtMs(m.wall_ms) : '–'} sub={m ? (m.api_wait_ms > 500 ? `incl. ${fmtMs(m.api_wait_ms)} API waits` : m.human_ms > 500 ? `incl. ${fmtMs(m.human_ms)} waiting for you` : m.route === 'autopilot' ? 'from memory' : '') : undefined} color={m?.route === 'autopilot' ? 'var(--color-auto)' : '#111827'} />
      <Gauge label="Local AI calls" value={m ? m.local_calls : '–'} color="var(--color-copilot)" />
      <Gauge label="Cloud AI tokens" value={m ? fmtNum(m.frontier_tokens) : '–'} color="var(--color-captain)" />
      <Gauge label="Chores remembered" value={skills.length} color="var(--color-auto)" />
    </section>
  )
}

function Bars({ rows }: { rows: [string, number, string, string][] }) {
  const max = Math.max(...rows.map(r => r[1]), 1)
  return (
    <div className="mt-1.5 space-y-1">
      {rows.map(([l, val, txt, c]) => (
        <div key={l} className="flex items-center gap-2 text-[11.5px]">
          <span className="w-[78px] text-dim shrink-0">{l}</span>
          <div className="flex-1 h-2 rounded-full bg-slate-50 overflow-hidden">
            <motion.div initial={{ width: 0 }} animate={{ width: `${Math.max(3, (val / max) * 100)}%` }} transition={{ duration: .7, ease: 'easeOut' }} className="h-full rounded-full" style={{ background: c }} />
          </div>
          <span className="w-[52px] text-right tabular-nums text-slate-900">{txt}</span>
        </div>
      ))}
    </div>
  )
}
