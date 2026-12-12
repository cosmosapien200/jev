import { AnimatePresence, motion } from 'framer-motion'
import { PlayCircle, Compass } from 'lucide-react'
import { useEffect, useState } from 'react'
import { deepLinkId, useS } from '../store'
import { startTour } from './Tour'

const STEPS = [
  { c: 'var(--color-captain)', i: '🧑‍✈️', t: 'The captain delegates', d: 'A frontier model gets your request and hands the whole chore to JEV in one MCP call.' },
  { c: 'var(--color-copilot)', i: '🧠', t: 'The co-pilot flies', d: 'A 4B model on a local GPU plans the clicks from a compact page snapshot, and JEV checks the result on the page.' },
  { c: 'var(--color-auto)', i: '⚡', t: 'The autopilot remembers', d: 'The route is saved as a skill. Next time, with new values, it replays in about 1 s with no model at all.' },
]

export default function Intro() {
  const conn = useS(s => s.conn)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (conn === 'connecting') return
    if (!localStorage.getItem('jev-intro') && !deepLinkId) setOpen(true)  // a shared link goes straight to its flight
  }, [conn])
  const close = () => { localStorage.setItem('jev-intro', '1'); setOpen(false) }
  return (
    <AnimatePresence>
      {open && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 z-[60] bg-[#04060d]/80 backdrop-blur-md grid place-items-center p-6">
          <motion.div initial={{ y: 24, scale: .97 }} animate={{ y: 0, scale: 1 }} transition={{ type: 'spring', stiffness: 260, damping: 24 }}
            className="glass rounded-3xl max-w-[880px] w-full p-8" style={{ background: 'rgba(10,14,28,.92)' }}>
            <div className="flex items-center gap-3 mb-2">
              <div className="size-10 rounded-2xl grid place-items-center bg-gradient-to-br from-amber-300 via-indigo-400 to-cyan-300 text-[#0b0e1c] font-black text-[19px]">J</div>
              <div className="label">JEV · an MCP server for browser chores</div>
            </div>
            <h1 className="text-[30px] font-bold text-white leading-tight tracking-tight">Big models shouldn't click buttons.<br /><span className="bg-gradient-to-r from-violet-300 via-cyan-300 to-amber-300 bg-clip-text text-transparent">They should delegate.</span></h1>
            <p className="text-[14.5px] text-white/75 mt-3 max-w-[680px] leading-relaxed">A frontier model usually drives a browser one click per tool call, reading the whole page back every time. JEV takes the whole chore in one call, flies it with a small local model, verifies the result, and remembers the route.</p>
            <div className="grid grid-cols-3 gap-3 mt-6">
              {STEPS.map((s, i) => (
                <motion.div key={s.t} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .15 + i * .12 }}
                  className="rounded-2xl p-4 border" style={{ borderColor: `color-mix(in oklab, ${s.c} 35%, transparent)`, background: `linear-gradient(180deg, color-mix(in oklab, ${s.c} 12%, transparent), transparent)` }}>
                  <div className="text-[22px]">{s.i}</div>
                  <div className="font-bold text-[14px] mt-1.5" style={{ color: s.c }}>{i + 1}. {s.t}</div>
                  <div className="text-[12.5px] text-white/75 mt-1 leading-snug">{s.d}</div>
                </motion.div>
              ))}
            </div>
            <div className="flex items-center gap-4 mt-5 text-[12px] text-dim">
              <span>🛡 Send, delete and pay wait for a human</span><span>✓ Success is checked on the page, not guessed</span><span>🧾 Every step leaves a receipt</span>
            </div>
            <div className="flex items-center gap-3 mt-7">
              <button onClick={() => { close(); startTour() }} className="flex items-center gap-2 rounded-2xl px-5 py-3 text-[14.5px] font-bold text-[#1b1200] bg-gradient-to-r from-amber-300 to-amber-400 shadow-[0_0_30px_rgba(251,191,36,.4)] hover:brightness-110">
                <PlayCircle size={18} /> Take the guided flight · 2 min
              </button>
              <button onClick={close} className="flex items-center gap-2 rounded-2xl px-4 py-3 text-[13.5px] font-semibold border border-white/15 hover:bg-white/5">
                <Compass size={16} /> Explore on my own
              </button>
              <div className="flex-1 text-right text-[11.5px] text-dim leading-snug">
                {conn === 'live' ? <>● Live: a real browser and a real 4B model on this machine.</> : <>You are watching recordings of real runs.<br />The live cockpit needs the local GPU.</>}
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function openIntro() { localStorage.removeItem('jev-intro'); location.reload() }
