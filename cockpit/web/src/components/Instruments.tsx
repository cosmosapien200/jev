import { motion } from 'framer-motion'
import { useS } from '../store'
import { fmtMs, fmtNum, useFlight, LensTag } from '../ui'

function Gauge({ label, value, sub, color = '#fff', big }: { label: string; value: React.ReactNode; sub?: React.ReactNode; color?: string; big?: boolean }) {
  return (
    <div className="px-4 py-2 min-w-0">
      <div className="label truncate">{label}</div>
      <motion.div key={String(value)} initial={{ opacity: .3, y: 4 }} animate={{ opacity: 1, y: 0 }} className={`num ${big ? 'text-[26px]' : 'text-[21px]'} leading-tight font-semibold`} style={{ color }}>{value}</motion.div>
      {sub && <div className="text-[11px] text-dim truncate">{sub}</div>}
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
  let headline: React.ReactNode = <span className="text-dim">Fly a mission twice: the second time it runs on autopilot.</span>
  let headColor = '#a5b4fc'
  if (m && m.status !== 'done' && meta?.mode === 'baseline') {
    headline = <>Captain alone <b className="text-rose-300">did not finish</b> after {fmtMs(m.wall_ms)} and {fmtNum(m.frontier_tokens)} frontier tokens{g.captain ? <> · with JEV: <b className="text-violet-300">done in {fmtMs(g.captain.wall_ms)}</b>, {fmtNum(g.captain.frontier_tokens)} tokens</> : ''}</>
    headColor = '#fb7185'
  } else if (m && m.status === 'done') {
    if (m.route === 'autopilot' && learned) {
      const x = learned.wall_ms / Math.max(1, m.wall_ms)
      headline = <><b className="text-amber-300">{x.toFixed(1)}× faster</b> than when it was learned · <b className="text-amber-300">{learned.local_calls} → 0</b> model calls</>
      headColor = 'var(--color-auto)'
    } else if (meta.mode === 'captain' && g.baseline?.frontier_tokens) {
      const d = 1 - m.frontier_tokens / g.baseline.frontier_tokens
      headline = <><b className="text-violet-300">{d >= 0 ? '−' : '+'}{Math.abs(d * 100).toFixed(0)}% frontier tokens</b> vs the same captain without JEV ({fmtNum(g.baseline.frontier_tokens)})</>
      headColor = 'var(--color-captain)'
    } else if (meta.mode === 'baseline' && g.captain?.frontier_tokens) {
      const d = m.frontier_tokens / g.captain.frontier_tokens
      headline = <>Without JEV: <b className="text-white">{d.toFixed(1)}×</b> the frontier tokens of Captain + JEV ({fmtNum(g.captain.frontier_tokens)})</>
    } else if (m.route?.includes('copilot')) {
      headline = <>Learned with <b className="text-cyan-300">{m.local_calls} local calls</b>, $0 in API fees. Fly it again with new values →</>
      headColor = 'var(--color-copilot)'
    }
  }

  const auto = landed.filter(l => l.route === 'autopilot' && l.status === 'done')
  const saved = auto.reduce((a, l) => { const g = ghosts[l.meta?.mission] || {}; return a + ((g['direct_copilot'] || g['direct_autopilot→copilot'])?.local_calls ?? 2) }, 0)
  const paths = skills.reduce((a: number, s: any) => a + s.paths.length, 0)

  return (
    <section className="glass rounded-2xl shrink-0 flex items-stretch divide-x divide-white/5 relative">
      <LensTag text="Practical utility: speed, model calls and API spend, measured on every flight" />
      <div className="px-4 py-2 flex flex-col justify-center min-w-[300px] max-w-[440px]">
        <div className="label">This flight</div>
        <div className="text-[13px] leading-snug mt-0.5" style={{ color: headColor }}>{headline}</div>
      </div>
      <Gauge label="Flight time" value={m ? fmtMs(m.wall_ms) : '–'} sub={m ? (m.api_wait_ms > 500 ? `incl. ${fmtMs(m.api_wait_ms)} free-tier API waits` : m.human_ms > 500 ? `incl. ${fmtMs(m.human_ms)} waiting for you` : m.route === 'autopilot' ? 'autopilot replay' : m.route || '') : ' '} color={m?.route === 'autopilot' ? 'var(--color-auto)' : '#fff'} />
      <Gauge label="Co-pilot calls" value={m ? m.local_calls : '–'} sub={m ? `${fmtNum((m.local_prompt_tokens || 0) + (m.local_output_tokens || 0))} local tokens · $0` : ' '} color="var(--color-copilot)" />
      <Gauge label="Frontier tokens" value={m ? fmtNum(m.frontier_tokens) : '–'} sub={m ? (m.frontier_usd ? `≈ $${m.frontier_usd.toFixed(4)}` : meta?.mode === 'direct' ? 'no frontier model' : '') : ' '} color="var(--color-captain)" />
      <Gauge label="Session · model calls avoided" value={saved} sub={`${auto.length} autopilot landing${auto.length === 1 ? '' : 's'} of ${landed.length}`} color="var(--color-auto)" big />
      <Gauge label="Hangar" value={<>{skills.length}<span className="text-[13px] text-dim"> skills · {paths} paths</span></>} sub="reusable, parameterised routes" />
    </section>
  )
}
