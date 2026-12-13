import { AnimatePresence, motion } from 'framer-motion'
import { PlayCircle, ArrowRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { deepLinkId, useS } from '../store'
import { startTour } from './Tour'
import { IDEA, IdeaDot, type Idea } from '../icons'

// The first thing a judge sees: what JEV is, in one line, a 4-step picture, three numbers, one button.

const FLOW: { idea: Idea; t: string; alt?: { idea: Idea; t: string } }[] = [
  { idea: 'ask', t: 'You ask for a chore' },
  { idea: 'bigai', t: 'Cloud AI hands it to JEV' },
  { idea: 'smallai', t: 'Local AI learns it', alt: { idea: 'memory', t: 'Next time: instant' } },
  { idea: 'check', t: 'Result is checked' },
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
    // bench.json is generated from result files by curate.py, not typed by hand
    fetch('bench.json').then(r => r.json()).then(b => {
      const t: Tile[] = b.tiles || []
      const find = (re: RegExp) => t.find(x => re.test(x.label))
      const out: Tile[] = []
      const tok = find(/prompt tokens/); if (tok) out.push({ value: tok.value, label: 'AI tokens' })
      const auto = find(/autopilot/); if (auto) out.push({ value: auto.value, label: 'to repeat a chore' })
      const done = find(/chores done by the 4B/); if (done) out.push({ value: done.value, label: 'test chores done' })
      setStats(out)
    }).catch(() => {})
  }, [])
  useEffect(() => { if (!open) return; const id = setInterval(() => setSecond(x => !x), 2400); return () => clearInterval(id) }, [open])
  const close = () => { localStorage.setItem('jev-intro', '1'); setOpen(false) }

  return (
    <AnimatePresence>
      {open && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          className="absolute inset-0 z-[60] bg-[#f5f6f8] overflow-y-auto scroll-thin">
          <div className="min-h-full grid place-items-center p-6">
            <motion.div initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 220, damping: 26 }}
              className="max-w-[900px] w-full text-center">
              <div className="inline-flex items-center gap-2 mb-6">
                <div className="size-9 rounded-xl grid place-items-center bg-indigo-600 text-white font-black text-[17px] font-display">J</div>
                <span className="font-display font-bold text-slate-900 text-[19px]">JEV</span>
              </div>

              <h1 className="font-display text-[46px] max-[700px]:text-[32px] font-bold text-slate-900 leading-[1.08] tracking-tight">
                Teach an AI a browser chore once.<br />
                <span className="text-indigo-600">Next time it’s instant.</span>
              </h1>
              <p className="text-[17px] text-slate-500 mt-4">Faster, cheaper web automation for AI agents.</p>

              {/* how it works */}
              <div className="mt-10 flex items-start justify-center gap-2 max-[800px]:flex-wrap">
                {FLOW.map((f, i) => {
                  const s = f.alt && second ? f.alt : f
                  return (
                    <div key={i} className="flex items-start gap-2">
                      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .15 + i * .1 }}
                        className="w-[170px] flex flex-col items-center">
                        <AnimatePresence mode="wait">
                          <motion.div key={s.t} initial={{ opacity: 0, scale: .9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: .9 }} transition={{ duration: .25 }}
                            className="flex flex-col items-center">
                            <IdeaDot idea={s.idea} size={64} strong={s.idea === 'memory'} />
                            <div className="text-[14.5px] font-semibold mt-3" style={{ color: s.idea === 'ask' ? '#0f172a' : IDEA[s.idea].c }}>{s.t}</div>
                          </motion.div>
                        </AnimatePresence>
                      </motion.div>
                      {i < FLOW.length - 1 && <ArrowRight size={20} className="text-slate-300 mt-[22px] max-[800px]:hidden" />}
                    </div>
                  )
                })}
              </div>

              {stats.length > 0 && (
                <div className="mt-10 inline-flex divide-x divide-slate-200 rounded-2xl bg-white border border-slate-200 shadow-sm max-[700px]:flex-col max-[700px]:divide-x-0">
                  {stats.map((s, i) => (
                    <motion.div key={s.label} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: .6 + i * .1 }} className="px-8 py-4">
                      <div className="font-display text-[30px] font-bold text-slate-900 leading-none tabular-nums">{s.value}</div>
                      <div className="text-[13px] text-slate-500 mt-1.5">{s.label}</div>
                    </motion.div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-center gap-3 mt-10">
                <button onClick={() => { close(); startTour() }}
                  className="flex items-center gap-2 rounded-xl px-6 py-3.5 text-[16px] font-semibold text-white bg-indigo-600 hover:bg-indigo-700 shadow-sm transition">
                  <PlayCircle size={20} /> Take the 2-minute tour
                </button>
                <button onClick={close} className="rounded-xl px-5 py-3.5 text-[15px] font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 transition">
                  Try it myself
                </button>
              </div>
              <div className="text-[12.5px] text-slate-400 mt-5">
                {conn === 'live' ? 'Live: a real browser and a real AI model on this machine.' : 'Recordings of real runs.'}
              </div>
            </motion.div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function openIntro() { localStorage.removeItem('jev-intro'); location.reload() }
