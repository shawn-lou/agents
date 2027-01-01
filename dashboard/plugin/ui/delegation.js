// Panel selection and drafts stay local to one conversation and one activation.
const policyViews = new Map();
const policySelection = new Map();
const policyOpen = new Set();
const policyRoles = {defaults: 'Shared', worker: 'Worker', leader: 'Leader'};
const policyName = name => typeof name === 'string' && name !== 'auto' && /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(name);
const policyLabels = {auto:'Auto', native:'Native', session:'Session', full:'Full answer', off:'Off',
  excerpts:'Excerpts', fresh:'Fresh', prefer:'Prefer'};
const policyCaption = value => value === undefined ? 'Inherit' : value === null ? 'No cap' :
  Object.hasOwn(policyLabels,value) ? policyLabels[value] : String(value);

function policyState(session) {
  const data = session.delegation;
  const selection = policySelection.get(session.id) || data.current;
  const item = data.items.find(i => i.activation === selection);
  if (!item) return {};
  const key = JSON.stringify([session.id, item.activation]);
  if (!policyViews.has(key)) policyViews.set(key, {});
  return {item, view:policyViews.get(key)};
}

function policyValues(settings) {
  if (!settings) return {};
  const {limits, worker, advanced} = settings;
  const values = {
    'Total Workers': limits.workers, 'Parallel Workers': limits.parallel_workers,
    'Worker routes': limits.runtimes.map(policyCaption).join(' + '),
    'Preferred route': policyCaption(worker.runtime),
    'Allowed models': Object.keys(settings.models).sort().join(', ') || 'Any supported model',
  };
  for (const [id, model] of Object.entries(settings.models)) {
    values['Efforts · '+id] = model.efforts?.join(', ') || 'Unrestricted';
  }
  for (const [key, label] of Object.entries(policyRoles)) {
    values[label+' model'] = settings[key].model;
    values[label+' effort'] = settings[key].effort;
  }
  return Object.fromEntries(Object.entries({...values, 'Peer sharing':policyCaption(advanced.relay),
    'Native context':policyCaption(advanced.native_context), 'Follow-ups':advanced.max_followups,
    'Independent review':policyCaption(advanced.independent_review)}).map(([key, value]) =>
      [key, typeof value === 'string' && value !== 'auto' ? value : policyCaption(value)]));
}

function policyChanges(before, after) {
  const a = policyValues(before), b = policyValues(after);
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].filter(k => a[k] !== b[k])
    .map(k => [k, a[k] ?? '—', b[k] ?? '—']);
}

function validatePolicy(settings) {
  const {models, limits, worker, advanced} = settings;
  for (const count of [limits.workers, limits.parallel_workers, advanced.max_followups]) {
    if (count !== null && (!Number.isSafeInteger(count) || count < 0)) return 'Use nonnegative whole numbers or leave limits blank.';
  }
  if (!limits.runtimes.length) return 'Choose at least one Worker route.';
  if (worker.runtime !== 'auto' && !limits.runtimes.includes(worker.runtime)) return 'Choose a preferred route that is allowed.';
  const restricted = Object.keys(models).length > 0;
  for (const [id, {efforts}] of Object.entries(models)) {
    if (!policyName(id)) return 'Use an exact model ID.';
    if (efforts && (!efforts.length || !efforts.every(policyName) || new Set(efforts).size !== efforts.length)) {
      return 'Enter distinct effort names for '+id+' or leave the field blank.';
    }
  }
  for (const [role, label] of Object.entries(policyRoles)) {
    const model = settings[role].model ?? settings.defaults.model;
    const effort = settings[role].effort ?? settings.defaults.effort;
    if (model !== 'auto' && (!policyName(model) || (restricted && !Object.hasOwn(models, model)))) return label+' preference needs an allowed model or Auto.';
    const options = !restricted ? [{}] : model === 'auto' ? Object.values(models) : [models[model]];
    if (effort !== 'auto' && (!policyName(effort) || !options.some(m => !m.efforts || m.efforts.includes(effort)))) {
      return label+' effort does not match the allowed model choices.';
    }
  }
  return '';
}

function policyButton(key, text, primary = false, extra = '') {
  return `<button data-policy="${key}" ${primary ? 'class="primary"' : ''} ${extra}>${html(text)}</button>`;
}

function policyTable(labels, rows) {
  return `<table><thead><tr>${labels.map(label => `<th scope="col">${html(label)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(([key,...cells]) => `<tr><th scope="row">${html(key)}</th>
    ${cells.map((value,index) => `<td${index && value !== cells[index-1] ? ' class="changed"' : ''}>${html(value)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

function policySummary(item, defaults, view) {
  const current = policyValues(item.applied), saved = policyValues(item.settings);
  const changed = policyChanges(item.applied, item.settings).map(([key]) => key);
  const keys = view.expanded ? [...new Set([...Object.keys(saved), ...Object.keys(current)])] :
    [...new Set(['Total Workers', 'Parallel Workers', 'Worker routes', ...(item.applied ? changed : [])])];
  const personal = policyValues(defaults);
  return policyTable(['Setting', item.applied ? 'Current r'+item.applied_revision : 'Current', 'Saved r'+item.revision],
    keys.map(k => [k, current[k] ?? '—', saved[k] ?? '—'])) +
    `<div class="policy-actions">${policyButton('expand', view.expanded ? 'Show less' : 'All settings')}
      ${view.expanded && defaults ? '<small>Compared with personal defaults</small>' : ''}</div>` +
    (view.expanded && defaults ? `<p>${html(keys.filter(k => saved[k] !== personal[k]).join(', ') || 'No overrides')}</p>` : '');
}

function policyCapacity(data, item, view) {
  const preview = item.preview;
  if (data.sessions_enabled === false) return '<p>Sessions are off. Set ORBIT_SESSIONS=1 and restart Codex to enable them.</p>';
  if (!preview) return '<p>Shared Session capacity unavailable.</p>';
  const rows = preview.sessions || [];
  return `<div class="policy-actions"><small>${preview.limit === null ?
      'Active shared Session turns · '+html(preview.process_active)+' · No cap' : preview.limit ?
      html(preview.process_active)+' of '+html(preview.limit)+' shared Session turns active' :
      'Session limit unavailable. Check personal settings.'}</small>
    ${rows.length ? policyButton('sessions', (view.sessions ? 'Hide' : 'Show')+' Sessions ('+rows.length+')') : ''}</div>
    ${view.sessions && rows.length ? `<p>${html(preview.workers)} Session Workers · ${html(preview.active)} active. Native counts are tracked separately.</p>` +
    rows.map(row => `<div class="policy-session"><b>${html(row.task)} · ${html(row.status)}</b>
      <p>Selected ${html(row.model || 'unknown')} · ${html(row.effort || 'auto')}</p>
      <p>Observed ${html(row.observed_model || 'unknown')} · ${html(row.observed_effort || 'unknown')}</p>
      <small>${html(row.followups)} follow-ups${row.available ? '' : ' · Unavailable'}</small></div>`).join('') : ''}`;
}

function policyEditor(view) {
  const draft = view.draft;
  const count = (key, label, value) => `<label>${label}<input data-setting="${key}" inputmode="numeric"
      value="${html(value ?? '')}" placeholder="No cap"></label>`;
  const select = (key, label, value, values) => `<label>${label}<select data-setting="${key}">
    ${[...new Set([...values, value])].map(v => `<option value="${html(v ?? '')}" ${v === value ? 'selected' : ''}>
      ${html(key.endsWith('.model') && v && v !== 'auto' ? v : policyCaption(v))}</option>`).join('')}</select></label>`;
  const models = Object.keys(draft.models);
  const efforts = new Set(['auto','low','medium','high', ...Object.values(draft.models).flatMap(m => m.efforts || [])]);
  return `<h3>Worker limits</h3>
    <div class="policy-grid">
      ${count('limits.workers','Total Workers',draft.limits.workers)}
      ${count('limits.parallel_workers','Parallel Workers',draft.limits.parallel_workers)}
    </div>
    <p>Leave blank for no cap. Zero disables Worker dispatch.</p>
    <div class="policy-routes">${['native','session'].map(route => `<label><input type="checkbox" data-setting="limits.runtimes"
      value="${route}" ${draft.limits.runtimes.includes(route) ? 'checked' : ''}>${policyCaption(route)}</label>`).join('')}</div>
    ${select('worker.runtime','Preferred route',draft.worker.runtime,['auto','native','session'])}
    <h3>Allowed models</h3>
    <p>An empty list allows any supported model. Add IDs to restrict the list.
      Separate effort names with commas or leave blank for any supported effort.</p>
    ${models.map(id => `<div class="policy-model">
      <div class="policy-actions"><b>${html(id)}</b>${policyButton('remove','Remove',false,
        `data-model="${html(id)}" aria-label="Remove ${html(id)}"`)}</div>
      <input data-efforts="${html(id)}" aria-label="Allowed efforts for ${html(id)}"
        value="${html(draft.models[id].efforts?.join(', ') || '')}" placeholder="Any effort"></div>`).join('')}
    <div class="policy-add"><input aria-label="Model ID" placeholder="Exact model ID" maxlength="128"
      data-setting="newModel" value="${html(view.newModel || '')}">${policyButton('add','Add model')}</div>
    <h3>Preferences</h3>
    <p>Roles inherit shared preferences. Auto clears a preference. Leaders require an explicit request.</p>
    <datalist id="effort-options">${[...efforts].map(e => `<option value="${html(e)}"></option>`).join('')}</datalist>
    ${Object.entries(policyRoles).map(([role, label]) => `<div class="policy-grid">
      ${models.length ? select(role+'.model',label+' model',draft[role].model,[...(role === 'defaults' ? [] : [undefined]), 'auto',...models]) :
        `<label>${label} model<input data-setting="${role}.model" value="${html(draft[role].model ?? '')}"
          placeholder="${role === 'defaults' ? 'Auto' : 'Inherit'}"></label>`}
      <label>${label} effort<input data-setting="${role}.effort" value="${html(draft[role].effort ?? '')}"
        placeholder="${role === 'defaults' ? 'Auto' : 'Inherit'}" list="effort-options"></label></div>`).join('')}
    <div class="policy-actions">${policyButton('advanced',view.advanced ? 'Hide advanced' : 'Advanced')}</div>
    ${view.advanced ? `<div class="policy-grid">
      ${select('advanced.relay','Peer sharing',draft.advanced.relay,['full','excerpts','off'])}
      ${select('advanced.native_context','Native context',draft.advanced.native_context,['auto','fresh'])}
      ${count('advanced.max_followups','Follow-ups per Worker',draft.advanced.max_followups)}
      ${select('advanced.independent_review','Independent review',draft.advanced.independent_review,['auto','prefer'])}
    </div>` : ''}`;
}

function policyBody(session, item, view) {
  const data = session.delegation;
  const editable = data.editable === true && !view.unsupported && source.status !== 'Stale';
  const revision = item.revision;
  const conflict = view.draft && view.base !== revision;
  const alert = text => `<p role="alert" tabindex="-1">${html(text)}</p>`;
  if (!editable || !view.draft) {
    const panel = policySummary(item, data.defaults, view) + policyCapacity(data, item, view);
    if (!editable) return panel + alert('Read-only. Refresh or change settings in chat.');
    return panel + `<div class="policy-actions">
      ${policyButton('edit','Edit this Coordinator',true)}
      ${data.defaults ? policyButton('reset','Reset to personal defaults') : '<small>Personal defaults unavailable.</small>'}
      </div>`;
  }
  if (view.saving) return '<p role="status">Saving this revision…</p>';
  const changes = policyChanges(item.settings, view.draft);
  const diff = changes.length ? policyTable(['Setting','Saved r'+revision,'Draft'], changes) : '<p>No changes to save.</p>';
  const discard = policyButton('discard','Discard');
  if (conflict || view.awaiting?.has(session)) {
    return alert(conflict ? 'Settings changed since you started editing. Compare the saved revision with your draft.' :
      view.error || 'Save outcome unknown. Reload before making further changes.') + diff +
      `<div class="policy-actions">${policyButton('reload','Reload')}${discard}</div>`;
  }
  const error = view.error ? alert(view.error) + (view.review ? policyButton('reload','Reload') : '') : '';
  if (view.review) return `<h3 tabindex="-1">${view.reset ? 'Reset to personal defaults' : 'Review changes'}</h3>
    ${diff}<p>Applies on the next turn for this Coordinator. Active Workers keep their settings.</p>
    ${error}<div class="policy-actions">${changes.length && !view.error ? policyButton('save','Save changes',true) : ''}
    ${policyButton('back','Back to edit')}${discard}</div>`;
  return `<div class="policy-actions"><b>Draft from r${html(view.base)}</b>${discard}</div>
    ${data.sessions_enabled === false ? '<p>Sessions are off. Saving a route does not enable Session tools.</p>' : ''}
    ${policyEditor(view)}${error}
    <div class="policy-actions">${policyButton('review','Review changes',true)}${discard}</div>`;
}

function delegationToggle(session) {
  return `<button type="button" data-policy="toggle" aria-controls="delegation"
    aria-expanded="${policyOpen.has(session.id)}" title="Delegation settings">
    ${icon('Settings', 15)}Delegation${icon('ChevronDown', 13)}</button>`;
}

function delegationPanel(session) {
  const data = session.delegation;
  if (!embedded || !data?.items?.length || data.thread !== session.id) return '';
  const {item, view} = policyState(session);
  const label = entry => shortId(entry.activation)+' · '+(entry.label || 'Coordinator');
  return `<section id="delegation" aria-label="Delegation"${policyOpen.has(session.id) ? '' : ' hidden'}>
    <div class="policy-heading"><h2>Delegation</h2>
      <select aria-label="Coordinator" data-policy="coordinator">
        ${item ? '' : '<option value="" selected disabled>Select Coordinator</option>'}
        ${data.items.map(i => `<option value="${html(i.activation)}" ${i === item ? 'selected' : ''}>
          ${html(label(i))}${i.activation === data.current ? ' · Chat' : ''}</option>`).join('')}</select></div>
    ${item ? `<p class="policy-caption">${item.activation === data.current ? 'Current chat' : 'Panel only'} · ${
      !item.confirmed ? 'Awaiting confirmation in chat' :
      item.applied_revision !== item.revision ? 'Saved for next turn' : 'Up to date'}</p>
    ${view.notice && item.applied_revision !== item.revision ? `<p role="status">${html(view.notice)}</p>` : ''}
    ${policyBody(session, item, view)}
    <p class="policy-hint">Model access is checked at launch. This picker never switches the chat.</p>` :
    '<p>Choose an available Coordinator to inspect its settings.</p>'}
  </section>`;
}

function editPolicy(input) {
  const {view} = policyState(teamScope().selected);
  const draft = view?.draft;
  if (!draft || view.review) return;
  const {setting, efforts} = input.dataset;
  const value = input.value.trim();
  if (efforts) {
    draft.models[efforts] = value ? {efforts:value.split(',').map(v => v.trim())} : {};
  } else if (setting === 'newModel') {
    view.newModel = input.value;
  } else if (setting === 'limits.runtimes') {
    draft.limits.runtimes = [...document.querySelectorAll('#delegation input:checked')].map(i => i.value);
  } else if (setting) {
    const [role,key] = setting.split('.');
    if (input.inputMode === 'numeric') draft[role][key] = value === '' ? null : /^\d+$/.test(value) ? Number(value) : value;
    else if (value) draft[role][key] = value;
    else if (role === 'defaults') draft[role][key] = 'auto';
    else delete draft[role][key];
  }
}

function renderPolicy(session, focus) {
  $('#delegation').outerHTML = delegationPanel(session);
  if (!policyOpen.has(session.id)) return;
  const target = $('#delegation [role="alert"]') || $('#delegation '+focus) || $('#delegation select');
  target?.focus({preventScroll:true});
  target?.scrollIntoView({block:'nearest'});
}

function changePolicy(control) {
  const session = teamScope().selected;
  const data = session?.delegation;
  if (!embedded || !data || data.thread !== session.id || !control.isConnected) return;
  if (control.dataset.policy === 'toggle') {
    const panel = $('#delegation');
    panel.hidden = !panel.hidden;
    if (panel.hidden) policyOpen.delete(session.id);
    else policyOpen.add(session.id);
    control.setAttribute('aria-expanded', String(!panel.hidden));
    return;
  }
  const {item, view} = policyState(session);
  const action = control.dataset.policy;
  if (action === 'coordinator') {
    policySelection.set(session.id, control.value);
    return renderPolicy(session, 'select');
  }
  if (!item || view.saving) return;
  view.error = view.notice = '';
  let focus = `[data-policy="${action}"]`;
  if (['expand','advanced','sessions'].includes(action)) {
    view[action] = !view[action];
  } else if (action === 'discard') {
    Object.assign(view, {draft:null, newModel:'', awaiting:null});
    focus = '[data-policy="edit"]';
  } else if (action === 'reload') {
    return requestRefresh();
  } else if (data.editable !== true || view.unsupported || source.status === 'Stale') return;
  else if (action === 'edit' || action === 'reset') {
    const reset = action === 'reset';
    if (reset && !data.defaults) return;
    policySelection.set(session.id, item.activation);
    Object.assign(view, {draft:JSON.parse(JSON.stringify(reset ? data.defaults : item.settings)),
      base:item.revision, review:reset, reset, advanced:false});
    // The process ceiling can change independently. It is never editable here.
    view.draft.limits.session_turns = item.settings.limits.session_turns;
    if (reset) view.error = validatePolicy(view.draft);
    focus = reset ? 'h3' : '[data-setting="limits.workers"]';
  } else if (!view.draft || view.base !== item.revision) return;
  else if (action === 'add' || action === 'remove') {
    const models = view.draft.models;
    if (action === 'add') {
      const id = view.newModel?.trim();
      if (!id || !policyName(id)) view.error = 'Enter an exact model ID, starting with a letter or number.';
      else if (Object.hasOwn(models,id)) view.error = 'This model is already allowed.';
      else {
        models[id] = {};
        view.newModel = '';
      }
    } else delete models[control.dataset.model];
    focus = '[data-setting="newModel"]';
  } else if (action === 'back') {
    view.review = view.reset = false;
    focus = '[data-setting="limits.workers"]';
  } else if (action === 'review' || action === 'save') {
    view.error = view.newModel?.trim() ? 'Add the new model or clear its ID before review.' : validatePolicy(view.draft);
    if (!view.error) {
      if (action === 'save' && view.review && policyChanges(item.settings, view.draft).length) {
        return savePolicy(session, item, view);
      }
      view.review = true;
      focus = 'h3';
    }
  }
  renderPolicy(session,focus);
}

function savePolicy(session, item, view) {
  if (policyRequest || view.awaiting?.has(session) || board.all || board.tab !== 'team') return;
  // Retire any in-flight dashboard read so an older snapshot cannot undo the response.
  if (pending?.method === 'tools/call') finishRequest();
  clearTimeout(refreshTimer);
  const id = ++requestId;
  const args = {thread:session.id, activation:item.activation, revision:view.base, settings:view.draft};
  view.saving = true;
  policyRequest = {id, session, view, ...args, timer:setTimeout(() => finishPolicySave(null), 15000)};
  renderPolicy(session, 'select');
  window.parent.postMessage({jsonrpc:'2.0', id, method:'tools/call',
    params:{name:'orbit_settings_save', arguments:args}}, '*');
}

function finishPolicySave(result, errorCode) {
  const {session, view, activation, revision, thread, timer} = policyRequest;
  clearTimeout(timer);
  policyRequest = null;
  view.saving = false;
  scheduleRefresh();
  const next = result?._meta?.delegation;
  // Block replay until a fresh dashboard read, even if the user navigated away.
  view.awaiting = new WeakSet([session]);
  if (!$('#delegation') || teamScope().selected !== session || policyState(session).view !== view) {
    return;
  }
  const saved = next?.items?.find(i => i.activation === activation);
  if (errorCode === -32601) {
    view.unsupported = true;
  } else if (result?.isError) {
    view.error = result.content?.[0]?.text || 'Save failed. Reload and compare your draft.';
  } else if (next?.thread === thread && saved?.revision === revision + 1) {
    session.delegation = next;
    policySelection.set(thread, activation);
    Object.assign(view, {draft:null, awaiting:null, notice:'Saved for the next turn. Active Workers keep their settings.'});
  } else if (result && next === null) {
    view.error = 'Saved. Reload to verify the new revision.';
  }
  renderPolicy(session, '[data-policy="edit"]');
}
