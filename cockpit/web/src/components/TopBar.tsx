import { useEffect, useState } from 'react'
import { BookOpen, Scale, Warehouse, PlayCircle, Info, Wind, Radio } from 'lucide-react'
import { api, useS, type Mode } from '../store'
import { startTour } from './Tour'

const MODES: { id: Mode; label: string; sub: string; color: string }[] = [
  { id: 'direct', label: 'JEV alone', sub: 'The chore goes straight to JEV (local AI + memory). No cloud AI, no API cost.', color: 'var(--color-copilot)' },
  { id: 'captain', label: 'Cloud AI + JEV', sub: 'A cloud AI model (e.g. gpt-oss-120b) gets the task and hands the chore to JEV in one call.', color: 'var(--color-captain)' },
  { id: 'baseline', label: 'Cloud AI alone', sub: 'For comparison: the same cloud AI with an ordinary browser tool, one call per click.', color: '#94a3b8' },
]

// On the public replay site: live.json (written by scripts/go_live.sh) names the tunnel to the team's PC.
// When that PC answers, offer the live demo.
function useOnAir(offline: boolean) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!offline) return
    let stop = false
    const check = async () => {
      try {
        const j = await fetch('live.json', { cache: 'no-store' }).then(r => r.json())
        if (!j?.url) { setUrl(null); return }
        const ok = await fetch(j.url.replace(/\/$/, '') + '/api/health', { signal: AbortSignal.timeout(5000) }).then(r => r.ok)
        if (!stop) setUrl(ok ? j.url : null)
      } catch { if (!stop) setUrl(null) }
    }
    check()
    const t = setInterval(check, 30000)
    return () => { stop = true; clearInterval(t) }
  }, [offline])
  return url
}

export default function TopBar() {
  const { mode, set, health, provider, skills, flights, lens, panel, conn, busy, turbulence, tour } = useS()
  const onAir = useOnAir(conn === 'offline')
  const publicLive = useS(s => s.publicLive)
  const providers = health?.providers || {}
  const capReady = providers[provider]?.ready
  const nSkills = skills.length
  
  return (
    <header className="flex items-center gap-3 px-4 h-14 shrink-0 overflow-x-auto scroll-thin">
      <div className="flex items-center gap-2.5 mr-1">
        <div className="size-8 rounded-xl grid place-items-center bg-indigo-600 text-white font-black text-[15px] font-display">J</div>
        <div className="leading-tight">
          <div className="font-display font-bold text-[16px] text-slate-900 whitespace-nowrap">JEV</div>
        </div>
      </div>

      <div className="flex items-center rounded-xl bg-slate-100 border border-slate-200 p-0.5" title="Who does the next chore?">
        {MODES.map(m => {
          const needsKey = m.id !== 'direct' && !capReady
          return (
            <button key={m.id} title={m.sub + (needsKey ? `  (needs ${provider === 'groq' ? 'GROQ_API_KEY' : 'GEMINI_API_KEY'} on the cockpit server)` : '')}
              disabled={busy || (conn === 'live' && needsKey)} onClick={() => set({ mode: m.id })}
              className={`whitespace-nowrap px-3 py-1.5 rounded-lg text-[12.5px] font-semibold transition flex items-center gap-1.5 disabled:opacity-35 ${mode === m.id ? 'bg-white text-slate-900 shadow-sm' : 'text-dim hover:text-slate-900'}`}>
              <i className="size-1.5 rounded-full" style={{ background: m.color }} />{m.label}
            </button>
          )
        })}
      </div>
      {mode !== 'direct' && (
        <select value={provider} onChange={e => set({ provider: e.target.value })}
          className="rounded-lg bg-slate-100 border border-slate-200 text-[12px] px-2 py-1 outline-none">
          {Object.entries(providers).map(([k, p]: any) => <option key={k} value={k} disabled={!p.ready}>{p.label}{p.ready ? '' : ` (${p.note || 'unavailable'})`}</option>)}
        </select>
      )}

      <div className="flex items-center gap-3 ml-2 text-[11px]">
        <Light ok={conn === 'live'} label={conn === 'live' ? 'Live' : conn === 'offline' ? 'Recordings' : 'Connecting'} />
        {conn === 'live' && <Light ok={!!health?.copilot} label={health?.copilot ? 'Local AI ready' : 'Local AI offline'} />}
        {onAir && <a href={onAir} className="flex items-center gap-1.5 rounded-full bg-emerald-600 text-white font-semibold px-3 py-1 shadow-sm hover:bg-emerald-700 transition"
          title="The team's PC is online: run chores for real on the local AI">
          <Radio size={13} className="animate-pulse" /> On air now · try it live</a>}
      </div>

      <div className="flex-1" />

      {conn === 'live' && !publicLive && (
        <button title="Turbulence: change the test page from outside (cookie banner or renamed buttons) to see JEV adapt"
          onClick={async () => { const next = turbulence ? null : 'banner'; await api('api/turbulence', { kind: next }); set({ turbulence: next }) }}
          className={`whitespace-nowrap flex items-center gap-1 rounded-lg px-2 py-1 text-[11.5px] border transition ${turbulence ? 'border-sky-300 bg-sky-50 text-sky-700' : 'border-slate-200 text-dim hover:text-slate-900'}`}>
          <Wind size={13} />{turbulence ? ' Page changed' : ''}
        </button>
      )}
      <button onClick={() => startTour()} disabled={busy && !tour.active}
        className="whitespace-nowrap flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-[13px] font-bold text-white bg-indigo-600 hover:bg-indigo-700 shadow-sm disabled:opacity-40">
        <PlayCircle size={16} /> Take the tour
      </button>
      <IconBtn active={panel === 'hangar'} onClick={() => set({ panel: panel === 'hangar' ? null : 'hangar' })} icon={<Warehouse size={14} />} label="Memory" compact badge={nSkills ? String(nSkills) : undefined} />
      <IconBtn active={panel === 'logbook'} onClick={() => set({ panel: panel === 'logbook' ? null : 'logbook' })} icon={<BookOpen size={14} />} label="Past runs" compact badge={flights.length ? String(flights.length) : undefined} />
      <IconBtn active={lens} onClick={() => set({ lens: !lens, panel: !lens ? 'score' : (panel === 'score' ? null : panel) })} icon={<Scale size={14} />} label="For judges" compact />
      <IconBtn active={panel === 'about'} onClick={() => set({ panel: panel === 'about' ? null : 'about' })} icon={<Info size={14} />} label="" />
    </header>
  )
}

function Light({ ok, label }: { ok: boolean; label: string }) {
  return <span title={label} className="flex items-center gap-1.5 text-dim whitespace-nowrap"><i className={`size-2 rounded-full ${ok ? 'bg-emerald-400 ' : 'bg-slate-300'}`} /></span>
}

function IconBtn({ icon, label, active, onClick, badge, compact }: { icon: React.ReactNode; label: string; active?: boolean; onClick: () => void; badge?: string; compact?: boolean }) {
  return (
    <button title={label || 'About'} onClick={onClick} className={`whitespace-nowrap relative flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-[12px] font-semibold border transition ${active ? 'bg-slate-100 border-slate-300 text-slate-900' : 'border-slate-200 text-dim hover:text-slate-900 hover:bg-slate-50'}`}>
      {icon}<span className={compact ? 'hidden xl:inline' : ''}>{label}</span>
      {badge && <span className="num rounded-full bg-amber-300 text-[#1b1200] text-[9.5px] px-1.5 font-bold">{badge}</span>}
    </button>
  )
}
