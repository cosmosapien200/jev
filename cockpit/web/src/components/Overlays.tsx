import { AnimatePresence, motion } from 'framer-motion'
import { Pause, Play, Radio, RotateCcw, ShieldAlert } from 'lucide-react'
import { api, useS } from '../store'
import { Btn, useFlight } from '../ui'

export function GuardModal() {
  const { v, replay } = useFlight()
  const conn = useS(s => s.conn)
  const g = v.guard
  const open = !!g && !g.decided && !replay && conn === 'live'
  return (
    <AnimatePresence>
      {open && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 z-50 bg-black/55 backdrop-blur-[2px] grid place-items-center">
          <motion.div initial={{ scale: .9, y: 20 }} animate={{ scale: 1, y: 0 }} transition={{ type: 'spring', stiffness: 300, damping: 22 }}
            className="glass glow-guard rounded-3xl w-[460px] p-6" style={{ background: 'rgba(30,10,18,.95)' }}>
            <div className="flex items-center gap-3 mb-3">
              <div className="size-11 rounded-2xl grid place-items-center bg-rose-400/20 text-rose-300"><ShieldAlert size={22} /></div>
              <div>
                <div className="text-[16px] font-bold text-white">Approval needed</div>
                <div className="text-[12px] text-rose-200/80">JEV's guard held an irreversible click{g!.category ? <> · <span className="uppercase tracking-wide font-bold text-rose-200">{g!.category}</span></> : null}</div>
              </div>
            </div>
            <div className="rounded-xl bg-black/30 border border-rose-300/20 p-3 text-[13px] text-rose-50 leading-snug mb-2">{g!.text || 'An irreversible action is waiting.'}</div>
            <div className="text-[12px] text-dim mb-4">Task: <span className="text-white">{v.meta?.task}</span></div>
            <div className="flex gap-2">
              <Btn kind="ghost" className="flex-1 py-2.5" onClick={() => api('api/confirm', { approve: false })}>Deny</Btn>
              <Btn kind="ok" className="flex-1 py-2.5" onClick={() => api('api/confirm', { approve: true })}>Approve &amp; run it</Btn>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function ReplayBar() {
  const { view, replay, set, conn } = useS()
  if (view !== 'replay' || !replay) return null
  const r = replay
  const pct = (r.cursor / r.duration) * 100
  const marks = r.events.filter(e => ['llm_call', 'route_predict', 'verify', 'skill_change', 'guard', 'mcp_call', 'captain_msg'].includes(e.type))
  const COL: Record<string, string> = { llm_call: '#22d3ee', route_predict: '#fbbf24', verify: '#34d399', skill_change: '#fbbf24', guard: '#fb7185', mcp_call: '#94a3b8', captain_msg: '#a78bfa' }
  const seek = (x: number) => set({ replay: { ...r, cursor: Math.max(0, Math.min(r.duration, x)), playing: false } })
  return (
    <motion.div initial={{ y: 10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="glass rounded-2xl px-3 py-2 flex flex-wrap items-center gap-x-3 gap-y-2 shrink-0 border-amber-300/30">
      <span className="text-[11px] font-bold text-amber-300 flex items-center gap-1.5 shrink-0"><RotateCcw size={13} /> REPLAY</span>
      <button onClick={() => set({ replay: { ...r, playing: !r.playing, cursor: r.cursor >= r.duration ? 0 : r.cursor } })}
        className="size-8 grid place-items-center rounded-full bg-amber-300 text-[#1b1200] shrink-0">{r.playing ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}</button>
      <div className="relative flex-1 h-6 cursor-pointer group" onClick={e => { const b = (e.currentTarget as HTMLDivElement).getBoundingClientRect(); seek(((e.clientX - b.left) / b.width) * r.duration) }}>
        <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-white/10" />
        <div className="absolute left-0 top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-amber-300" style={{ width: `${pct}%` }} />
        {marks.map((e, i) => <i key={i} className="absolute top-1/2 -translate-y-1/2 w-[3px] h-3.5 rounded-full" style={{ left: `${((e.t ?? 0) / r.duration) * 100}%`, background: COL[e.type] }} title={e.type} />)}
        <div className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-3.5 rounded-full bg-white shadow" style={{ left: `${pct}%` }} />
      </div>
      <span className="num text-[11.5px] text-dim w-[88px] text-right shrink-0">{(r.cursor / 1000).toFixed(1)} / {(r.duration / 1000).toFixed(1)} s</span>
      <div className="flex rounded-lg bg-black/30 p-0.5 shrink-0">
        {[0.5, 1, 2, 4].map(s => <button key={s} onClick={() => set({ replay: { ...r, speed: s } })} className={`num px-1.5 py-0.5 rounded-md text-[11px] ${r.speed === s ? 'bg-white/10 text-white' : 'text-dim'}`}>{s}×</button>)}
      </div>
      {conn === 'live' && <Btn onClick={() => set({ view: 'live', replay: null })}><Radio size={13} /> Back to live</Btn>}
    </motion.div>
  )
}

export function Toasts() {
  const toasts = useS(s => s.toasts)
  return (
    <div className="absolute bottom-28 left-1/2 -translate-x-1/2 z-50 flex flex-col items-center gap-2 pointer-events-none">
      <AnimatePresence>
        {toasts.map(t => (
          <motion.div key={t.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className={`glass rounded-xl px-4 py-2 text-[12.5px] ${t.tone === 'error' ? 'text-rose-200 border-rose-400/40' : 'text-white'}`}>{t.text}</motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
