import { useEffect, useState } from 'react'
import { useS } from '../store'
import { ROLE, useFlight, LensTag } from '../ui'
import type { Lane } from '../derive'

const LANES: Lane[] = ['captain', 'tool', 'copilot', 'autopilot', 'guard']

export default function Strip() {
  const { v, replay } = useFlight()
  const rep = useS(s => s.replay)
  const [now, setNow] = useState(0)
  const flying = !replay && v.meta && v.phase !== 'landed'
  useEffect(() => {
    if (!flying) return
    const id = setInterval(() => setNow(Date.now() - v.meta.ts), 100)
    return () => clearInterval(id)
  }, [flying, v.meta?.ts])
  const T = replay && rep ? rep.cursor : flying ? Math.max(now, v.t) : v.t
  const span = Math.max(T, 1000) * 1.04
  const used = LANES.filter(l => v.segs.some(s => s.lane === l))
  const lanes = used.length ? used : (['tool', 'copilot', 'autopilot'] as Lane[])
  const ticks = niceTicks(span)

  return (
    <section className="glass rounded-2xl px-3 py-2 shrink-0 relative">
      <LensTag text="Innovation: where the time goes (captain, MCP, co-pilot, autopilot)" />
      <div className="flex items-center justify-between mb-1">
        <div className="label">Flight strip</div>
        <div className="num text-[11px] text-dim">{(T / 1000).toFixed(1)} s</div>
      </div>
      <div className="relative">
        {lanes.map(l => (
          <div key={l} className="flex items-center h-[15px] my-[3px]">
            <div className="w-[78px] shrink-0 text-[10.5px] font-semibold flex items-center gap-1" style={{ color: ROLE[l].color }}>{ROLE[l].icon} {l === 'tool' ? 'MCP' : ROLE[l].label}</div>
            <div className="relative flex-1 h-full rounded bg-white/[0.03]">
              {v.segs.filter(s => s.lane === l).map((s, i) => {
                const t1 = s.t1 ?? T
                return <div key={i} title={`${s.label} · ${((t1 - s.t0) / 1000).toFixed(2)} s`}
                  className={`absolute top-0.5 bottom-0.5 rounded-sm ${s.t1 == null ? 'shimmer' : ''}`}
                  style={{ left: `${(s.t0 / span) * 100}%`, width: `max(3px, ${((t1 - s.t0) / span) * 100}%)`, background: ROLE[l].color, opacity: .85 }} />
              })}
            </div>
          </div>
        ))}
        <div className="flex ml-[78px] relative h-3 mt-0.5">
          {ticks.map(t => <span key={t} className="absolute num text-[9.5px] text-dim -translate-x-1/2" style={{ left: `${(t / span) * 100}%` }}>{t / 1000}s</span>)}
        </div>
      </div>
    </section>
  )
}

function niceTicks(span: number) {
  const steps = [250, 500, 1000, 2000, 5000, 10000, 20000, 30000, 60000]
  const step = steps.find(s => span / s <= 8) || 60000
  const out: number[] = []
  for (let t = 0; t <= span; t += step) out.push(t)
  return out
}
