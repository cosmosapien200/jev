import { create } from 'zustand'
import type { Ev } from './derive'

export type Mode = 'direct' | 'captain' | 'baseline'
export type Frame = { jpeg: string; w: number; h: number; t?: number }
export type FlightIndexItem = { id: string; title: string; task: string; mode: Mode; app?: string; status: string; route: string; ms: number; local_calls: number; frontier_tokens?: number; recorded: string; tour_step?: number; curated?: boolean; dir?: string; mission?: string; values?: string[] }

type Replay = { id: string; meta: FlightIndexItem; events: Ev[]; frames: Frame[]; duration: number; cursor: number; playing: boolean; speed: number }
type Tour = { active: boolean; step: number; waiting: boolean; countdown: number | null; paused: boolean; startedAt?: number }

type S = {
  conn: 'connecting' | 'live' | 'offline'
  publicLive: boolean  // connected to the owner's PC through the tunnel: examples only, no free prompts
  missions: any | null
  skills: any[]
  ghosts: Record<string, any>
  health: any | null
  busy: boolean
  live: Ev[]
  frame: Frame | null
  landed: any[]
  toasts: { id: number; text: string; tone: string }[]
  view: 'live' | 'replay'
  replay: Replay | null
  flights: FlightIndexItem[]
  mode: Mode
  provider: string
  app: string
  mission: string
  values: Record<string, string[]>
  guardOn: Record<string, boolean>
  panel: null | 'hangar' | 'logbook' | 'score' | 'about'
  inspect: null | { kind: 'plan' | 'captain' | 'mcp'; index: number }
  lens: boolean
  tech: boolean
  tour: Tour
  turbulence: string | null
  lastUrl: string
  set: (p: Partial<S> | ((s: S) => Partial<S>)) => void
  toast: (text: string, tone?: string) => void
}

let toastId = 0
export const useS = create<S>((set, get) => ({
  conn: 'connecting', publicLive: false, missions: null, skills: [], ghosts: {}, health: null, busy: false,
  live: [], frame: null, landed: [], toasts: [],
  view: 'live', replay: null, flights: [],
  mode: 'direct', provider: 'groq', app: 'messenger', mission: 'msg_listed', values: {}, guardOn: {},
  panel: null, inspect: null, lens: false, tech: localStorage.getItem('jev-tech') === '1',
  tour: { active: false, step: 0, waiting: false, countdown: null, paused: false },
  turbulence: null,
  lastUrl: '',
  set: (p) => set(typeof p === 'function' ? (p as any)(get()) : p),
  toast: (text, tone = 'idle') => {
    const id = ++toastId
    set(s => ({ toasts: [...s.toasts.slice(-3), { id, text, tone }] }))
    setTimeout(() => set(s => ({ toasts: s.toasts.filter(t => t.id !== id) })), 4200)
  },
}))

// ---------------------------------------------------------------------------- live connection
let ws: WebSocket | null = null
// keep the captain dropdown on a provider that can fly right now (keys present, daily quota not spent)
export function pickProvider(health: any) {
  const pv = health?.providers || {}
  const S = useS.getState()
  if (!pv[S.provider]?.ready) {
    const first = ['groq', 'groq20', 'gemini', 'gemma', 'local'].find(k => pv[k]?.ready)
    if (first && first !== S.provider) {
      S.set({ provider: first })
      if (S.mode !== 'direct' && S.provider && pv[S.provider]) S.toast(`Captain switched to ${pv[first].label}: ${pv[S.provider].label} ${pv[S.provider].note || 'is unavailable'}`, 'idle')
    }
  }
}

export async function refreshHealth() {
  try {
    const h = await (await fetch('api/health')).json()
    useS.getState().set({ health: h })
    pickProvider(h)
  } catch { /* offline */ }
}

export function connect() {
  const S = useS.getState()
  const url = new URL('ws', location.href)
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  let opened = false
  try { ws = new WebSocket(url) } catch { goOffline(); return }
  const timer = setTimeout(() => { if (!opened) { ws?.close(); goOffline() } }, 2500)
  ws.onopen = () => { opened = true; clearTimeout(timer) }
  ws.onmessage = (m) => onEvent(JSON.parse(m.data))
  ws.onclose = () => {
    clearTimeout(timer)
    if (opened) { useS.getState().set({ conn: 'connecting' }); setTimeout(connect, 1500) }
    else goOffline()
  }
  void S
}

function goOffline() {
  const S = useS.getState()
  if (S.conn === 'live') return
  S.set({ conn: 'offline' })
  loadCurated()
}

export async function loadCurated() {
  try {
    const [m, idx, ghosts, skills] = await Promise.all([
      fetch('flights/curated/missions.json').then(r => r.json()),
      fetch('flights/curated/index.json').then(r => r.json()),
      fetch('flights/curated/ghosts.json').then(r => r.json()).catch(() => ({})),
      fetch('flights/curated/skills.json').then(r => r.json()).catch(() => []),
    ])
    useS.getState().set({ missions: m, ghosts, skills, flights: idx.map((f: any) => ({ ...f, curated: true })) })
    openDeepLink()
  } catch { /* nothing recorded yet */ }
}

// ?flight=<id> opens that recorded flight once the flight list is known (links from the receipt's 🔗 button)
let deepLinkDone = false
export const deepLinkId = new URLSearchParams(location.search).get('flight')
function openDeepLink() {
  if (deepLinkDone || !deepLinkId) return
  const S = useS.getState()
  const f = S.flights.find(x => x.id === deepLinkId)
  deepLinkDone = true
  if (!f) { S.toast('That flight link is not in this logbook (recordings on the public site are a curated set).', 'error'); return }
  openReplay(f)
}

export function flightLink(id: string) {
  const u = new URL(location.href)
  u.search = ''
  u.hash = ''
  u.searchParams.set('flight', id)
  return u.toString()
}

export function downloadFlightJson() {
  const S = useS.getState()
  const events = S.view === 'replay' && S.replay ? S.replay.events : S.live
  const id = (events.find((e: any) => e.flight) as any)?.flight || 'flight'
  const blob = new Blob([events.map(e => JSON.stringify(e)).join('\n') + '\n'], { type: 'application/x-ndjson' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${id}.receipt.jsonl`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

function onEvent(ev: Ev) {
  const S = useS.getState()
  switch (ev.type) {
    case 'hello':
      S.set({ lastUrl: ev.url || '', conn: 'live', publicLive: !!ev.public, missions: ev.missions, skills: ev.skills, ghosts: ev.ghosts, health: ev.health, busy: ev.busy })
      pickProvider(ev.health)
      refreshFlights()
      return
    case 'frame':
      S.set({ frame: { jpeg: ev.jpeg, w: ev.w, h: ev.h } })
      return
    case 'nav':
      S.set({ lastUrl: ev.url })
      break
    case 'skills':
      S.set({ skills: ev.skills })
      break
    case 'system':
      return
    case 'turbulence':
      S.set({ turbulence: ev.kind })
      return
  }
  if (ev.type === 'mission_start') {
    S.set({ live: [ev], busy: true, view: S.tour.active || S.view === 'live' ? 'live' : S.view })
    return
  }
  if (ev.flight || ev.type === 'dom_action' || ev.type === 'nav') {
    if (S.live.length && S.live[0].flight === ev.flight || ev.type === 'dom_action' || ev.type === 'nav') S.set(s => ({ live: [...s.live, ev] }))
  }
  if (ev.type === 'mission_end') {
    S.set(s => ({ busy: false, landed: [...s.landed, { ...ev, meta: s.live[0] }] }))
    fetch('api/state').then(r => r.json()).then(h => { S.set({ ghosts: h.ghosts, health: h.health }); pickProvider(h.health) }).catch(() => {})
    refreshFlights()
  }
  if (ev.type === 'error' && !ev.flight) S.toast(ev.text, 'error')
}

export async function refreshFlights() {
  try {
    const live = await fetch('flights/index.json').then(r => r.ok ? r.json() : [])
    let curated: any[] = []
    try { curated = await fetch('flights/curated/index.json').then(r => r.ok ? r.json() : []) } catch { /* none */ }
    useS.getState().set({ flights: [...curated.map(f => ({ ...f, curated: true })), ...live] })
    openDeepLink()
  } catch { /* offline */ }
}

// ---------------------------------------------------------------------------- actions
export async function api(path: string, body: any) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch { /* not json */ }
    throw new Error(msg)
  }
  return r.json()
}

export async function runMission(body: any) {
  const S = useS.getState()
  if (S.conn !== 'live') { S.toast('This is the recorded version: pick a flight in the logbook to replay it.', 'idle'); return false }
  try {
    S.set({ view: 'live', replay: null })
    await api('api/run', { mode: S.mode, provider: S.provider, ...body })
    return true
  } catch (e: any) { S.toast(e.message, 'error'); refreshHealth(); return false }
}

// ---------------------------------------------------------------------------- replay
export async function openReplay(f: FlightIndexItem, autoplay = true) {
  const S = useS.getState()
  const path = f.curated ? `flights/curated/${f.id}.jsonl` : `flights/${f.id}.jsonl`
  const text = await fetch(path).then(r => r.text())
  const all: Ev[] = text.split('\n').filter(Boolean).map(l => JSON.parse(l))
  const frames: Frame[] = []
  const events: Ev[] = []
  for (const e of all) {
    if (e.type === 'frame') frames.push({ jpeg: e.jpeg, w: e.w, h: e.h, t: e.t ?? 0 })
    else events.push(e)
  }
  const duration = Math.max(0, ...all.map(e => e.t ?? 0)) + 400
  S.set({ view: 'replay', replay: { id: f.id, meta: f, events, frames, duration, cursor: 0, playing: autoplay, speed: 1 }, panel: null })
  // show the recording's own request in panel 1, so the left side matches what is playing
  const start: any = events.find(e => e.type === 'mission_start')
  const app = start?.mission && S.missions?.apps.find((a: any) => a.missions.some((m: any) => m.id === start.mission))
  if (app) S.set(s => ({ app: app.id, mission: start.mission, values: Array.isArray(start.values) ? { ...s.values, [start.mission]: start.values } : s.values }))
}

let raf = 0
let lastT = 0
function tick(ts: number) {
  const S = useS.getState()
  const r = S.replay
  if (r && r.playing && S.view === 'replay') {
    const dt = lastT ? ts - lastT : 0
    const cursor = Math.min(r.duration, r.cursor + dt * r.speed)
    S.set({ replay: { ...r, cursor, playing: cursor < r.duration } })
  }
  lastT = ts
  raf = requestAnimationFrame(tick)
}
export function startClock() { if (!raf) raf = requestAnimationFrame(tick) }

export function frameAt(frames: Frame[], t: number): Frame | null {
  let lo = 0, hi = frames.length - 1, best = -1
  while (lo <= hi) { const mid = (lo + hi) >> 1; if ((frames[mid].t ?? 0) <= t) { best = mid; lo = mid + 1 } else hi = mid - 1 }
  return best >= 0 ? frames[best] : frames[0] || null
}
