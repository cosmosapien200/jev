import { useState } from 'react'
import { motion } from 'framer-motion'
import { Play, Sparkles, Shield, Zap, Cpu, Info, Pencil } from 'lucide-react'
import { AppIcon } from '../icons'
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
  const publicLive = useS(s => s.publicLive)
  const FREE_MAX = publicLive ? 200 : 2000
  if (!missions) return <Panel title="Pick a chore"><div className="p-4 text-dim text-sm">Loading…</div></Panel>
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
    <Panel step={1} title="Pick a chore" accent="#4f46e5"
      lens="Practical utility: real chores (forms, messages, admin tables, shopping), not puzzles"
      bodyClass="overflow-y-auto scroll-thin px-3 pb-3 flex flex-col gap-3">
      <div className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-[12.5px] font-semibold">
        {(['presets', 'free'] as const).map(t => <button key={t} onClick={() => setTab(t)} className={`py-1.5 rounded-lg transition ${tab === t ? 'bg-white text-slate-900 shadow-sm' : 'text-dim hover:text-slate-900'}`}>{t === 'presets' ? 'Examples' : 'Your own'}</button>)}
      </div>
      {/* apps */}
      {[false, true].map(isDemo => {
        const group = missions.apps.filter((a: any) => !!a.demo === isDemo)
        if (!group.length) return null
        return (
          <div key={String(isDemo)} className="space-y-1">
            <div className="text-[11.5px] font-semibold text-dim pt-0.5" title={isDemo ? "Realistic apps: each result is checked against the app's own saved data" : 'Short test pages'}>{isDemo ? 'Realistic apps' : 'Test pages'}</div>
            <div className="grid grid-cols-3 gap-1.5">
              {group.map((a: any) => (
                <button key={a.id} onClick={() => set({ app: a.id, mission: a.missions[0].id })} title={a.blurb}
                  className={`rounded-xl px-1.5 py-2.5 flex flex-col items-center text-center transition border ${a.id === A.id ? 'bg-indigo-50 border-indigo-300 text-indigo-700' : 'bg-white border-slate-200 text-slate-600 hover:border-slate-300 hover:text-slate-900'}`}>
                  <AppIcon id={a.id} size={20} />
                  <div className="text-[11.5px] font-medium mt-1.5 leading-tight line-clamp-1">{a.name}</div>
                </button>
              ))}
            </div>
          </div>
        )
      })}

      {tab === 'presets' ? (
        <>
          <div className={A.demo ? 'space-y-1 max-h-[210px] overflow-y-auto scroll-thin pr-1' : 'space-y-1.5'}>
            {A.missions.map((m: any) => {
              const k = knownPaths(skills, A, m.tpl)
              return (
                <button key={m.id} onClick={() => set({ mission: m.id })}
                  className={`w-full text-left rounded-xl px-3 ${A.demo ? 'py-1.5' : 'py-2'} border transition ${m.id === M.id ? 'bg-slate-50 border-slate-300' : 'border-slate-200 hover:bg-slate-50'}`}>
                  <div className="flex items-center gap-2 text-[13px] font-medium">
                    <span className="flex-1 min-w-0 truncate" title={m.tpl}>{m.title}</span>
                    {m.guard && <Shield size={12} className="text-rose-700" />}
                    {k > 0 ? <span title="JEV remembers this one: it will be instant"><Zap size={13} className="text-amber-500" fill="currentColor" /></span> : null}
                  </div>
                </button>
              )
            })}
          </div>

          {/* the chore, with editable values */}
          <motion.div layout className="sticky bottom-0 z-10 rounded-2xl border border-indigo-200 p-3 shadow-[0_-14px_30px_-6px_rgba(15,23,42,.10)]" style={{ background: '#ffffff' }}>
            <div className="label mb-1 flex items-center gap-1.5">Your request {M.hint && <span title={M.hint} className="text-slate-400 hover:text-slate-700 cursor-help"><Info size={13} /></span>}
              <span className="flex-1" />
              <button onClick={() => { setFree(M.tpl.replace(/\{(\d+)\}/g, (_: string, i: string) => vals[+i] ?? '')); setCheck(''); setTab('free') }}
                title="Write the chore in your own words" className="normal-case tracking-normal flex items-center gap-1 text-[11.5px] font-semibold text-indigo-600 hover:text-indigo-800">
                <Pencil size={12} /> Type my own</button>
            </div>
            <div className="text-[13.5px] leading-[2.1] text-slate-900">
              {parts.map((p: string, i: number) => {
                const m = p.match(/^\{(\d+)\}$/)
                if (!m) return <span key={i}>{vals.length ? p.replace(/"/g, '') : p}</span>
                const idx = +m[1]
                const sugg: string[] = (M.suggest && M.suggest[idx]) || []
                return (
                  <span key={i} className="inline-block align-middle">
                    <input list={`s-${M.id}-${idx}`} value={vals[idx] ?? ''} onChange={e => setVal(idx, e.target.value)}
                      style={{ width: `calc(${Math.max(3, (vals[idx] || '').length)}ch + 30px)` }}
                      title="You can change this" className="text-[13px] font-semibold rounded-md bg-indigo-50 border border-indigo-200 text-indigo-700 px-1.5 py-0.5 outline-none focus:border-indigo-400 transition" />
                    {sugg.length > 0 && <datalist id={`s-${M.id}-${idx}`}>{sugg.map(s => <option key={s} value={s} />)}</datalist>}
                  </span>
                )
              })}
            </div>
            <div className="mt-2.5 flex items-center gap-2 text-[12px]">
              <label className={`flex items-center gap-1.5 cursor-pointer select-none ${guard ? 'text-rose-600' : 'text-dim'}`} title="Send, delete and pay clicks wait for your approval">
                <input type="checkbox" checked={guard} onChange={e => set(s => ({ guardOn: { ...s.guardOn, [M.id]: e.target.checked } }))} className="accent-rose-500" />
                Ask me first
              </label>
              <span className="flex-1" />
              {known ? <span className="flex items-center gap-1 text-amber-600 font-semibold" title="JEV has done this before: it replays the saved steps, no AI"><Zap size={13} fill="currentColor" /> Instant, from memory</span>
                : <span className="flex items-center gap-1 text-cyan-700 font-semibold" title="First time: the local AI works out the clicks, then JEV saves them"><Cpu size={13} /> New: JEV will learn it</span>}
            </div>
            <Btn kind={known && mode === 'direct' ? 'auto' : 'primary'} onClick={go} disabled={busy || (offline && !recorded)} className="w-full mt-2.5 py-2 text-[13.5px]"
              title={offline ? 'The live cockpit needs the local GPU: this replays a recording of a real run' : ''}>
              <Play size={14} fill="currentColor" /> {busy ? 'Working…' : offline ? (recorded ? 'Watch the recorded run' : 'Not recorded yet') : 'Run it'}
            </Btn>
          </motion.div>
        </>
      ) : (
        <div className="rounded-2xl border border-indigo-200 bg-white p-3 space-y-2">
          <div className="label text-slate-700 flex items-center gap-1.5">Your own request on {A.name}
            <span className="flex-1" />
            <button onClick={() => setTab('presets')} className="normal-case tracking-normal text-[11.5px] font-semibold text-indigo-600 hover:text-indigo-800">← Examples</button>
          </div>
          <textarea value={free} onChange={e => setFree(e.target.value.slice(0, FREE_MAX))} rows={4} maxLength={FREE_MAX} autoFocus
            placeholder={`e.g. ${A.try?.[0]?.task || 'Send the message "Ship it" to "Dan Wu"'}\nTip: put values in "quotes" so JEV can learn them as a reusable skill.`}
            className="w-full rounded-xl bg-slate-100 border border-slate-200 p-2.5 text-[13px] outline-none focus:border-cyan-300 resize-none" />
          <div className="space-y-1 text-[11.5px]">
            <div className="flex items-center gap-1.5">
              <span className="text-emerald-700 whitespace-nowrap">✓ Success check</span><span className="text-dim">(optional)</span>
              <select value={checkKind} onChange={e => setCheckKind(e.target.value as any)} className="ml-auto rounded-md bg-slate-100 border border-slate-200 px-1 py-0.5 outline-none">
                <option value="text">page shows</option><option value="url">URL contains</option>
              </select>
            </div>
            <input value={check} onChange={e => setCheck(e.target.value)} placeholder={checkKind === 'text' ? 'e.g. Added' : 'e.g. #a141'}
              className="w-full rounded-md bg-slate-100 border border-slate-200 px-2 py-1 outline-none focus:border-emerald-300" />
          </div>
          {!!A.try?.length && (
            <div className="space-y-1">
              <div className="text-[10.5px] text-dim">Try one (each was tested on the live stack):</div>
              {A.try.map((t: any) => (
                <button key={t.task} onClick={() => { setFree(t.task); const k = t.expect?.url ? 'url' : 'text'; setCheckKind(k); setCheck(t.expect?.[k] || '') }}
                  className="block w-full text-left rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 px-2 py-1 text-[11.5px] text-slate-900 leading-snug">{t.task}</button>
              ))}
            </div>
          )}
          <div className="text-[10.5px] text-dim leading-snug">{offline ? 'Typing your own needs the live demo (the team PC). Here you can watch recorded runs.' :
            'New wording is worked out by the local AI, then remembered. A success check tells JEV when it is done.'}{publicLive && ` Up to ${FREE_MAX} characters, on this test app only.`}</div>
          <Btn kind="primary" className="w-full py-2" disabled={busy || offline || !free.trim()} onClick={() => runMission({ task: free.trim(), app: A.id, ...(check.trim() ? { expect: { [checkKind]: check.trim() } } : {}) })}>
            <Sparkles size={14} /> {busy ? 'Working…' : 'Run it'}
          </Btn>
        </div>
      )}
    </Panel>
  )
}
