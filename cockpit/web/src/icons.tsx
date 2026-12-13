import {
  MessageCircle, Users, MessagesSquare, ClipboardList, ShoppingCart, Settings, Plane, Receipt, Newspaper,
  Mail, ShoppingBasket, MessageSquare, Hotel, AppWindow,
  MessageSquareText, Sparkles, Cpu, Zap, CircleCheck, CircleX, ShieldCheck, ShieldX, BookmarkCheck, GitBranch,
  RotateCcw, TriangleAlert, Shuffle, Globe, Hand, type LucideIcon,
} from 'lucide-react'

// One simple line icon per idea, used everywhere in the default (Story) view.

const APP: Record<string, LucideIcon> = {
  messenger: MessageCircle, users: Users, chat: MessagesSquare, signup: ClipboardList, shop: ShoppingCart,
  settings: Settings, flights: Plane, wizard: Receipt, news: Newspaper,
  demo_mail: Mail, demo_shop: ShoppingBasket, demo_chat: MessageSquare, demo_travel: Hotel,
}
export function AppIcon({ id, size = 20, className = '' }: { id: string; size?: number; className?: string }) {
  const I = APP[id] || AppWindow
  return <I size={size} strokeWidth={1.75} className={className} />
}

export const IDEA = {
  ask: { I: MessageSquareText, c: '#4f46e5' },
  bigai: { I: Sparkles, c: 'var(--color-captain)' },
  smallai: { I: Cpu, c: 'var(--color-copilot)' },
  memory: { I: Zap, c: 'var(--color-auto)' },
  check: { I: CircleCheck, c: 'var(--color-ok)' },
  fail: { I: CircleX, c: '#e11d48' },
  guard: { I: ShieldCheck, c: 'var(--color-guard)' },
  refused: { I: ShieldX, c: '#64748b' },
  saved: { I: BookmarkCheck, c: 'var(--color-auto)' },
  branch: { I: GitBranch, c: 'var(--color-auto)' },
  reset: { I: RotateCcw, c: '#64748b' },
  changed: { I: Shuffle, c: '#ea580c' },
  error: { I: TriangleAlert, c: '#e11d48' },
  open: { I: Globe, c: '#64748b' },
  idle: { I: Hand, c: '#4f46e5' },
} as const
export type Idea = keyof typeof IDEA

/** A round icon badge: tinted circle, coloured line icon. */
export function IdeaDot({ idea, size = 32, live, strong }: { idea: Idea; size?: number; live?: boolean; strong?: boolean }) {
  const { I, c } = IDEA[idea]
  return (
    <span className={`relative z-10 shrink-0 grid place-items-center rounded-full ${live ? 'pulse-dot' : ''}`}
      style={{ width: size, height: size, background: strong ? c : `color-mix(in oklab, ${c} 12%, #ffffff)`, border: `1px solid color-mix(in oklab, ${c} 30%, transparent)` }}>
      <I size={Math.round(size * 0.5)} strokeWidth={2} style={{ color: strong ? '#fff' : c }} />
    </span>
  )
}
