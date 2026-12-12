import { useState } from 'react'
import { motion } from 'framer-motion'
import { Play, Sparkles, Shield } from 'lucide-react'
import { openReplay, runMission, useS } from '../store'
import { Btn, Panel } from '../ui'

export function skillTemplate(tpl: string) {
  return tpl.replace(/"\{(\d+)\}"/g, '{$1}').toLowerCase().trim()
}

export function knownPaths(skills: any[], app: any, tpl: string) {
  const want = skillTemplate(tpl)
  // JEV keys skills by host:port/path with a trailing index.html dropped (".../sites/shop"), so compare that way
  const norm = (u: string) => u.replace(/\/index\.html$/, '').replace(/\/$/, '')
  const s = skills.find(k => k.template === want && norm(k.page).endsWith('/' + norm(app.page)))
  return s ? s.paths.length : 0
}

export default function Missions() {
  const { missions, app, mission, values, set, skills, busy, conn, guardOn, mode, flights } = useS()
  const [free, setFree] = useState('')
  const [check, setCheck] = useState('')
  const [checkKind, setCheckKind] = useState<'text' | 'url'>('text')
  const [tab, setTab] = useState<'presets' | 'free'>('presets')
  if (!missions) return <Panel title="Missions"><div className="p-4 text-dim text-sm">Loading…</div></Panel>
  const A = missions.apps.find((a: any) => a.id === app) || missions.apps[0]
  const M = A.missions.find((m: any) => m.id === mission) || A.missions[0]
  const vals: string[] = values[M.id] || M.values
  const parts = M.tpl.split(/(\{\d+\})/)
  const known = knownPaths(skills, A, M.tpl)
  const guard = guardOn[M.id] ?? !!M.guard
  const offline = conn !== 'live'

  const setVal = (i: number, v: string) => set(s => ({ values: { ...s.values, [M.id]: vals.map((x, j) => j === i ? v : x) } }))
  const recorded = offline ? flights.find((f: any) => f.curated && f.mission === M.id) : null
  const go = () => recorded ? openReplay(recorded) : runMission({ mission: M.id, values: vals, guard })

  return (
    <Panel title={<>🎯 Missions</>} lens="Practical utility: real chores (forms, messages, admin tables, shopping), not puzzles"
      right={<div className="flex rounded-lg bg-black/30 p-0.5 text-[11px]">
        {(['presets', 'free'] as const).map(t => <button key={t} onClick={() => setTab(t)} className={`px-2 py-0.5 rounded-md ${tab === t ? 'bg-white/10 text-white' : 'text-dim'}`}>{t === 'presets' ? 'Presets' : 'Free prompt'}</button>)}
      </div>}
      bodyClass="overflow-y-auto scroll-thin px-3 pb-3 flex flex-col gap-3">
      {/* apps */}
      {[false, true].map(isDemo => {
        const group = missions.apps.filter((a: any) => !!a.demo === isDemo)
        if (!group.length) return null
        return (
          <div key={String(isDemo)} className="space-y-1">
            {isDemo && <div className="text-[10.5px] text-dim flex items-center gap-1.5"><span className="text-emerald-300/90 font-semibold">Realistic demo apps</span>· scored by each app's saved state</div>}
            <div className="grid grid-cols-3 gap-1.5">
              {group.map((a: any) => (
                <button key={a.id} onClick={() => set({ app: a.id, mission: a.missions[0].id })} title={a.blurb}
                  className={`rounded-xl px-2 py-2 text-left transition border ${a.id === A.id ? 'bg-indigo-400/15 border-indigo-300/40' : isDemo ? 'bg-emerald-400/[0.03] border-emerald-300/10 hover:bg-emerald-400/[0.07]' : 'bg-white/[0.02] border-white/5 hover:bg-white/[0.05]'}`}>
                  <div className="text-[17px] leading-none">{a.icon}</div>
                  <div className="text-[11.5px] font-medium mt-1 truncate">{a.name}</div>
                </button>
              ))}
            </div>
          </div>
        )
      })}

      {tab === 'presets' ? (
        <>
          <div className="text-[11.5px] text-dim leading-snug -mt-1">{A.blurb}</div>
          <div className={A.demo ? 'space-y-1 max-h-[210px] overflow-y-auto scroll-thin pr-1' : 'space-y-1.5'}>
            {A.missions.map((m: any) => {
              const k = knownPaths(skills, A, m.tpl)
              return (
                <button key={m.id} onClick={() => set({ mission: m.id })}
                  className={`w-full text-left rounded-xl px-3 ${A.demo ? 'py-1.5' : 'py-2'} border transition ${m.id === M.id ? 'bg-white/[0.06] border-white/15' : 'border-white/5 hover:bg-white/[0.03]'}`}>
                  <div className="flex items-center gap-2 text-[12.5px] font-semibold">
                    <span className="flex-1 min-w-0 truncate" title={m.tpl}>{m.read && <span title="Read task: the answer must end up on the page">📖 </span>}{m.title}</span>
                    {m.guard && <Shield size={12} className="text-rose-300" />}
                    {k > 0 ? <span className="text-[10px] text-amber-300 font-bold">⚡ {k} path{k > 1 ? 's' : ''}</span> : <span className="text-[10px] text-cyan-300/80 font-bold">🧠 new</span>}
                  </div>
                </button>
              )
            })}
          </div>

          {/* the chore, with editable values */}
          <motion.div layout className="rounded-2xl border border-indigo-300/20 bg-gradient-to-b from-indigo-400/[0.08] to-transparent p-3">
            <div className="label mb-2">{vals.length ? 'The chore · edit the values' : 'The chore'}</div>
            <div className="text-[13.5px] leading-[2.1] text-white">
              {parts.map((p: string, i: number) => {
                const m = p.match(/^\{(\d+)\}$/)
                if (!m) return <span key={i}>{vals.length ? p.replace(/"/g, '') : p}</span>
                const idx = +m[1]
                const sugg: string[] = (M.suggest && M.suggest[idx]) || []
                return (
                  <span key={i} className="inline-block align-middle">
                    <input list={`s-${M.id}-${idx}`} value={vals[idx] ?? ''} onChange={e => setVal(idx, e.target.value)}
                      style={{ width: `calc(${Math.max(3, (vals[idx] || '').length)}ch + 30px)` }}
                      className="num text-[12.5px] rounded-md bg-amber-300/10 border border-amber-300/40 text-amber-100 px-1.5 py-0.5 outline-none focus:border-amber-300 focus:bg-amber-300/15 transition" />
                    {sugg.length > 0 && <datalist id={`s-${M.id}-${idx}`}>{sugg.map(s => <option key={s} value={s} />)}</datalist>}
                  </span>
                )
              })}
            </div>
            {M.hint && <div className="mt-2 text-[11.5px] text-dim leading-snug">💡 {M.hint}</div>}
            <div className="mt-3 flex items-center gap-2">
              <label className={`flex items-center gap-1.5 text-[11.5px] cursor-pointer select-none ${guard ? 'text-rose-300' : 'text-dim'}`} title="Hold send/delete/pay clicks until a human approves">
                <input type="checkbox" checked={guard} onChange={e => set(s => ({ guardOn: { ...s.guardOn, [M.id]: e.target.checked } }))} className="accent-rose-400" />
                🛡 Guard
              </label>
              <div className="flex-1 text-right text-[11px]">
                {known ? <span className="text-amber-300">⚡ Autopilot expected</span> : <span className="text-cyan-300">🧠 Co-pilot will plan</span>}
              </div>
            </div>
            <Btn kind={known && mode === 'direct' ? 'auto' : 'primary'} onClick={go} disabled={busy || (offline && !recorded)} className="w-full mt-2.5 py-2 text-[13.5px]"
              title={offline ? 'The live cockpit needs the local GPU: this replays a recording of a real run' : ''}>
              <Play size={14} fill="currentColor" /> {busy ? 'Flying…' : offline ? (recorded ? `Replay a recorded flight (“${(recorded.values || []).join('”, “')}”)` : 'Not recorded yet') : 'Fly this mission'}
            </Btn>
            {offline && <div className="text-[10.5px] text-dim mt-1.5 text-center">Recorded version: values are fixed to what was flown.</div>}
          </motion.div>
        </>
      ) : (
        <div className="rounded-2xl border border-cyan-300/20 bg-gradient-to-b from-cyan-400/[0.06] to-transparent p-3 space-y-2">
          <div className="label">Ask anything on {A.icon} {A.name}</div>
          <textarea value={free} onChange={e => setFree(e.target.value)} rows={4}
            placeholder={`e.g. ${A.try?.[0]?.task || 'Send the message "Ship it" to "Dan Wu"'}\nTip: put values in "quotes" so JEV can learn them as a reusable skill.`}
            className="w-full rounded-xl bg-black/30 border border-white/10 p-2.5 text-[13px] outline-none focus:border-cyan-300/50 resize-none" />
          <div className="space-y-1 text-[11.5px]">
            <div className="flex items-center gap-1.5">
              <span className="text-emerald-300/90 whitespace-nowrap">✓ Success check</span><span className="text-dim">(optional)</span>
              <select value={checkKind} onChange={e => setCheckKind(e.target.value as any)} className="ml-auto rounded-md bg-black/30 border border-white/10 px-1 py-0.5 outline-none">
                <option value="text">page shows</option><option value="url">URL contains</option>
              </select>
            </div>
            <input value={check} onChange={e => setCheck(e.target.value)} placeholder={checkKind === 'text' ? 'e.g. Added' : 'e.g. #a141'}
              className="w-full rounded-md bg-black/30 border border-white/10 px-2 py-1 outline-none focus:border-emerald-300/50" />
          </div>
          {!!A.try?.length && (
            <div className="space-y-1">
              <div className="text-[10.5px] text-dim">Try one (each was tested on the live stack):</div>
              {A.try.map((t: any) => (
                <button key={t.task} onClick={() => { setFree(t.task); const k = t.expect?.url ? 'url' : 'text'; setCheckKind(k); setCheck(t.expect?.[k] || '') }}
                  className="block w-full text-left rounded-lg border border-white/5 bg-white/[0.03] hover:bg-white/[0.07] px-2 py-1 text-[11.5px] text-white/85 leading-snug">{t.task}</button>
              ))}
            </div>
          )}
          <div className="text-[10.5px] text-dim leading-snug">The live 4B co-pilot plans this from scratch. A success check tells JEV when it is done; without one it stops when the model says so.</div>
          <Btn kind="primary" className="w-full py-2" disabled={busy || offline || !free.trim()} onClick={() => runMission({ task: free.trim(), app: A.id, ...(check.trim() ? { expect: { [checkKind]: check.trim() } } : {}) })}>
            <Sparkles size={14} /> {busy ? 'Flying…' : 'Fly it'}
          </Btn>
        </div>
      )}
    </Panel>
  )
}
