import { BookOpen, Scale, Warehouse, PlayCircle, Info, Wind } from 'lucide-react'
import { api, useS, type Mode } from '../store'
import { startTour } from './Tour'

const MODES: { id: Mode; label: string; sub: string; color: string }[] = [
  { id: 'direct', label: 'JEV on its own', sub: 'The chore goes straight to JEV (small local model + memory). No big AI, no API cost, fully repeatable.', color: 'var(--color-copilot)' },
  { id: 'captain', label: 'Big AI + JEV', sub: 'A big AI model (e.g. gpt-oss-120b) gets the task and hands the chore to JEV in one call.', color: 'var(--color-captain)' },
  { id: 'baseline', label: 'Big AI alone', sub: 'For comparison: the same big AI with an ordinary browser tool, one call per click.', color: '#94a3b8' },
]

export default function TopBar() {
  const { mode, set, health, provider, skills, flights, lens, panel, conn, busy, turbulence, tour } = useS()
  const providers = health?.providers || {}
  const capReady = providers[provider]?.ready
  const nSkills = skills.length
  
  return (
    <header className="flex items-center gap-3 px-4 h-14 shrink-0 overflow-x-auto scroll-thin">
      <div className="flex items-center gap-2.5 mr-1">
        <div className="size-8 rounded-xl grid place-items-center bg-gradient-to-br from-amber-300 via-indigo-400 to-cyan-300 text-[#0b0e1c] font-black text-[15px] shadow-[0_0_24px_rgba(129,140,248,.45)]">J</div>
        <div className="leading-tight">
          <div className="font-display font-bold text-[16px] text-white whitespace-nowrap">JEV</div>
          <div className="text-[11.5px] text-dim whitespace-nowrap hidden xl:block">AI agents that learn browser chores</div>
        </div>
      </div>

      <span className="text-[12px] text-dim whitespace-nowrap hidden 2xl:inline ml-2">Who does the work?</span>
      <div className="flex items-center rounded-xl bg-black/30 border border-white/5 p-0.5" title="Who does the next chore?">
        {MODES.map(m => {
          const needsKey = m.id !== 'direct' && !capReady
          return (
            <button key={m.id} title={m.sub + (needsKey ? `  (needs ${provider === 'groq' ? 'GROQ_API_KEY' : 'GEMINI_API_KEY'} on the cockpit server)` : '')}
              disabled={busy || (conn === 'live' && needsKey)} onClick={() => set({ mode: m.id })}
              className={`whitespace-nowrap px-3 py-1.5 rounded-lg text-[12.5px] font-semibold transition flex items-center gap-1.5 disabled:opacity-35 ${mode === m.id ? 'bg-white/10 text-white' : 'text-dim hover:text-white'}`}>
              <i className="size-1.5 rounded-full" style={{ background: m.color }} />{m.label}
            </button>
          )
        })}
      </div>
      {mode !== 'direct' && (
        <select value={provider} onChange={e => set({ provider: e.target.value })}
          className="rounded-lg bg-black/30 border border-white/10 text-[12px] px-2 py-1 outline-none">
          {Object.entries(providers).map(([k, p]: any) => <option key={k} value={k} disabled={!p.ready}>{p.label}{p.ready ? '' : ` (${p.note || 'unavailable'})`}</option>)}
        </select>
      )}

      <div className="flex items-center gap-3 ml-2 text-[11px]">
        <Light ok={conn === 'live'} label={conn === 'live' ? 'Live' : conn === 'offline' ? 'Recordings' : 'Connecting'} />
        {conn === 'live' && <Light ok={!!health?.copilot} label={health?.copilot ? 'Small AI ready' : 'Small AI offline'} />}
      </div>

      <div className="flex-1" />

      {conn === 'live' && (
        <button title="Turbulence: change the test page from outside (cookie banner or renamed buttons) to see JEV adapt"
          onClick={async () => { const next = turbulence ? null : 'banner'; await api('api/turbulence', { kind: next }); set({ turbulence: next }) }}
          className={`whitespace-nowrap flex items-center gap-1 rounded-lg px-2 py-1 text-[11.5px] border transition ${turbulence ? 'border-sky-300/50 bg-sky-300/15 text-sky-200' : 'border-white/5 text-dim hover:text-white'}`}>
          <Wind size={13} /> <span className={turbulence ? '' : 'hidden 2xl:inline'}>{turbulence ? 'Turbulence on' : 'Turbulence'}</span>
        </button>
      )}
      <button onClick={() => startTour()} disabled={busy && !tour.active}
        className="whitespace-nowrap flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-[13px] font-bold text-[#1b1200] bg-gradient-to-r from-amber-300 to-amber-400 shadow-[0_0_24px_rgba(251,191,36,.35)] hover:brightness-110 disabled:opacity-40">
        <PlayCircle size={16} /> 2-minute tour
      </button>
      <IconBtn active={panel === 'hangar'} onClick={() => set({ panel: panel === 'hangar' ? null : 'hangar' })} icon={<Warehouse size={14} />} label="Memory" compact badge={nSkills ? String(nSkills) : undefined} />
      <IconBtn active={panel === 'logbook'} onClick={() => set({ panel: panel === 'logbook' ? null : 'logbook' })} icon={<BookOpen size={14} />} label="Past runs" compact badge={flights.length ? String(flights.length) : undefined} />
      <IconBtn active={lens} onClick={() => set({ lens: !lens, panel: !lens ? 'score' : (panel === 'score' ? null : panel) })} icon={<Scale size={14} />} label="For judges" />
      <IconBtn active={panel === 'about'} onClick={() => set({ panel: panel === 'about' ? null : 'about' })} icon={<Info size={14} />} label="" />
    </header>
  )
}

function Light({ ok, label }: { ok: boolean; label: string }) {
  return <span title={label} className="flex items-center gap-1.5 text-dim whitespace-nowrap"><i className={`size-2 rounded-full ${ok ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-white/20'}`} /><span className="hidden xl:inline">{label}</span></span>
}

function IconBtn({ icon, label, active, onClick, badge, compact }: { icon: React.ReactNode; label: string; active?: boolean; onClick: () => void; badge?: string; compact?: boolean }) {
  return (
    <button title={label || 'About'} onClick={onClick} className={`whitespace-nowrap relative flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-[12px] font-semibold border transition ${active ? 'bg-white/10 border-white/20 text-white' : 'border-white/5 text-dim hover:text-white hover:bg-white/5'}`}>
      {icon}<span className={compact ? 'hidden xl:inline' : ''}>{label}</span>
      {badge && <span className="num rounded-full bg-amber-300 text-[#1b1200] text-[9.5px] px-1.5 font-bold">{badge}</span>}
    </button>
  )
}
