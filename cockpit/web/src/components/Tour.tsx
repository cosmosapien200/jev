import { useEffect } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Pause, Play, SkipForward, X } from 'lucide-react'
import { api, openReplay, useS } from '../store'

const RUBRIC_C: Record<string, string> = { 'Technical execution': '#60a5fa', 'Practical utility': '#34d399', 'Innovation': '#f472b6', 'Presentation': '#fbbf24', 'Human + AI trust': '#fb7185' }

export async function startTour() {
  const S = useS.getState()
  if (!S.missions) return
  if (S.conn === 'live') {
    try { await api('api/reset', { skills: true }) } catch (e: any) { S.toast(e.message, 'error'); return }
  }
  S.set({ tour: { active: true, step: 0, waiting: false, countdown: null, paused: false, startedAt: Date.now() }, mode: 'direct', panel: null, lens: false })
  await runStep(0)
}

async function runStep(i: number) {
  const S = useS.getState()
  const st = S.missions.tour[i]
  if (!st) return
  S.set(s => ({ tour: { ...s.tour, step: i, waiting: false, countdown: null, startedAt: Date.now() } }))
  const m = Object.values(S.missions.apps).flatMap((a: any) => a.missions.map((x: any) => ({ ...x, app: a.id }))).find((x: any) => x.id === st.mission)
  if (m) S.set(s => ({ app: m.app, mission: m.id, values: { ...s.values, [m.id]: st.values } }))
  if (S.conn === 'live' && !m) {  // a demo-app task that is not in the jev repo (any more): skip the step
    if (S.missions.tour[i + 1]) return runStep(i + 1)
    S.set(s => ({ tour: { ...s.tour, active: false } }))
    return
  }
  if (S.conn === 'live') {
    try { await api('api/run', { mode: 'direct', mission: st.mission, values: st.values, guard: st.guard, tour_step: i }) }
    catch (e: any) { S.toast(e.message, 'error'); S.set(s => ({ tour: { ...s.tour, active: false } })) }
  } else {
    const f = S.flights.find(f => f.curated && f.tour_step === i)
    if (f) await openReplay(f)
    else { S.toast('No recording for this step.', 'error'); S.set(s => ({ tour: { ...s.tour, waiting: true } })) }
  }
}

export function TourController() {
  const { tour, landed, replay, view, conn, set, missions } = useS()
  // a step is finished when its mission lands (live) or its recording reaches the end (replay)
  useEffect(() => {
    if (!tour.active || tour.waiting) return
    const done = conn === 'live'
      ? landed.some(l => l.meta?.tour_step === tour.step && l.ts >= (tour.startedAt ?? 0))
      : view === 'replay' && replay && replay.meta.tour_step === tour.step && replay.cursor >= replay.duration
    if (done) set(s => ({ tour: { ...s.tour, waiting: true, countdown: tour.step + 1 < (missions?.tour.length || 0) ? 6 : null } }))
  }, [tour, landed, replay?.cursor, view, conn])
  useEffect(() => {
    if (!tour.active || tour.countdown == null || tour.paused) return
    if (tour.countdown <= 0) { runStep(tour.step + 1); return }
    const id = setTimeout(() => set(s => ({ tour: { ...s.tour, countdown: (s.tour.countdown ?? 1) - 1 } })), 1000)
    return () => clearTimeout(id)
  }, [tour.countdown, tour.paused, tour.active])
  return null
}

export function TourBar() {
  const { tour, missions, set, busy } = useS()
  const steps = missions?.tour || []
  const st = steps[tour.step]
  const last = tour.step + 1 >= steps.length
  return (
    <AnimatePresence>
      {tour.active && st && (
        <motion.div initial={{ y: -16, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -16, opacity: 0 }}
          className="mx-3 mb-2 rounded-2xl border border-amber-300/40 bg-gradient-to-r from-amber-300/15 via-amber-300/[0.06] to-transparent px-4 py-2.5 flex items-center gap-4 glow-auto">
          <div className="flex items-center gap-1.5 shrink-0">
            {steps.map((s: any, i: number) => (
              <div key={i} title={s.title} className={`h-1.5 rounded-full transition-all ${i < tour.step ? 'w-5 bg-amber-300' : i === tour.step ? 'w-9 bg-amber-300 shadow-[0_0_10px_#fbbf24]' : 'w-5 bg-white/15'}`} />
            ))}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="font-bold text-[13.5px] text-amber-200">{st.title}</span>
              <span className="text-[10.5px] font-bold rounded-full px-2 py-0.5" style={{ background: RUBRIC_C[st.rubric] || '#a5b4fc', color: '#0b0e1c' }}>⚖ {st.rubric}</span>
            </div>
            <div className="text-[12.5px] text-white/90 leading-snug mt-0.5">{st.say}</div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {tour.waiting && tour.countdown != null && <span className="num text-[11.5px] text-amber-200 mr-1">next in {tour.countdown}s</span>}
            {tour.waiting && last && <span className="text-[12px] font-bold text-emerald-300 mr-1">Tour complete ✓</span>}
            {tour.waiting && !last && (
              <>
                <button onClick={() => set(s => ({ tour: { ...s.tour, paused: !s.tour.paused } }))} className="rounded-lg p-1.5 hover:bg-white/10 text-amber-100" title={tour.paused ? 'resume' : 'pause'}>{tour.paused ? <Play size={14} /> : <Pause size={14} />}</button>
                <button disabled={busy} onClick={() => runStep(tour.step + 1)} className="rounded-lg p-1.5 hover:bg-white/10 text-amber-100" title="next step"><SkipForward size={14} /></button>
              </>
            )}
            <button onClick={() => set(s => ({ tour: { ...s.tour, active: false } }))} className="rounded-lg p-1.5 hover:bg-white/10 text-dim" title="exit tour"><X size={14} /></button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
