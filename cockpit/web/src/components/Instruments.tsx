import { motion } from 'framer-motion'
import { useS } from '../store'
import { fmtMs, fmtNum, useFlight, LensTag } from '../ui'

function Gauge({ label, value, sub, color = '#fff', big }: { label: string; value: React.ReactNode; sub?: React.ReactNode; color?: string; big?: boolean }) {
  return (
    <div className="px-4 py-2 min-w-0">
      <div className="label truncate">{label}</div>
      <motion.div key={String(value)} initial={{ opacity: .3, y: 4 }} animate={{ opacity: 1, y: 0 }} className={`font-display ${big ? 'text-[28px]' : 'text-[23px]'} leading-tight font-semibold tabular-nums`} style={{ color }}>{value}</motion.div>
      {sub && <div className="text-[11.5px] text-dim truncate">{sub}</div>}
    </div>
  )
}

export default function Instruments() {
  const { v } = useFlight()
  const { ghosts, landed, skills } = useS()
  const m = v.metrics
  const meta = v.meta
  const g = meta?.mission ? ghosts[meta.mission] || {} : {}
  const learned = g['direct_copilot'] || g['direct_autopilot→copilot']

  // headline comparison for this flight
  let headline: React.ReactNode = <span className="text-white/75">Run any chore <b className="text-white">twice</b>. The second time JEV remembers it and needs no AI.</span>
  let bars: [string, number, string, string][] | null = null  // label, value, shown text, colour
  let headColor = '#a5b4fc'
  if (m && m.status !== 'done' && meta?.mode === 'baseline') {
    headline = <>Without JEV the AI <b className="text-rose-300">did not finish</b> ({fmtNum(m.frontier_tokens)} tokens){g.captain ? <>. With JEV: <b className="text-violet-300">done</b> with {fmtNum(g.captain.frontier_tokens)}</> : ''}</>
    headColor = '#fb7185'
  } else if (m && m.status === 'done') {
    if (m.route === 'autopilot' && learned) {
      const x = learned.wall_ms / Math.max(1, m.wall_ms)
      headline = <><b className="text-amber-300">{x.toFixed(1)}× faster</b> than the first time, with <b className="text-amber-300">no AI calls</b> (was {learned.local_calls})</>
      bars = [['First time', learned.wall_ms, fmtMs(learned.wall_ms), 'var(--color-copilot)'], ['Now', m.wall_ms, fmtMs(m.wall_ms), 'var(--color-auto)']]
      headColor = 'var(--color-auto)'
    } else if (meta.mode === 'captain' && g.baseline?.frontier_tokens) {
      const d = 1 - m.frontier_tokens / g.baseline.frontier_tokens
      headline = <><b className="text-violet-300">{Math.abs(d * 100).toFixed(0)}% {d >= 0 ? 'fewer' : 'more'}</b> big-model tokens than the same AI without JEV</>
      bars = [['Without JEV', g.baseline.frontier_tokens, fmtNum(g.baseline.frontier_tokens), '#94a3b8'], ['With JEV', m.frontier_tokens, fmtNum(m.frontier_tokens), 'var(--color-captain)']]
      headColor = 'var(--color-captain)'
    } else if (meta.mode === 'baseline' && g.captain?.frontier_tokens) {
      const d = m.frontier_tokens / g.captain.frontier_tokens
      headline = <>Without JEV the AI used <b className="text-white">{d.toFixed(1)}×</b> the tokens it needs with JEV</>
      bars = [['Without JEV', m.frontier_tokens, fmtNum(m.frontier_tokens), '#94a3b8'], ['With JEV', g.captain.frontier_tokens, fmtNum(g.captain.frontier_tokens), 'var(--color-captain)']]
    } else if (m.route?.includes('copilot')) {
      headline = <>Learned with <b className="text-cyan-300">{m.local_calls} free local AI call{m.local_calls === 1 ? '' : 's'}</b>. Run it again, even with new values →</>
      headColor = 'var(--color-copilot)'
    }
  }

  const auto = landed.filter(l => l.route === 'autopilot' && l.status === 'done')
  const saved = auto.reduce((a, l) => { const g = ghosts[l.meta?.mission] || {}; return a + ((g['direct_copilot'] || g['direct_autopilot→copilot'])?.local_calls ?? 2) }, 0)
  const paths = skills.reduce((a: number, s: any) => a + s.paths.length, 0)

  return (
    <section className="glass rounded-2xl shrink-0 flex items-stretch divide-x divide-white/5 relative">
      <LensTag text="Practical utility: speed, model calls and API spend, measured on every flight" />
      <div className="px-4 py-2.5 flex flex-col justify-center min-w-[320px] max-w-[460px]">
        <div className="label">Result of this run</div>
        <div className="text-[14px] leading-snug mt-0.5" style={{ color: headColor }}>{headline}</div>
        {bars && <Bars rows={bars} />}
      </div>
      <Gauge label="Time" value={m ? fmtMs(m.wall_ms) : '–'} sub={m ? (m.api_wait_ms > 500 ? `incl. ${fmtMs(m.api_wait_ms)} waiting on API limits` : m.human_ms > 500 ? `incl. ${fmtMs(m.human_ms)} waiting for you` : m.route === 'autopilot' ? 'replayed from memory' : m.route?.includes('copilot') ? 'small model planned it' : '') : ' '} color={m?.route === 'autopilot' ? 'var(--color-auto)' : '#fff'} />
      <Gauge label="Small-model calls" value={m ? m.local_calls : '–'} sub={m ? 'local, free' : ' '} color="var(--color-copilot)" />
      <Gauge label="Big-model tokens" value={m ? fmtNum(m.frontier_tokens) : '–'} sub={m ? (m.frontier_usd ? `≈ $${m.frontier_usd.toFixed(4)}` : meta?.mode === 'direct' ? 'none used' : '') : ' '} color="var(--color-captain)" />
      <Gauge label="AI calls saved so far" value={saved} sub={`${auto.length} of ${landed.length} run${landed.length === 1 ? '' : 's'} came from memory`} color="var(--color-auto)" big />
      <Gauge label="Chores JEV remembers" value={<>{skills.length}<span className="text-[13px] text-dim font-sans"> · {paths} route{paths === 1 ? '' : 's'}</span></>} sub="each works with new values" />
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
          <div className="flex-1 h-2 rounded-full bg-white/5 overflow-hidden">
            <motion.div initial={{ width: 0 }} animate={{ width: `${Math.max(3, (val / max) * 100)}%` }} transition={{ duration: .7, ease: 'easeOut' }} className="h-full rounded-full" style={{ background: c }} />
          </div>
          <span className="w-[52px] text-right tabular-nums text-white/85">{txt}</span>
        </div>
      ))}
    </div>
  )
}
