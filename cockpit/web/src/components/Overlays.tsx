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
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 z-50 bg-slate-900/25 backdrop-blur-[2px] grid place-items-center">
          <motion.div initial={{ scale: .9, y: 20 }} animate={{ scale: 1, y: 0 }} transition={{ type: 'spring', stiffness: 300, damping: 22 }}
            className="glass glow-guard rounded-3xl w-[460px] p-6" style={{ background: '#ffffff' }}>
            <div className="flex items-center gap-3 mb-4">
              <div className="size-12 rounded-2xl grid place-items-center bg-rose-100 text-rose-700"><ShieldAlert size={24} /></div>
              <div>
                <div className="font-display text-[19px] font-bold text-slate-900">May JEV do this?</div>
                <div className="text-[12.5px] text-rose-700">This click can’t be undone, so JEV stopped to ask you.</div>
              </div>
            </div>
            <div className="rounded-xl bg-slate-100 border border-rose-200 p-3.5 mb-2">
              <div className="text-[15px] text-slate-900 leading-snug">{plainGuard(g!.text)}</div>
              <div className="text-[12px] text-dim mt-1.5">For the request: <span className="text-slate-900">{v.meta?.task}</span></div>
            </div>
            <details className="text-[11.5px] text-dim mb-4"><summary className="cursor-pointer hover:text-slate-900">What JEV reported</summary><div className="mt-1 num text-[11px] text-slate-500">{g!.text}{g!.category ? ` · category: ${g!.category}` : ''}</div></details>
            <div className="flex gap-2">
              <Btn kind="ghost" className="flex-1 py-2.5" onClick={() => api('api/confirm', { approve: false })}>No, don’t</Btn>
              <Btn kind="ok" className="flex-1 py-2.5" onClick={() => api('api/confirm', { approve: true })}>Yes, go ahead</Btn>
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
  const COL: Record<string, string> = { llm_call: '#0891b2', route_predict: '#d97706', verify: '#059669', skill_change: '#d97706', guard: '#e11d48', mcp_call: '#94a3b8', captain_msg: '#7c3aed' }
  const seek = (x: number) => set({ replay: { ...r, cursor: Math.max(0, Math.min(r.duration, x)), playing: false } })
  return (
    <motion.div initial={{ y: 10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="glass rounded-2xl px-3 py-2 flex flex-wrap items-center gap-x-3 gap-y-2 shrink-0 border-amber-200">
      <span className="text-[11px] font-bold text-amber-700 flex items-center gap-1.5 shrink-0"><RotateCcw size={13} /> REPLAY</span>
      <button onClick={() => set({ replay: { ...r, playing: !r.playing, cursor: r.cursor >= r.duration ? 0 : r.cursor } })}
        className="size-8 grid place-items-center rounded-full bg-amber-300 text-[#1b1200] shrink-0">{r.playing ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}</button>
      <div className="relative flex-1 h-6 cursor-pointer group" onClick={e => { const b = (e.currentTarget as HTMLDivElement).getBoundingClientRect(); seek(((e.clientX - b.left) / b.width) * r.duration) }}>
        <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-slate-100" />
        <div className="absolute left-0 top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-amber-300" style={{ width: `${pct}%` }} />
        {marks.map((e, i) => <i key={i} className="absolute top-1/2 -translate-y-1/2 w-[3px] h-3.5 rounded-full" style={{ left: `${((e.t ?? 0) / r.duration) * 100}%`, background: COL[e.type] }} title={e.type} />)}
        <div className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-3.5 rounded-full bg-white shadow" style={{ left: `${pct}%` }} />
      </div>
      <span className="num text-[11.5px] text-dim w-[88px] text-right shrink-0">{(r.cursor / 1000).toFixed(1)} / {(r.duration / 1000).toFixed(1)} s</span>
      <div className="flex rounded-lg bg-slate-100 p-0.5 shrink-0">
        {[0.5, 1, 2, 4].map(s => <button key={s} onClick={() => set({ replay: { ...r, speed: s } })} className={`num px-1.5 py-0.5 rounded-md text-[11px] ${r.speed === s ? 'bg-white text-slate-900 shadow-sm' : 'text-dim'}`}>{s}×</button>)}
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
            className={`glass rounded-xl px-4 py-2 text-[12.5px] ${t.tone === 'error' ? 'text-rose-700 border-rose-300' : 'text-slate-900'}`}>{t.text}</motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

// "held for confirmation (irreversible: confirm it): click button "Delete"" -> "Click “Delete”"
export function plainGuard(text?: string) {
  if (!text) return 'Do an irreversible action.'
  const m = text.match(/(click|press|submit|select|fill)\s+(?:button|link|menuitem|tab|checkbox|e\d+)?\s*"([^"]+)"/i)
  if (m) return <>{m[1][0].toUpperCase() + m[1].slice(1).toLowerCase()} <b className="text-rose-700">“{m[2]}”</b></>
  return text.replace(/^.*?:\s*/, '')
}
