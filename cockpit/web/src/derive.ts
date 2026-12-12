// Everything the cockpit shows about a flight is derived from its event list, by one pure
// function. Live mode appends events; replay mode feeds the events up to the scrubber position.
// So a recorded flight looks exactly like the live one did.

export type Ev = { type: string; t?: number; ts: number; [k: string]: any }

export type Step = {
  op: string; role?: string; name?: string; value?: string
  state: 'pending' | 'running' | 'ok' | 'failed' | 'skipped' | 'notrun'
  error?: string
}
export type Plan = {
  seq: number; t: number; pending: boolean; ms?: number; promptTokens?: number; outputTokens?: number
  messages?: { role: string; content: string }[]; raw?: string; actions: { op: string; id?: string; value?: string }[]
  status?: string; steps: Step[]; ok?: boolean
}
export type McpCall = { tool: string; args: any; by: string; server: string; t: number; result?: string; ms?: number; chars?: number }
export type CaptainTurn = { turn: number; t: number; content: string; toolCalls: { name: string; args: string }[]; promptTokens: number; completionTokens: number; ms: number; inputTail?: string }
export type SkillChange = { kind: 'learned' | 'branched' | 'win' | 'fail' | 'dropped'; template: string; app: string; path: number; branch_at?: number; steps?: number }
export type Lane = 'captain' | 'copilot' | 'autopilot' | 'tool' | 'guard'
export type Seg = { lane: Lane; t0: number; t1: number | null; label: string }

export type FlightView = {
  meta: any | null
  t: number
  phase: 'idle' | 'boarding' | 'flying' | 'guard' | 'landed'
  predicted: 'autopilot' | 'copilot' | null
  route: string | null
  autopilot: { path: number; steps: Step[]; failedAt: number | null; failNote?: string } | null
  plans: Plan[]
  freeSteps: Step[]
  setup: { calls: number; steps: number } | null
  mcp: McpCall[]
  captain: CaptainTurn[]
  captainTask?: string
  captainFinal?: string
  captainWait?: string
  verify: { ok: boolean; why: string; expect?: any } | null
  guard: { text: string; held: string[]; category?: string; decided?: boolean; approved?: boolean } | null
  skillChanges: SkillChange[]
  metrics: any | null
  error: string | null
  ring: { box: number[]; vw: number; vh: number; label: string; key: number } | null
  url: string
  segs: Seg[]
  domCount: number
  narrator: { icon: string; text: string; tone: Lane | 'ok' | 'idle' | 'error' }
}

const VERB: Record<string, string> = { click: 'click', fill: 'type', press: 'press', select: 'select', check: 'check', uncheck: 'uncheck' }

function stepFromDom(e: Ev): Step {
  return { op: VERB[e.kind] || e.kind, role: e.role, name: e.name, value: e.value, state: 'ok' }
}

function sameTarget(a: any, b: any) {
  const n = (s?: string) => (s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
  return n(a.name) && n(a.name) === n(b.name)
}

export function derive(events: Ev[], now?: number): FlightView {
  const v: FlightView = {
    meta: null, t: 0, phase: 'idle', predicted: null, route: null, autopilot: null, plans: [], freeSteps: [], setup: null, mcp: [],
    captain: [], verify: null, guard: null, skillChanges: [], metrics: null, error: null, ring: null, url: '', segs: [],
    domCount: 0, narrator: { icon: '🛫', text: 'Pick a mission. JEV flies it in the browser while you watch every step.', tone: 'idle' },
  }
  let lastDom: Ev | null = null
  let prevDom: Ev | null = null
  let inTask = false
  let inSetup = false
  const open = (lane: Lane, t: number, label: string) => v.segs.push({ lane, t0: t, t1: null, label })
  const close = (lane: Lane, t: number) => { for (let i = v.segs.length - 1; i >= 0; i--) if (v.segs[i].lane === lane && v.segs[i].t1 == null) { v.segs[i].t1 = t; break } }
  const say = (icon: string, text: string, tone: FlightView['narrator']['tone']) => { v.narrator = { icon, text, tone } }

  for (const e of events) {
    const t = e.t ?? 0
    v.t = Math.max(v.t, t)
    switch (e.type) {
      case 'mission_start':
        v.meta = e; v.phase = 'boarding'
        say('🛫', e.mode === 'direct' ? 'Sending the chore to JEV over MCP…' : e.mode === 'captain' ? `The captain (${e.captain}) is reading the task…` : `The captain (${e.captain}) is flying alone, one browser tool call per click…`, e.mode === 'direct' ? 'tool' : 'captain')
        break
      case 'nav': v.url = e.url; break
      case 'captain_task': v.captainTask = e.text; open('captain', t, 'thinking'); break
      case 'captain_wait': v.captainWait = `${e.why}; retrying in ${Math.round(e.seconds)} s`; say('⏳', `Frontier API busy (${e.why}). Retrying…`, 'captain'); break
      case 'captain_msg': {
        close('captain', t)
        v.captainWait = undefined
        v.captain.push({ turn: e.turn, t, content: e.content, toolCalls: e.tool_calls || [], promptTokens: e.prompt_tokens, completionTokens: e.completion_tokens, ms: e.ms, inputTail: e.input_tail })
        const tc = (e.tool_calls || [])[0]
        if (tc) say('🧑‍✈️', `Captain → ${tc.name}${tc.name === 'jev_task' ? ': delegating the whole chore in one call' : ''}`, 'captain')
        break
      }
      case 'captain_final': v.captainFinal = e.text; break
      case 'mcp_call': {
        if (e.by === 'setup') {  // demo apps: fresh state + set-up steps before the pilot starts (not part of the flight)
          inSetup = true
          v.setup = v.setup || { calls: 0, steps: 0 }
          v.setup.calls++
          if (e.tool === 'jev_act') v.setup.steps += (e.args?.actions || []).length
          say('🧰', e.tool === 'jev_act' ? 'Setting the scene (e.g. items in the cart), not part of the chore…' : 'Resetting the app to a fresh state…', 'tool')
          break
        }
        v.mcp.push({ tool: e.tool, args: e.args, by: e.by, server: e.server, t })
        v.phase = 'flying'
        open('tool', t, e.tool)
        if (e.tool === 'jev_task' || e.tool === 'jev_confirm') inTask = true
        if (e.tool === 'jev_open') say('🌐', 'Opening the page…', 'tool')
        break
      }
      case 'mcp_result': {
        if (inSetup) { inSetup = false; break }
        const c = [...v.mcp].reverse().find(m => m.tool === e.tool && m.result === undefined)
        if (c) { c.result = e.text; c.ms = e.ms; c.chars = e.chars }
        close('tool', t)
        if (e.tool === 'jev_task' || e.tool === 'jev_confirm') { inTask = false; close('autopilot', t); close('copilot', t) }
        if (v.meta && v.meta.mode !== 'direct') open('captain', t, 'thinking')
        break
      }
      case 'route_predict': {
        v.predicted = e.route
        if (e.route === 'autopilot' && e.paths?.length) {
          v.autopilot = { path: 1, steps: e.paths[0].map((s: any) => ({ op: VERB[s.op] || s.op, role: s.role, name: s.name, value: s.value, state: 'pending' as const })), failedAt: null }
          open('autopilot', t, 'replay')
          say('⚡', `Autopilot: JEV has flown this route before. Replaying ${e.paths[0].length} remembered steps, no model needed.`, 'autopilot')
        } else {
          say('🧠', 'New route. The 4B co-pilot plans from a compact snapshot of the page.', 'copilot')
        }
        break
      }
      case 'llm_start': {
        close('autopilot', t)
        // the co-pilot only gets called when the remembered path did not finish: show the break now
        const ap = v.autopilot
        if (ap && ap.failedAt == null && !v.plans.length) {
          const k = ap.steps.findIndex(s => s.state !== 'ok')
          if (k >= 0) {
            ap.failedAt = k
            ap.steps = ap.steps.map((s, i) => i === k ? { ...s, state: 'failed', error: 'not found on this page' } : i > k ? { ...s, state: 'notrun' } : s)
            open('copilot', t, 'call #1')
            v.plans.push({ seq: e.seq, t, pending: true, actions: [], steps: [] })
            say('⚠️', `Autopilot path broke at step ${k + 1} (“${ap.steps[k].name}” is not on this page). The co-pilot takes over with the history.`, 'autopilot')
            break
          }
        }
        open('copilot', t, `call #${v.plans.length + 1}`)
        v.plans.push({ seq: e.seq, t, pending: true, actions: [], steps: [] })
        say('🧠', `Co-pilot thinking… (call #${v.plans.length})`, 'copilot')
        break
      }
      case 'llm_call': {
        let p = v.plans.find(p => p.seq === e.seq && p.pending)
        if (!p) { p = { seq: e.seq, t, pending: true, actions: [], steps: [] }; v.plans.push(p) }
        p.pending = false; p.ms = e.ms; p.promptTokens = e.prompt_tokens; p.outputTokens = e.output_tokens
        p.messages = e.messages; p.raw = e.raw; p.ok = e.ok
        try { const j = JSON.parse(e.raw); p.actions = j.actions || []; p.status = j.status } catch { /* raw text */ }
        close('copilot', t)
        if (p.actions.length) say('🧠', `Co-pilot planned ${p.actions.length} step${p.actions.length > 1 ? 's' : ''} in one call (${(e.ms / 1000).toFixed(1)} s). Executing…`, 'copilot')
        break
      }
      case 'dom_action': {
        if (inSetup) break
        // a press on a button also fires its click: count it once
        if (prevDom && prevDom.kind === 'press' && e.kind === 'click' && sameTarget(prevDom, e) && t - (prevDom.t ?? 0) < 80) { prevDom = e; break }
        // typing is reported per input event: merge into one "type" step
        const st = stepFromDom(e)
        lastDom = e; prevDom = e; v.domCount++
        v.ring = { box: e.box, vw: e.vw, vh: e.vh, label: `${st.op}${st.name ? ' · ' + st.name : ''}`, key: v.domCount }
        if (!inTask && !v.meta) break
        const ap = v.autopilot
        if (ap && !v.plans.length && ap.failedAt == null) {
          const i = ap.steps.findIndex(s => s.state === 'pending')
          if (i >= 0) {
            ap.steps[i].state = 'ok'
            const nxt = ap.steps[i + 1]
            if (nxt && nxt.state === 'pending') nxt.state = 'running'
          }
          break
        }
        const bucket = v.plans.length ? v.plans[v.plans.length - 1].steps : v.freeSteps
        const last = bucket[bucket.length - 1]
        if (last && st.op === 'type' && last.op === 'type' && sameTarget(last, st)) last.value = st.value
        else bucket.push(st)
        break
      }
      case 'receipt': {
        v.route = e.route
        const ap = (e.steps || []).filter((s: any) => s.source === 'autopilot')
        if (v.autopilot || ap.length) {
          const stepsAp = ap.filter((s: any) => s.kind === 'step')
          const failedIdx = stepsAp.findIndex((s: any) => s.status === 'failed')
          const base = v.autopilot?.steps || []
          const merged: Step[] = (base.length ? base : stepsAp.map((s: any) => ({ op: VERB[s.op] || s.op, role: s.role, name: s.name, value: s.value, state: 'pending' as const })))
            .map((s: Step, i: number) => {
              const r = stepsAp[i]
              if (!r) return { ...s, state: failedIdx >= 0 && i > failedIdx ? 'notrun' : (e.used_cache ? 'ok' : (failedIdx >= 0 ? 'notrun' : s.state)) }
              return { ...s, name: r.name || s.name, value: r.value || s.value, state: r.status === 'failed' ? 'failed' : r.status === 'skipped' ? 'skipped' : 'ok', error: r.error }
            })
          const fn = ap.find((s: any) => s.kind === 'replay_failed')
          v.autopilot = { path: stepsAp[0]?.path || 1, steps: merged, failedAt: failedIdx >= 0 ? failedIdx : (fn ? 0 : null), failNote: fn?.text }
          if (failedIdx >= 0 || fn) {
            const bad = merged[failedIdx >= 0 ? failedIdx : 0]
            if (!v.plans.length) say('⚠️', `Autopilot path broke at step ${(failedIdx >= 0 ? failedIdx : 0) + 1} (${bad?.name || 'element'} not found).`, 'autopilot')
          }
        }
        if (e.status === 'needs_confirmation') v.phase = 'guard'
        break
      }
      case 'receipt_act': {
        v.route = 'direct'
        break
      }
      case 'guard':
        v.guard = { text: e.text, held: e.held || [], category: e.category || '' }; v.phase = 'guard'
        open('guard', t, 'waiting for human')
        say('🛡', 'Held: an irreversible click needs a human. Approve or deny.', 'guard')
        break
      case 'guard_decision':
        if (v.guard) { v.guard.decided = true; v.guard.approved = e.approved }
        close('guard', t)
        v.phase = 'flying'
        say(e.approved ? '✅' : '⛔', e.approved ? 'Approved by the human. JEV finishes the chore.' : 'Denied. The irreversible step was not run.', 'guard')
        break
      case 'verify':
        v.verify = { ok: e.ok, why: e.why, expect: e.expect }
        if (e.ok) say('✓', `Verified on the page${e.expect?.text ? `: "${e.expect.text}" is showing` : ''}. No model was asked to judge.`, 'ok')
        break
      case 'skill_change':
        v.skillChanges.push(e as any)
        if (e.kind === 'learned') say('💾', 'Learned: saved as a skill. Next time this chore needs no model at all.', 'autopilot')
        if (e.kind === 'branched') say('⎇', `New branch saved: the skill now knows another route (it splits at step ${(e.branch_at ?? 0) + 1}).`, 'autopilot')
        break
      case 'error': v.error = e.text; say('⚠️', e.text, 'error'); break
      case 'mission_end': {
        v.metrics = e.api_wait_ms != null ? e : { ...e, api_wait_ms: events.filter((x: any) => x.type === 'captain_wait' && (x.t ?? 0) <= (e.t ?? 0)).reduce((a: number, x: any) => a + (x.seconds || 0) * 1000, 0) }; v.phase = 'landed'; v.route = v.route || e.route
        for (const s of v.segs) if (s.t1 == null) s.t1 = t
        const secs = (e.wall_ms / 1000).toFixed(1)
        if (e.status === 'done') {
          const how = e.route === 'autopilot' ? 'autopilot, 0 model calls' : `${e.local_calls} co-pilot call${e.local_calls === 1 ? '' : 's'}`
          const learned = v.skillChanges.find(c => c.kind === 'learned' || c.kind === 'branched')
          say('🛬', `Landed in ${secs} s · ${how}${e.frontier_calls ? ` · ${e.frontier_calls} frontier calls` : ''}${learned ? ' · new skill saved' : ''}.`, 'ok')
        } else say('⚠️', `Mission ended: ${e.reason || e.status}`, 'error')
        break
      }
    }
  }
  if (v.autopilot && v.phase === 'flying' && !v.plans.length && v.autopilot.failedAt == null) {
    const r = v.autopilot.steps.find(s => s.state === 'pending')
    if (r && !v.autopilot.steps.some(s => s.state === 'running')) r.state = 'running'
  }
  if (now != null && v.phase !== 'landed') for (const s of v.segs) if (s.t1 == null) s.t1 = null
  if (lastDom && v.ring && v.t - (lastDom.t ?? 0) > 1600) v.ring = null
  return v
}
