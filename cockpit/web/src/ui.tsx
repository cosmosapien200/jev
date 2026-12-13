import { useMemo, type ReactNode } from 'react'
import { motion } from 'framer-motion'
import { derive, type FlightView } from './derive'
import { frameAt, useS } from './store'

export const ROLE = {
  captain: { color: 'var(--color-captain)', label: 'Captain', icon: '🧑‍✈️', hint: 'Frontier model: understands the request, talks to the human' },
  copilot: { color: 'var(--color-copilot)', label: 'Co-pilot', icon: '🧠', hint: 'Qwen3.5-4B inside the JEV MCP server: plans clicks from a compact page snapshot' },
  autopilot: { color: 'var(--color-auto)', label: 'Autopilot', icon: '⚡', hint: 'Skill cache: replays a remembered route with zero inference' },
  tool: { color: '#94a3b8', label: 'MCP', icon: '🔌', hint: 'A Model Context Protocol tool call' },
  guard: { color: 'var(--color-guard)', label: 'Guard', icon: '🛡', hint: 'Irreversible actions wait for a human' },
  ok: { color: 'var(--color-ok)', label: 'Verified', icon: '✓', hint: 'Checked on the page, deterministically' },
} as const

export function useFlight(): { v: FlightView; frame: ReturnType<typeof frameAt>; replay: boolean } {
  const view = useS(s => s.view)
  const live = useS(s => s.live)
  const replay = useS(s => s.replay)
  const liveFrame = useS(s => s.frame)
  const cursorBucket = replay ? Math.floor(replay.cursor / 50) : 0
  const v = useMemo(() => {
    if (view === 'replay' && replay) return derive(replay.events.filter(e => (e.t ?? 0) <= replay.cursor))
    return derive(live)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, live, replay?.id, cursorBucket])
  const frame = view === 'replay' && replay ? frameAt(replay.frames, replay.cursor) : liveFrame
  return { v, frame, replay: view === 'replay' }
}

export function Panel({ title, right, children, className = '', lens, bodyClass = '', step, sub, accent = '#a5b4fc' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; lens?: string; bodyClass?: string; step?: number; sub?: ReactNode; accent?: string }) {
  return (
    <section className={`glass rounded-2xl flex flex-col min-h-0 relative ${className}`}>
      {lens && <LensTag text={lens} />}
      {title && (
        <header className="flex items-start justify-between gap-2 px-4 pt-3.5 pb-2.5 shrink-0">
          <div className="flex items-start gap-2.5 min-w-0">
            {step != null && <span className="step-badge mt-0.5 shrink-0" style={{ background: accent }}>{step}</span>}
            <div className="min-w-0">
              <div className="font-display text-[16px] font-semibold text-white leading-tight flex items-center gap-2">{title}</div>
              {sub && <div className="text-[12px] text-dim leading-snug mt-0.5">{sub}</div>}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">{right}</div>
        </header>
      )}
      <div className={`min-h-0 flex-1 ${bodyClass}`}>{children}</div>
    </section>
  )
}

const LENS_COLORS: Record<string, string> = {
  'Technical execution': '#60a5fa', 'Practical utility': '#34d399', 'Innovation': '#f472b6', 'Presentation': '#fbbf24', 'Human + AI trust': '#fb7185',
}
export function LensTag({ text }: { text: string }) {
  const on = useS(s => s.lens)
  if (!on) return null
  const [k, ...rest] = text.split(':')
  const c = LENS_COLORS[k] || '#a5b4fc'
  return (
    <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }}
      className="absolute -top-2.5 right-3 z-30 rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold shadow-lg max-w-[80%] truncate"
      style={{ background: c, color: '#0b0e1c' }} title={text}>
      ⚖ {k}{rest.length ? <span className="font-normal opacity-80">: {rest.join(':')}</span> : null}
    </motion.div>
  )
}

export function Chip({ role, children, solid, className = '' }: { role: keyof typeof ROLE; children?: ReactNode; solid?: boolean; className?: string }) {
  const r = ROLE[role]
  return (
    <span title={r.hint} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${className}`}
      style={solid ? { background: r.color, color: '#0b0e1c' } : { color: r.color, background: `color-mix(in oklab, ${r.color} 14%, transparent)`, border: `1px solid color-mix(in oklab, ${r.color} 35%, transparent)` }}>
      <span>{r.icon}</span>{children ?? r.label}
    </span>
  )
}

export function Btn({ children, onClick, kind = 'ghost', disabled, title, className = '' }: { children: ReactNode; onClick?: () => void; kind?: 'ghost' | 'primary' | 'danger' | 'ok' | 'auto'; disabled?: boolean; title?: string; className?: string }) {
  const k = {
    ghost: 'bg-white/[0.04] hover:bg-white/[0.08] border border-white/10 text-[var(--color-text)]',
    primary: 'bg-gradient-to-b from-indigo-400 to-indigo-600 text-white shadow-[0_6px_24px_rgba(99,102,241,.35)] hover:brightness-110',
    danger: 'bg-gradient-to-b from-rose-400 to-rose-600 text-white hover:brightness-110',
    ok: 'bg-gradient-to-b from-emerald-400 to-emerald-600 text-[#04140d] hover:brightness-110',
    auto: 'bg-gradient-to-b from-amber-300 to-amber-500 text-[#1b1200] hover:brightness-110',
  }[kind]
  return <button title={title} disabled={disabled} onClick={onClick}
    className={`inline-flex items-center justify-center gap-1.5 rounded-xl px-3 py-1.5 text-[12.5px] font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed ${k} ${className}`}>{children}</button>
}

export function JsonCode({ text }: { text: string }) {
  let pretty = text
  try { pretty = JSON.stringify(JSON.parse(text), null, 2) } catch { /* not JSON */ }
  const html = pretty
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/("(?:[^"\\]|\\.)*")(\s*:)/g, '<span class="tok-k">$1</span>$2')
    .replace(/:\s*("(?:[^"\\]|\\.)*")/g, ': <span class="tok-s">$1</span>')
    .replace(/:\s*(-?\d+(?:\.\d+)?|true|false|null)/g, ': <span class="tok-n">$1</span>')
  return <pre className="code" dangerouslySetInnerHTML={{ __html: html }} />
}

export function fmtMs(ms?: number | null) {
  if (ms == null) return '–'
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`
}
export function fmtNum(n?: number | null) {
  if (n == null) return '–'
  return n >= 10000 ? `${(n / 1000).toFixed(1)}k` : n.toLocaleString()
}
