const $ = (id) => document.getElementById(id);
let lastEvent = 0;
let polling = true;
let currentUrl = '';
let busy = false;
let lastShot = '';
let lastObservationAt = 0;
let lastShotVersion = 0;

function safe(text) { return String(text ?? '').replace(/[<>]/g, '').replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[email redacted]'); }
function addEvent(event) {
  if (event.event === 'browser.observe') {
    const now = Date.now();
    if (now - lastObservationAt < 1200) return;
    lastObservationAt = now;
  }
  const timeline = $('timeline');
  if ($('receipt').classList.contains('empty-receipt')) $('receipt').classList.remove('empty-receipt');
  $('receipt').classList.add('hidden');
  let title = event.event.replaceAll('.', ' '), detail = '', state = 'ok', icon = '✓';
  if (event.event === 'browser.observe') {
    title = 'Inspected the page'; detail = `${event.element_count || 0} interactive controls · ${safe(event.url)}`; icon = '⌕';
  } else if (event.event === 'browser.action') {
    const a = event.input || {}, out = event.output || {};
    const key = out.key || [];
    const isPrivate = Boolean(a.value && /message|password|secret|email/i.test(`${key[1] || ''} ${key[2] || ''}`));
    title = `${a.op || 'Action'} ${a.value && !isPrivate ? `“${safe(a.value)}”` : ''}`.trim();
    const target = key.length ? `${key[0]} “${safe(key[1])}”${key[2] ? ` · ${safe(key[2])}` : ''}` : (out.resolved || a.target || a.id || 'resolved control');
    detail = `${target} → ${out.ok ? 'completed' : safe(out.error || 'failed')}${isPrivate ? ' · entered content hidden in receipt' : ''}`;
    if (out.risky) detail += ' · consequential action';
    if (!out.ok) { state = 'bad'; icon = '!'; }
  } else if (event.event === 'model.call') {
    title = `Planner · ${safe(event.backend)} ${safe(event.model)}`;
    detail = `${event.input_tokens ?? '?'} input / ${event.output_tokens ?? '?'} output tokens · ${event.duration_ms ?? '?'} ms`;
    icon = 'AI';
  } else if (event.event.startsWith('skill_cache.')) {
    const action = event.event.split('.')[1];
    title = `Skill cache · ${action}`;
    detail = event.reason || `${event.matches ?? event.step_count ?? event.variant ?? ''} ${event.matches !== undefined ? 'matching workflows' : 'workflow detail'}`;
    icon = action === 'hit' || action === 'store' ? '↻' : '·';
  } else if (event.event === 'task.finish' || event.event === 'demo.run_finished') {
    const status = event.status || event.receipt?.status;
    title = status === 'done' ? 'Task complete · verified' : `Task ${status || 'finished'}`;
    detail = `${event.reason || event.receipt?.reason || ''}${event.input_tokens !== undefined ? ` · ${event.input_tokens} in / ${event.output_tokens} out tokens` : ''}`;
    if (status !== 'done' && status !== 'needs_confirmation') { state = 'bad'; icon = '!'; }
    if (status === 'needs_confirmation') { state = ''; icon = '…'; }
  } else if (event.event === 'task.start') {
    title = 'Task started'; detail = safe(event.task); icon = '▶';
  } else if (event.event === 'demo.page' || event.event === 'browser.navigate') {
    title = `Opened ${safe(event.title || event.output?.title || 'demo page')}`;
    detail = safe(event.url || event.output?.url); icon = '↗';
  } else if (event.event === 'demo.error' || event.event === 'model.error') {
    title = 'Execution error'; detail = safe(event.error); state = 'bad'; icon = '!';
  } else if (event.event === 'demo.approval_result') {
    title = event.status === 'done' ? 'Approval executed · verified' : `Approval result · ${event.status}`;
    detail = safe(event.reason || event.receipt?.reason); icon = '✓';
  } else if (event.event === 'demo.approval_rejected') {
    title = 'Action rejected'; detail = safe(event.reason); icon = '×';
  } else if (event.event === 'demo.ground_truth') {
    title = event.passed ? 'Ground truth · passed' : 'Ground truth · failed';
    detail = `${event.claim} · ${JSON.stringify(event.values)}`; icon = event.passed ? '✓' : '!';
    if (!event.passed) state = 'bad';
  } else {
    detail = Object.entries(event).filter(([key]) => !['id', 'event', 'run_id'].includes(key)).map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ');
  }
  const row = document.createElement('div');
  row.className = `event ${state}`;
  const mark = document.createElement('span'); mark.className = 'event-icon'; mark.textContent = icon;
  const copy = document.createElement('div'); copy.className = 'event-copy';
  const strong = document.createElement('strong'); strong.textContent = title;
  const desc = document.createElement('span'); desc.textContent = detail;
  copy.append(strong, desc); row.append(mark, copy); timeline.append(row);
  timeline.scrollTop = timeline.scrollHeight;
}

async function tick() {
  if (!polling) return;
  try {
    const state = await (await fetch(`/api/state?after=${lastEvent}&shot=${lastShotVersion}`, {cache:'no-store'})).json();
    $('model').textContent = state.model || 'local model';
    $('log-file').textContent = `JSONL · ${state.log_file || 'waiting for run'}`;
    for (const event of state.events || []) {
      addEvent(event); lastEvent = Math.max(lastEvent, event.id || 0);
      if (event.event === 'skill_cache.store' || event.event === 'skill_cache.ui') refreshSkills();
    }
    if (state.screenshot && state.screenshot !== lastShot) {
      const viewport = $('browser');
      let img = viewport.querySelector('img');
      if (!img) { viewport.replaceChildren(); img = document.createElement('img'); viewport.append(img); }
      img.src = `data:image/png;base64,${state.screenshot}`;
      lastShot = state.screenshot;
      lastShotVersion = state.screenshot_version || lastShotVersion;
      currentUrl = state.screenshot_url || currentUrl;
      $('page-url').textContent = currentUrl;
    }
    const pending = state.pending;
    $('approval').classList.toggle('hidden', !pending);
    if (pending) {
      const action = pending[0] || {};
      const evidence = action.target_evidence || {};
      const privateValue = action.value && /message|password|secret|email/i.test(`${evidence.name || ''} ${evidence.context || ''}`);
      $('approval-text').textContent = `${action.op || 'Action'} · ${evidence.role || ''} “${safe(evidence.name || action.target || action.id || '')}” ${evidence.context ? `· ${safe(evidence.context)}` : ''} ${action.value ? `· ${privateValue ? 'message content hidden' : safe(action.value)}` : ''}`;
    }
    const active = (state.runs || []).some(run => run.status === 'running');
    busy = active;
    $('run').disabled = active;
    $('run').querySelector('span').textContent = active ? 'JEV is working…' : 'Run task';
    if ((state.runs || []).length) {
      const latest = state.runs[state.runs.length - 1];
      if (latest.status && latest.status !== 'running') showResult(latest.status, latest.reason, latest.receipt_file);
    }
  } catch (_) { $('model').textContent = 'cockpit reconnecting'; }
  setTimeout(tick, 450);
}

function showResult(status, reason, receiptId) {
  const card = $('result'); card.classList.remove('hidden','failed');
  if (status !== 'done' && status !== 'needs_confirmation') card.classList.add('failed');
  card.replaceChildren();
  const title = document.createElement('b'); title.textContent = status === 'done' ? 'Verified complete' : status === 'needs_confirmation' ? 'Waiting for your approval' : `Run ${status}`;
  const desc = document.createElement('span'); desc.textContent = reason || '';
  card.append(title, desc);
  if (receiptId) { const link=document.createElement('a');link.href=`/api/receipt/${encodeURIComponent(receiptId)}`;link.textContent='Download redacted receipt ↘';link.className='receipt-download';card.append(link); }
}

$('page').addEventListener('change', () => {
  const choice = $('page').selectedOptions[0];
  if (choice.dataset.task) $('task').value = choice.dataset.task;
});
$('run').addEventListener('click', async () => {
  if (busy) return;
  const task = $('task').value.trim();
  if (!task) { $('task').focus(); return; }
  $('timeline').replaceChildren(); $('result').classList.add('hidden'); $('receipt').classList.add('hidden');
  try {
    const response = await fetch('/api/run', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({task,page:$('page').value})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || response.statusText);
    busy = true; $('run').disabled = true;
  } catch (error) { showResult('error', error.message); }
});
$('approve').addEventListener('click', async () => {
  $('approve').disabled = true;
  try {
    const response = await fetch('/api/approve', {method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || response.statusText);
    showResult(data.status, data.reason, data.receipt_file);
  } catch (error) { showResult('error', error.message); }
  finally { $('approve').disabled = false; }
});
$('reject').addEventListener('click', async () => {
  $('reject').disabled = true;
  try {
    const response = await fetch('/api/reject', {method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || response.statusText);
    showResult(data.status, data.reason, data.receipt_file);
  } catch (error) { showResult('error', error.message); }
  finally { $('reject').disabled = false; }
});
$('clear').addEventListener('click', async () => {
  $('timeline').replaceChildren(); $('result').classList.add('hidden'); $('receipt').classList.remove('hidden'); $('receipt').classList.add('empty-receipt');
  try { const state=await (await fetch(`/api/state?after=0&shot=${lastShotVersion}`)).json(); lastEvent=Math.max(lastEvent,...(state.events||[]).map(e=>e.id||0)); } catch (_) {}
});
$('open-page').addEventListener('click', () => { if (currentUrl) window.open(currentUrl, '_blank', 'noopener'); });
$('refresh-skills').addEventListener('click', refreshSkills);
async function refreshSkills() {
  try {
    const data = await (await fetch('/api/skills', {cache:'no-store'})).json();
    const root = $('skills'); root.replaceChildren();
    if (!data.skills?.length) { root.textContent = 'No saved skills yet. Complete a verified task to teach JEV a reusable workflow.'; root.className='muted'; return; }
    root.className='';
    data.skills.slice(0,5).forEach(skill => {
      const wrap = document.createElement('div');
      const row = document.createElement('div'); row.className='skill-row';
      const label = document.createElement('span'); label.title=skill.key; label.textContent=`${skill.name} · ${skill.variants} path(s) · ${skill.enabled ? 'enabled' : 'paused'}`;
      row.append(label);
      const controls = document.createElement('div'); controls.className='skill-actions';
      const action = (text, fn) => { const button=document.createElement('button');button.textContent=text;button.addEventListener('click',fn);controls.append(button); };
      action('Inspect',()=>{
        let detail=wrap.querySelector('.skill-detail');
        if(detail){detail.remove();return;}
        detail=document.createElement('pre');detail.className='skill-detail';
        detail.textContent=`Page: ${skill.page}\nParameters: ${skill.parameters.join(', ') || 'none'}\n\nSaved path:\n${JSON.stringify(skill.steps,null,2)}`;
        wrap.append(detail);
      });
      action('Replay',async()=>{
        let task=skill.key.split('::').slice(1).join('::');
        for(const slot of skill.parameters){const value=window.prompt(`Value for ${slot}`);if(value===null)return;task=task.replaceAll(slot,value);}
        $('task').value=task;
        let option=[...$('page').options].find(o=>o.value===skill.page);
        if(!option){option=new Option(`Skill · ${skill.page}`,skill.page);$('page').add(option);}
        $('page').value=skill.page;
        $('run').click();
      });
      action(skill.enabled?'Pause':'Enable',async()=>{await fetch(`/api/skills/${skill.enabled?'disable':'enable'}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key:skill.key})});refreshSkills();});
      action('Rename',async()=>{const name=window.prompt('Workflow name',skill.name);if(name===null||!name.trim())return;await fetch('/api/skills/rename',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key:skill.key,name})});refreshSkills();});
      action('Delete',async()=>{if(!window.confirm(`Delete “${skill.name}”?`))return;await fetch('/api/skills/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key:skill.key})});refreshSkills();});
      row.append(controls);wrap.append(row);root.append(wrap);
    });
  } catch (_) { $('skills').textContent='Skill cache unavailable'; }
}
tick(); refreshSkills();
