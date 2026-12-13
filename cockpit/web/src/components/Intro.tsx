import { AnimatePresence, motion } from 'framer-motion'
import { PlayCircle, MousePointerClick } from 'lucide-react'
import { useEffect, useState } from 'react'
import { deepLinkId, useS } from '../store'
import { startTour } from './Tour'

// The first thing a judge sees: what JEV is, why it matters, and one obvious next step.

const FLOW = [
  { i: '💬', c: '#c7d2fe', t: 'You ask', d: '“Add a white keyboard to my cart”' },
  { i: '🧑‍✈️', c: 'var(--color-captain)', t: 'Big AI hands it over', d: 'one call instead of dozens of clicks' },
  { i: '🧠', c: 'var(--color-copilot)', t: 'Small AI does it', d: 'first time: works out the clicks, locally', alt: { i: '⚡', c: 'var(--color-auto)', t: 'Memory replays it', d: 'next time: about 1 s, no AI at all' } },
  { i: '✅', c: 'var(--color-ok)', t: 'Checked on the page', d: 'proof, not a guess' },
]

type Tile = { value: string; label: string }

export default function Intro() {
  const conn = useS(s => s.conn)
  const [open, setOpen] = useState(false)
  const [stats, setStats] = useState<Tile[]>([])
  const [second, setSecond] = useState(false)
  useEffect(() => {
    if (conn === 'connecting') return
    if (!localStorage.getItem('jev-intro') && !deepLinkId) setOpen(true)  // a shared link goes straight to its run
  }, [conn])
  useEffect(() => {
    fetch('bench.json').then(r => r.json()).then(b => {
      const t: Tile[] = b.tiles || []
      const find = (re: RegExp) => t.find(x => re.test(x.label))
      const out: Tile[] = []
      const tok = find(/prompt tokens/); if (tok) out.push({ value: tok.value, label: 'fewer AI tokens per chore' })
      const auto = find(/autopilot/); if (auto) out.push({ value: auto.value, label: 'to redo a chore it has learned' })
      const done = find(/chores done by the 4B/); if (done) out.push({ value: done.value, label: 'test chores done by the small AI' })
      setStats(out)
    }).catch(() => {})
  }, [])
  useEffect(() => { if (!open) return; const id = setInterval(() => setSecond(x => !x), 2600); return () => clearInterval(id) }, [open])
  const close = () => { localStorage.setItem('jev-intro', '1'); setOpen(false) }

  return (
    <AnimatePresence>
      {open && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          className="absolute inset-0 z-[60] bg-[#050812]/85 backdrop-blur-xl overflow-y-auto scroll-thin">
          <div className="min-h-full grid place-items-center p-6">
            <motion.div initial={{ y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 220, damping: 26 }}
              className="max-w-[980px] w-full">
              <div className="flex items-center gap-2.5 mb-5">
                <div className="size-9 rounded-xl grid place-items-center bg-gradient-to-br from-amber-300 via-indigo-400 to-cyan-300 text-[#0b0e1c] font-black text-[17px] font-display">J</div>
                <span className="font-display font-bold text-white text-[17px]">JEV</span>
                <span className="text-dim text-[13px]">· a browser-chore helper for AI agents (MCP server)</span>
              </div>

              <h1 className="font-display text-[44px] max-[700px]:text-[32px] font-bold text-white leading-[1.08] tracking-tight">
                Teach an AI a browser chore once.<br />
                <span className="bg-gradient-to-r from-cyan-300 via-violet-300 to-amber-300 bg-clip-text text-transparent">It does it again for almost nothing.</span>
              </h1>
              <p className="text-[16px] text-white/70 mt-4 max-w-[720px] leading-relaxed">
                Today, big AI models click through websites one step at a time, reading the whole page again after every click. That is slow and expensive.
                JEV takes the <b className="text-white">whole chore in one go</b>, does it with a <b className="text-white">small AI on a local machine</b>, <b className="text-white">checks</b> that it worked, and <b className="text-white">remembers</b> how.
              </p>

              {/* how it works */}
              <div className="mt-8 grid grid-cols-4 max-[800px]:grid-cols-2 gap-3 relative">
                {FLOW.map((f, i) => {
                  const s = f.alt && second ? f.alt : f
                  return (
                    <motion.div key={i} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .2 + i * .12 }}
                      className="relative rounded-2xl p-4 border bg-white/[0.03] transition-colors duration-500" style={{ borderColor: `color-mix(in oklab, ${s.c} 40%, transparent)` }}>
                      <div className="text-[11px] font-semibold text-dim mb-2">Step {i + 1}{f.alt ? (second ? ' · next time' : ' · first time') : ''}</div>
                      <AnimatePresence mode="wait">
                        <motion.div key={s.t} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: .25 }}>
                          <div className="text-[28px] leading-none">{s.i}</div>
                          <div className="font-display font-semibold text-[16px] mt-2.5" style={{ color: s.c }}>{s.t}</div>
                          <div className="text-[13px] text-white/65 mt-1 leading-snug">{s.d}</div>
                        </motion.div>
                      </AnimatePresence>
                      {i < FLOW.length - 1 && <span className="max-[800px]:hidden absolute -right-[11px] top-1/2 -translate-y-1/2 z-10 size-5 grid place-items-center rounded-full bg-[#0e1325] border border-white/15 text-[11px] text-white/70">→</span>}
                    </motion.div>
                  )
                })}
              </div>

              {/* proof, measured (bench.json is generated from result files, not typed by hand) */}
              {stats.length > 0 && (
                <div className="mt-6 grid grid-cols-3 max-[700px]:grid-cols-1 gap-3">
                  {stats.map((s, i) => (
                    <motion.div key={s.label} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: .7 + i * .1 }}
                      className="rounded-2xl px-4 py-3 bg-gradient-to-b from-white/[0.06] to-transparent border border-white/8">
                      <div className="font-display text-[30px] font-bold text-white leading-none tabular-nums">{s.value}</div>
                      <div className="text-[13px] text-white/65 mt-1.5">{s.label}</div>
                    </motion.div>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-x-5 gap-y-1 mt-4 text-[13px] text-white/60">
                <span>🛡 Send, delete and pay wait for your OK</span><span>🧾 Every step is shown, nothing hidden</span><span>🔌 Works with any AI that speaks MCP</span>
              </div>

              <div className="flex flex-wrap items-center gap-3 mt-8">
                <button onClick={() => { close(); startTour() }}
                  className="flex items-center gap-2 rounded-2xl px-6 py-3.5 text-[16px] font-bold text-[#1b1200] bg-gradient-to-r from-amber-300 to-amber-400 shadow-[0_10px_40px_rgba(251,191,36,.35)] hover:brightness-110 transition">
                  <PlayCircle size={20} /> Watch the 2-minute tour
                </button>
                <button onClick={close} className="flex items-center gap-2 rounded-2xl px-5 py-3.5 text-[15px] font-semibold border border-white/15 text-white/90 hover:bg-white/5 transition">
                  <MousePointerClick size={18} /> Let me try it myself
                </button>
                <div className="flex-1 min-w-[200px] text-right text-[12.5px] text-dim leading-snug">
                  {conn === 'live' ? <><span className="text-emerald-300">● Live</span>: a real browser and a real small AI model on this machine.</> : <>You are watching recordings of real runs.<br />Nothing here is mocked up.</>}
                </div>
              </div>
            </motion.div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function openIntro() { localStorage.removeItem('jev-intro'); location.reload() }
