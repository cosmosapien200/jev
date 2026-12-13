import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { useFlight, LensTag } from '../ui'
import { useS } from '../store'
import { IdeaDot, type Idea } from '../icons'

const TONE_IDEA: Record<string, Idea> = { captain: 'bigai', copilot: 'smallai', autopilot: 'memory', tool: 'open', guard: 'guard', ok: 'check', idle: 'idle', error: 'error' }

const TONE: Record<string, string> = {
  captain: 'var(--color-captain)', copilot: 'var(--color-copilot)', autopilot: 'var(--color-auto)', tool: '#94a3b8',
  guard: 'var(--color-guard)', ok: 'var(--color-ok)', idle: '#4f46e5', error: '#e11d48',
}

export default function Viewport() {
  const { v, frame, replay } = useFlight()
  const conn = useS(s => s.conn)
  const lastUrl = useS(s => s.lastUrl)
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 1, h: 1 })
  useEffect(() => {
    if (!box.current) return
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }))
    ro.observe(box.current)
    return () => ro.disconnect()
  }, [])
  // image is object-contain: compute where it actually sits
  const fw = frame?.w || 1280, fh = frame?.h || 820
  const scale = Math.min(size.w / fw, size.h / fh)
  const iw = fw * scale, ih = fh * scale
  const ox = (size.w - iw) / 2, oy = (size.h - ih) / 2
  const ring = v.ring
  const rs = ring ? Math.min(iw / ring.vw, ih / ring.vh) : 1
  const url = v.url || (replay ? '' : lastUrl) || (v.meta?.site ?? '')
  const tone = TONE[v.narrator.tone] || '#4f46e5'
  const flying = v.phase === 'flying' || v.phase === 'boarding'

  return (
    <section className="glass rounded-2xl flex flex-col flex-1 min-h-0 relative overflow-hidden">
      <LensTag text="Presentation: the real browser JEV drives, streamed live over CDP" />
      {/* browser chrome */}
      <div className="flex items-center gap-3 px-4 py-2.5 border-b border-slate-200 shrink-0">
        <div className="flex items-center gap-2 shrink-0"><span className="step-badge" style={{ background: '#0891b2' }}>2</span><span className="font-display text-[16px] font-semibold text-slate-900 whitespace-nowrap">Watch it work</span></div>
        <div className="flex-1 min-w-0 rounded-lg bg-slate-100 border border-slate-200 px-3 py-1 text-[12px] text-dim num truncate">
          {url && !url.endsWith('/welcome.html') ? url.replace(/^https?:\/\//, '') : 'waiting for a chore…'}
        </div>
        <div className="flex items-center gap-1.5 text-[11.5px] font-semibold">
          {replay ? <span title="You are watching a recording of a real run" className="rounded-full px-2 py-0.5 bg-amber-50 text-amber-700">● Recording</span>
            : conn === 'live' ? <span title="A real browser on the demo machine" className="rounded-full px-2 py-0.5 bg-emerald-50 text-emerald-700 flex items-center gap-1"><i className="size-1.5 rounded-full bg-emerald-400 pulse-dot" /> Live</span>
              : <span className="text-dim">○ Offline</span>}
        </div>
      </div>
      <div ref={box} className="relative flex-1 min-h-0 bg-slate-100 grid-lines">
        {frame ? (
          <img src={`data:image/jpeg;base64,${frame.jpeg}`} className="absolute inset-0 w-full h-full object-contain select-none" draggable={false} alt="the browser JEV is driving" />
        ) : (
          <div className="absolute inset-0 grid place-items-center text-dim text-sm">
            {conn === 'offline' ? <div className="text-center"><div className="text-[34px] mb-2">🖥️</div><div className="text-slate-700 text-[14px]">The browser JEV drives appears here.</div><div className="mt-1">Pick a chore on the left, or press <b className="text-amber-700">▶ Start the 2-minute tour</b>.</div></div> : 'Connecting to the browser…'}
          </div>
        )}
        <AnimatePresence>
          {ring && frame && (
            <motion.div key={ring.key} initial={{ opacity: 0, scale: 1.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
              transition={{ type: 'spring', stiffness: 380, damping: 26 }}
              className="absolute pointer-events-none"
              style={{ left: ox + ring.box[0] * rs - 5, top: oy + ring.box[1] * rs - 5, width: ring.box[2] * rs + 10, height: ring.box[3] * rs + 10 }}>
              <div className="absolute inset-0 rounded-lg border-2" style={{ borderColor: tone, boxShadow: `0 0 0 4px color-mix(in oklab, ${tone} 20%, transparent)` }} />
              <div className={`absolute -top-6 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-semibold num ${ox + ring.box[0] * rs > size.w * 0.6 ? 'right-0' : 'left-0'}`} style={{ background: tone, color: '#ffffff' }}>{ring.label}</div>
            </motion.div>
          )}
        </AnimatePresence>
        {flying && <div className="absolute inset-x-0 top-0 h-0.5 shimmer" style={{ background: `linear-gradient(90deg, transparent, ${tone}, transparent)`, backgroundSize: '200% 100%' }} />}
      </div>
      {/* narrator */}
      <div className="shrink-0 border-t border-slate-200 px-4 py-3 flex items-center gap-3 min-h-[54px] bg-white">
        <AnimatePresence mode="wait">
          <motion.div key={v.narrator.text} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: .22 }}
            className="flex items-center gap-3 min-w-0">
            <IdeaDot idea={TONE_IDEA[v.narrator.tone] || 'idle'} size={28} />
            <span className="text-[14.5px] leading-snug font-medium" style={{ color: v.narrator.tone === 'idle' ? undefined : '#111827' }}>{v.narrator.text}</span>
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  )
}
