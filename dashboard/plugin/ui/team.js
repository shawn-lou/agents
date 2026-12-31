// Team views use session-scoped instance IDs. Reporting lines and message
// directions are independent, since peers can talk without delegating work.
const defaultBoard = {tab: 'team', selection: '', all: false, member: '', peer: ''};
const board = {...defaultBoard};
const teamPreferences = {showInactive: false};
const shortId = id => id.length > 12 ? id.slice(-8) : id;

function resetBoard() {
  Object.assign(board, defaultBoard);
}

const tokenCount = value => Number.isSafeInteger(value) && value >= 0;
const number = value => tokenCount(value) ? value.toLocaleString('en-US') : 'Unavailable';
const shortNumber = new Intl.NumberFormat('en-US', {notation: 'compact', maximumFractionDigits: 1});

function tokens(agent) {
  const usage = agent.usage;
  return tokenCount(usage?.input) && tokenCount(usage?.output) ? usage.input + usage.output : null;
}

function contextMeter(agent) {
  const {used, limit} = agent.context || {};
  if (!tokenCount(used) || !tokenCount(limit) || !limit) {
    return '<small class="context">Context unavailable</small>';
  }
  const percent = Math.round(used / limit * 100);
  const label = `${number(used)} of ${number(limit)} context tokens used` +
    (agent.context.estimate ? ' (estimated from the last request)' : '');
  const reading = `${percent}%(${shortNumber.format(used)}/${shortNumber.format(limit)})`;
  return `<span class="context" title="${label}">
    Context <span class="track" role="meter" aria-label="Context used" aria-valuemin="0"
      aria-valuemax="${limit}" aria-valuenow="${Math.min(used, limit)}" aria-valuetext="${label}">
      <span class="${percent >= 80 ? 'high' : ''}" style="width:${Math.min(percent, 100)}%"></span>
    </span><span class="context-value">${reading}</span></span>`;
}

function contextDetail(agent) {
  const {used, limit} = agent.context || {};
  return tokenCount(used) && tokenCount(limit) && limit ?
    `${number(used)} / ${number(limit)}` : 'Unavailable';
}

function tokenDetail(agent) {
  return `<dl class="token-detail">
    <div><dt>Input</dt><dd>${number(agent.usage?.input)}</dd></div>
    ${tokenCount(agent.usage?.cached) ? `<div><dt>Included cached input</dt><dd>${number(agent.usage.cached)}</dd></div>` : ''}
    <div><dt>Output</dt><dd>${number(agent.usage?.output)}</dd></div>
    ${tokenCount(agent.usage?.reasoning) ? `<div><dt>Included reasoning</dt><dd>${number(agent.usage.reasoning)}</dd></div>` : ''}
    <div><dt>Context used</dt><dd>${contextDetail(agent)}</dd></div>
  </dl>`;
}

// Keep independent preferences for the Codex side panel and a wide tab.
const teamLayouts = {
  narrow: {view: 'list', zoom: 'auto'},
  wide: {view: 'tree', zoom: 'auto'},
};

function teamLayout(width) {
  return width >= 900 ? teamLayouts.wide : teamLayouts.narrow;
}

function treeScale(mode, available, natural, action) {
  const fit = Math.max(1, Math.min(100, Math.floor(100 * available / natural)));
  // Very long histories should scroll horizontally instead of shrinking to dots.
  const automatic = Math.max(60, fit);
  if (action === 'fit') mode.zoom = 'fit';
  if (action === 'reset') mode.zoom = 100;
  if (action === 'in' || action === 'out') {
    const current = mode.zoom === 'auto' ? automatic : mode.zoom === 'fit' ? fit : mode.zoom;
    mode.zoom = Math.min(160, Math.max(20, current + (action === 'in' ? 10 : -10)));
  }
  return mode.zoom === 'auto' ? automatic : mode.zoom === 'fit' ? fit : mode.zoom;
}

function teamTools() {
  return `<div class="layout-switch" role="group" aria-label="Team layout">
    <button data-layout="list" title="List view" aria-label="List view">${icon('List')}<span>List</span></button>
    <button data-layout="tree" title="Tree view" aria-label="Tree view">${icon('Tree')}<span>Tree</span></button>
  </div>
  <div class="tree-zoom" role="group" aria-label="Tree zoom">
    <button data-zoom="out" aria-label="Zoom out" title="Zoom out">${icon('Minus', 15)}</button>
    <button data-zoom="reset" aria-label="Reset zoom" title="Reset zoom">100%</button>
    <button data-zoom="in" aria-label="Zoom in" title="Zoom in">${icon('Plus', 15)}</button>
    <button data-zoom="fit" title="Fit tree to width">Fit</button>
  </div>`;
}

function layoutTeam(button) {
  const panel = $('#board');
  if (!panel) return;
  const mode = teamLayout(innerWidth);
  if (button?.dataset.layout) mode.view = button.dataset.layout;
  panel.dataset.layout = mode.view;
  const tree = panel.querySelector('.organization');
  if (!tree) return;
  panel.querySelectorAll('.layout-switch button').forEach(b => {
    b.setAttribute('aria-pressed', b.dataset.layout === mode.view);
  });
  if (mode.view !== 'tree') return;

  const viewport = tree.parentElement;
  const percent = treeScale(mode, viewport.clientWidth, tree.offsetWidth, button?.dataset.zoom);
  tree.style.setProperty('--tree-zoom', percent + '%');
  $('[data-zoom="reset"]').textContent = percent + '%';
  $('[data-zoom="reset"]').setAttribute('aria-label', `Reset zoom (currently ${percent}%)`);
  $('[data-zoom="out"]').disabled = percent <= 20;
  $('[data-zoom="in"]').disabled = percent >= 160;
  viewport.scrollLeft = (viewport.scrollWidth - viewport.clientWidth) / 2;
}

const agentStates = {
  working: ['Working', 'The latest turn is in progress.'],
  completed: ['Completed', 'The latest turn ended normally.'],
  interrupted: ['Interrupted', 'The latest turn was interrupted.'],
  failed: ['Failed', 'The latest turn failed.'],
  closed: ['Closed', 'The agent thread was closed.'],
  unknown: ['Unknown', 'No reliable turn status is available.'],
};

function agentState(agent) {
  return Object.hasOwn(agentStates, agent.status) ? agent.status : 'unknown';
}

function statusTag(agent) {
  const status = agentState(agent);
  const [label, description] = agentStates[status];
  return `<span class="agent-status ${status}" title="${description}">${label}</span>`;
}

function teamVisibility(agents, showInactive = teamPreferences.showInactive) {
  const byId = new Map(agents.map(a => [a.id, a]));
  const visible = new Set();
  let working = 0, unknown = 0, inactive = 0;
  for (const agent of agents) {
    if (agent.parentId !== null) {
      const status = agentState(agent);
      if (status === 'working') working++;
      else if (status === 'unknown') unknown++;
      else {
        inactive++;
        if (!showInactive) continue;
      }
    }
    visible.add(agent.id);
  }
  // Keep only the reporting path through inactive supervisors, even for deep
  // or out-of-order teams. Never attach a working child to the wrong parent.
  const ancestors = new Set();
  for (const id of visible) {
    let parent = byId.get(id).parentId;
    while (byId.has(parent) && !visible.has(parent) && !ancestors.has(parent)) {
      ancestors.add(parent);
      parent = byId.get(parent).parentId;
    }
  }
  return {visible, ancestors, working, unknown, inactive};
}

function teamFilter({working, unknown, inactive}) {
  if (!working && !unknown && !inactive) return '';
  return `<div class="team-filter">
    <span class="activity-count" aria-live="polite">
      <span>${working} active subagent${working === 1 ? '' : 's'}</span>${unknown ? ` · ${unknown} unknown` : ''}
    </span>
    <button role="switch" data-action="inactive" aria-label="Show inactive subagents"
      aria-checked="${teamPreferences.showInactive}">Show inactive (${inactive})<i aria-hidden="true"></i></button>
  </div>`;
}

const threadIdPattern = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const isSessionWorker = agent => agent.runtime === 'session';
const hasNativeThread = agent => !isSessionWorker(agent) && agent.parentId !== null && threadIdPattern.test(agent.id);

function runtimeBadge(agent) {
  return isSessionWorker(agent) ? '<span class="runtime session">Session</span>' :
    '<span class="runtime">Native</span>';
}

function modelLine(agent) {
  if (isSessionWorker(agent) && !agent.observedModel && !agent.observedEffort && agent.model && agent.effort) {
    return `<small class="agent-model">Requested ${html(agent.model)}<span class="effort">${html(agent.effort)} effort</span></small>`;
  }
  const requested = observed => isSessionWorker(agent) && !observed ? ' (requested)' : '';
  const model = agent.model ? html(agent.model) + requested(agent.observedModel) : 'Model unavailable';
  const effort = agent.effort ? html(agent.effort) + ' effort' + requested(agent.observedEffort) : 'Effort unavailable';
  return `<small class="agent-model">${model}<span class="effort">${effort}</span></small>`;
}

function sessionDetails(agent) {
  if (!isSessionWorker(agent)) return '';
  const details = [];
  if (tokenCount(agent.followups) && agent.followups) details.push(`Follow-up ${number(agent.followups)}`);
  if (agent.available === false) details.push('Session unavailable locally');
  return details.length ? `<span class="session-details">${details.join(' · ')}</span>` : '';
}

function teamTree(session, view = teamVisibility(session.agents)) {
  const {messages} = session;
  const agents = session.agents.filter(a => view.visible.has(a.id) || view.ancestors.has(a.id));
  if (!agents.length) return empty('No observed agents', 'No team data was recorded for this session.');
  const children = new Map();
  for (const agent of agents) {
    if (!children.has(agent.parentId)) children.set(agent.parentId, []);
    children.get(agent.parentId).push(agent);
  }
  const seen = new Set();
  function node(agent, linked = true) {
    if (seen.has(agent.id)) return '';
    seen.add(agent.id);
    const reports = linked ? children.get(agent.id) || [] : [];
    const branch = reports.length ? `<ul>${reports.map(child => node(child)).join('')}</ul>` : '';
    const marker = `<span class="node-marker">${agentIcon(agent, icon(agent.parentId === null || reports.length ? 'GitBranch' : 'Bot', 15))}</span>`;
    const address = agent.agentPath ? `<code class="agent-path">${html(agent.agentPath)}</code>` : '';
    const canOpen = hasNativeThread(agent) && threadIdPattern.test(session.id)
      && typeof embedded !== 'undefined' && embedded;
    const name = html(agent.name);
    const label = canOpen ? `<button class="agent-thread" data-action="agent"
      data-session="${session.id}" data-agent="${agent.id}" title="View activity in Orbit"
      aria-label="View ${name} in Orbit">${name}</button>` : name;
    if (view.ancestors.has(agent.id)) {
      return `<li><div class="node ancestor" data-id="${html(agent.id)}" title="Reporting path to a visible subagent">
        ${marker}<b>${label}</b>${runtimeBadge(agent)}${statusTag(agent)}${address}</div>${branch}</li>`;
    }
    const total = tokens(agent);
    const sent = messages.filter(m => m.from === agent.id).length;
    const received = messages.filter(m => m.to === agent.id).length;
    return `<li>
      <details class="node" data-id="${html(agent.id)}">
        <summary aria-label="Toggle details for ${name}">
          ${marker}
          <span class="node-body">
            <span class="node-name">
              <span class="node-title"><b>${label}</b><span class="node-toggle" title="Toggle details">${icon('ChevronDown', 13)}</span></span>
              <span class="node-meta">${runtimeBadge(agent)}${statusTag(agent)}
                <small>${total === null ? 'Tokens unavailable' : shortNumber.format(total) + ' tokens'}</small>
              </span>
              ${address}${sessionDetails(agent)}
            </span>
            ${agent.task ? `<span class="node-task">${html(agent.task)}</span>` : ''}
            ${modelLine(agent)}
            ${contextMeter(agent)}
          </span>
        </summary>
        <div class="node-details">
          ${agent.task ? `<p>${html(agent.task)}</p>` : ''}
          <b>${number(total)}${total === null ? '' : ' tokens'}</b>
          ${tokenDetail(agent)}
          <button class="view-link" data-board="messages" data-member="${html(agent.id)}">
            ${session.undirectedInteractions && !sent && !received ? 'View messages' : `${sent} sent · ${received} received`} ${icon('ChevronRight', 13)}</button>
        </div>
      </details>
      ${branch}
    </li>`;
  }
  const roots = (children.get(null) || []).map(agent => node(agent)).join('');
  const unknown = agents.filter(a => !seen.has(a.id)).map(agent => node(agent, false)).join('');
  return `<div class="organization" role="group" aria-label="Agent organization">
    ${roots ? `<ul>${roots}</ul>` : ''}
    ${unknown ? `<p>Reporting line unavailable</p><ul>${unknown}</ul>` : ''}
  </div>`;
}

function sessionLink(s) {
  return `<a class="session-reference" href="${url('session/'+s.id)}">${html(s.project.name)} · ${shortId(s.id)} · ${html(s.title)}${icon('ChevronRight', 12)}</a>`;
}

function messageDetail(message, sender, recipient) {
  const worker = [recipient, sender].find(agent => agent && isSessionWorker(agent));
  if (!worker) return message.summary || 'Body not collected';
  const task = agent => agent.taskId ? `Task ${agent.taskId}` : 'Session Worker';
  if (message.kind === 'Relay' && sender && recipient) {
    return `${task(sender)} → ${task(recipient)}`;
  }
  return task(worker) + (worker.revision ? ` · Revision ${worker.revision}` : '');
}

function messageList(list, preview = false) {
  const rows = list.flatMap(session => session.messages.map(message => ({session, message})))
    .filter(({message: m}) => preview || [board.member, board.peer].every(id => !id || m.from === id || m.to === id))
    .sort((a,b) => a.message.age - b.message.age);
  const count = list.reduce((n,s) => n + (s.undirectedInteractions || 0), 0);
  const note = count ? `<p class="interaction-note">${list.length === 1 ? 'This session has' : 'These sessions have'}
    ${number(count)} interaction record${count === 1 ? '' : 's'} without sender and recipient details.
    These may overlap with directed messages and cannot be filtered by participant.</p>` : '';
  if (!rows.length) return note || '<p class="no-messages">No messages recorded for this selection.</p>';
  const visible = preview ? rows.slice(0, 2) : rows;
  return note + visible.map(({session, message: m}) => {
    const sender = session.agents.find(a => a.id === m.from);
    const recipient = session.agents.find(a => a.id === m.to);
    const name = agent => agentIcon(agent) + html(agent?.name || 'Unknown agent');
    return `<article class="message">
      ${board.all ? sessionLink(session) : ''}
      <div class="message-line"><b>${name(sender)} <span>→</span> ${name(recipient)}</b>
        <time>${board.all ? day(m.age)+' · ' : ''}${clock(m.age, true)}</time></div>
      <p><span>${html(m.kind)}</span> ${html(messageDetail(m, sender, recipient))}</p>
    </article>`;
  }).join('');
}

function messagesPanel(list) {
  const agents = list.flatMap(s => s.agents.map(a => ({...a, session: s})));
  const member = agents.find(a => a.id === board.member);
  // A refresh can replace a team's Session Workers while a filter is in use.
  if (!member) board.member = '';
  const peers = member ? agents.filter(a => a.session === member.session && a.id !== member.id) : [];
  if (!peers.some(a => a.id === board.peer)) board.peer = '';
  const picker = (key, label, options) =>
    `<label class="agent-picker"><span>${key === 'member' ? 'Participant' : 'With'}</span>
      <select data-board-select="${key}" ${options.length ? '' : 'disabled'}>
        <option value="">${label}</option>
        ${options.map(a => `<option value="${html(a.id)}" ${a.id === board[key] ? 'selected' : ''}>
          ${board.all ? shortId(a.session.id)+' · ' : ''}${html(a.name)} · ${isSessionWorker(a) ? 'Session' : 'Native'}${a.agentPath ? ' · '+html(a.agentPath) : ''}</option>`).join('')}
      </select></label>`;
  return `<div class="message-filters">${picker('member', 'All agents', agents)}${picker('peer', 'Anyone', peers)}</div>
    ${messageList(list)}`;
}

const taskStates = {
  pending: ['Pending', 'unknown'],
  running: ['Running', 'working'],
  blocked: ['Blocked', 'interrupted'],
  done: ['Done', 'completed'],
  cancelled: ['Cancelled', 'closed'],
};

function taskEntries(session) {
  const agents = session.agents || [];
  const owners = new Map();
  const workers = new Map();
  for (const agent of agents) {
    if (isSessionWorker(agent)) {
      workers.set(agent.id, agent);
      continue;
    }
    const path = agent.agentPath;
    if (path) owners.set(path, owners.has(path) ? null : agent);
  }
  const matched = new Set();
  const rows = (session.tasksUnavailable ? [] : session.tasks || []).map(task => {
    // The projection resolves assignment revisions. Session paths can be reused.
    const owner = task.agentId ? workers.get(task.agentId) : owners.get(task.owner);
    if (owner) matched.add(owner);
    return {task, owner, active: task.status === 'running'};
  });
  if (embedded) {
    for (const agent of agents) {
      if (agent.parentId === null || isSessionWorker(agent) || matched.has(agent)) continue;
      rows.push({agent, active: agentState(agent) === 'working'});
    }
    rows.sort((a,b) => Number(b.active) - Number(a.active));
  }
  return rows;
}

const taskIdPattern = /^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}$/;
const taskLabel = status => Object.hasOwn(taskStates, status) ? taskStates[status][0] : 'Unknown';

// Read the complete roster, independently of the Team filter. A unique path
// connects assignments to a worker, never a particular turn to a task outcome.
function attentionPanel(session, rows = taskEntries(session)) {
  if (!embedded) return '';
  const capture = typeof source === 'undefined' ? {} : source;
  const notes = [];
  if (capture.status === 'Stale') {
    const time = capture.observed ? new Date(capture.observed).toTimeString().slice(0, 8) : '';
    notes.push(time ? `Stale · Last updated ${time}.` : 'Stale data.');
  }
  if (capture.historyUnavailable) notes.push('Activity history unavailable.');
  if (session.tasksUnavailable) notes.push('Task registry unavailable.');
  if (session.sessionsUnavailable) notes.push('Session Worker activity unavailable.');

  const workers = new Map();
  for (const agent of session.agents || []) {
    if (agent.parentId == null || agent.id === session.id || !agent.id) continue;
    if (agent.status === 'failed' || agent.status === 'interrupted') {
      workers.set(agent.id, {agent, assigned: []});
    }
  }
  const tasks = new Map();
  for (const {task, owner} of rows) {
    if (!task) continue;
    tasks.set(task.id, task);
    if (owner) workers.get(owner.id)?.assigned.push(task.id);
  }
  const validSession = threadIdPattern.test(session.id);
  const taskLink = (id, worker = '') => {
    if (!validSession || !taskIdPattern.test(id)) return worker ? html(id) : '';
    return `<button class="view-link" data-attention-task="${id}" data-session="${session.id}"
      ${worker ? `data-assigned="${html(worker)}"` : ''} aria-label="View task ${id}">${worker ? html(id) : 'View task'}</button>`;
  };
  const item = (name, state, label, detail, action) => `<article class="attention-item">
    <div class="attention-detail"><b>${html(name)}</b>
      <span class="agent-status ${state}">${label}</span>
      ${detail ? `<small>${detail}</small>` : ''}</div>
    ${action}</article>`;
  const items = [];
  for (const {agent, assigned} of workers.values()) {
    const label = agent.status === 'failed' ? 'Last turn failed' : 'Last turn interrupted';
    const action = isSessionWorker(agent) ?
      `<button class="view-link" data-board="messages" data-member="${html(agent.id)}" data-session="${html(session.id)}"
        aria-label="View messages for ${html(agent.name)}">View messages</button>` :
      validSession && hasNativeThread(agent) ?
      `<button class="view-link" data-attention-agent="${agent.id}" data-session="${session.id}"
        aria-label="Worker updates for ${html(agent.name)}">Worker updates</button>` : '';
    const detail = assigned.length ? 'Assigned ' + assigned.map(id => taskLink(id, agent.id)).join(', ') : '';
    items.push(item(`${agent.agentPath || agent.name} · ${shortId(agent.id)}`, agent.status, label, detail, action));
  }
  for (const task of tasks.values()) {
    if (task.status !== 'blocked') continue;
    const unmet = (task.dependencies || []).filter(id => tasks.get(id)?.status !== 'done')
      .map(id => `${html(id)} (${taskLabel(tasks.get(id)?.status)})`);
    const detail = unmet.length ? 'Unmet prerequisites ' + unmet.join(', ') : '';
    items.push(item(`${task.id} · ${task.title}`, 'interrupted', 'Blocked', detail, taskLink(task.id)));
  }
  if (!items.length && !notes.length) return '';
  return `<section class="attention" aria-label="Attention">
    <h2>Attention${items.length ? ` <small>${items.length}</small>` : ''}</h2>
    ${notes.length ? `<p class="attention-note">${notes.join(' ')}</p>` : ''}
    ${items.join('')}</section>`;
}

function agentActivityRow(agent) {
  const leaf = agent.agentPath?.split('/').pop().replace(/[-_]+/g, ' ').trim();
  const name = html(agent.name);
  return `<article class="task-row" data-source="native">
    <div class="task-heading"><small>Agent activity</small>${statusTag(agent)}</div>
    <b>${leaf ? titleCase(leaf) : name}</b>
    <small>${leaf ? name+' · ' : ''}${html(shortId(agent.id))}</small>
    ${agent.agentPath ? `<code>${html(agent.agentPath)}</code>` : ''}
  </article>`;
}

function taskBadge(status) {
  const [label, style] = Object.hasOwn(taskStates, status) ? taskStates[status] : ['Unknown', 'unknown'];
  return `<span class="agent-status ${style}">${label}</span>`;
}

function recentTasks(session) {
  if (root.dataset.source === 'snapshot') return '';
  // Registry rows retain creation order. The Tasks tab groups active work first.
  const tasks = session.tasksUnavailable ? [] : (session.tasks || []).slice(-2).reverse();
  const rows = tasks.map(task => `<article class="task-row">
    <div class="task-heading">${taskBadge(task.status)}<b>${html(task.title)}</b></div>
    <code>${html(task.id)} · ${html(task.owner)}</code>
  </article>`).join('');
  return `<section class="recent-tasks" aria-label="Tasks">
    <div class="section-head">
      <h2>Tasks</h2><button class="view-link" data-board="tasks" aria-label="View all tasks">View all${icon('ChevronRight', 13)}</button>
    </div>
    ${rows || `<p class="interaction-note">${session.tasksUnavailable ? 'Tasks unavailable.' : 'No tasks recorded.'}</p>`}
  </section>`;
}

function tasksPanel(session, rows = taskEntries(session)) {
  const warning = session.tasksUnavailable ?
    '<p class="interaction-note" role="status">Tasks unavailable. Orbit could not read the task registry. Try refreshing.</p>' : '';
  if (!rows.length) return warning || empty('No tasks recorded', 'Use $orbit:coordinator in the chat to start a coordinated task.');
  const note = rows.some(row => row.agent) ?
    '<p class="interaction-note">Agent activity uses names or paths and shows the latest turn status. A completed turn does not confirm task completion.</p>' : '';
  const states = new Map(rows.filter(row => row.task).map(({task}) => [task.id, task.status]));
  return warning + note + rows.map(({agent, task, owner}) => {
    if (agent) return agentActivityRow(agent);
    const target = embedded ?
      ` data-task-id="${html(task.id)}" data-session="${html(session.id || '')}" tabindex="-1"` : '';
    const dependencies = task.dependencies?.map(id =>
      embedded ? `${id} (${taskLabel(states.get(id))})` : id);
    return `<article class="task-row" data-source="registered"${target}>
      <div class="task-heading"><small>${embedded ? 'Registered task · ' : ''}${html(task.id)}</small>${taskBadge(task.status)}</div>
      <b>${html(task.title)}</b>
      <small>Owner ${owner ? html(owner.name)+' · ' : ''}<code>${html(task.owner)}</code></small>
      ${task.scope ? `<small>Scope <code>${html(task.scope)}</code></small>` : ''}
      ${dependencies?.length ? `<small>Depends on ${html(dependencies.join(', '))}</small>` : ''}
    </article>`;
  }).join('');
}

function usagePanel(list) {
  const rows = list.flatMap(session => session.agents.map(agent => ({agent, session, total: tokens(agent)})))
    .sort((a,b) => (b.total ?? -1) - (a.total ?? -1));
  const measured = rows.filter(r => r.total !== null);
  const total = measured.reduce((n, r) => n + r.total, 0);
  return `<div class="usage-head">
    <small>Recorded tokens · ${measured.length} of ${rows.length} agent${rows.length === 1 ? '' : 's'}</small>
    <strong>${measured.length ? number(total) : 'Unavailable'}</strong>
    <p>Tokens accumulate across turns. ${rows.some(r => r.agent.context?.estimate) ?
      'Context is estimated from the last request, including output. Actual occupancy can differ.' :
      'Context shows the last recorded window.'}</p>
  </div>
  ${rows.map(({agent, session, total}) => `<article class="usage-row">
    ${board.all ? sessionLink(session) : ''}
    <div class="section-head"><b>${agentIcon(agent)}${html(agent.name)} ${runtimeBadge(agent)}</b><b>${number(total)}${total === null ? '' : ' tokens'}</b></div>
    <div class="usage-meta">${statusTag(agent)}${sessionDetails(agent)}${modelLine(agent)}</div>
    ${contextMeter(agent)}${tokenDetail(agent)}
  </article>`).join('')}`;
}

function teamScope() {
  const direct = currentSession();
  const project = direct?.project || currentProject();
  const choices = project ? sessions.filter(s => s.project === project) : sessions;
  const pin = board.selection || (live ? source.focus : project?.demo || 's-42');
  const selected = direct || choices.find(s => s.id === pin);
  return {direct, project, choices, selected};
}

function sessionRows(choices, query, selectedId, includeAll) {
  const filter = query.trim().toLowerCase();
  const multiple = new Set(choices.map(s => s.project.key)).size > 1;
  const row = (id, title, detail) => `<button class="session-item" data-option="${html(id)}"
    aria-pressed="${id === selectedId}">
    <span class="info"><b>${html(title)}</b><small>${html(detail)}</small></span>
    ${id === selectedId ? icon('Check', 16) : ''}
  </button>`;
  const items = [];
  if (includeAll && 'all sessions'.includes(filter)) {
    items.push(row('*', 'All sessions', choices.length+' sessions'));
  }
  for (const s of choices) {
    if (![s.title, s.project.name, s.id].some(v => v.toLowerCase().includes(filter))) continue;
    const count = s.agents.length;
    const details = [shortId(s.id), count+' agent'+(count === 1 ? '' : 's'), ago(s.age)];
    if (multiple) details.unshift(s.project.name);
    items.push(row(s.id, s.title, details.join(' · ')));
  }
  return items.join('') || '<p class="no-results" role="status">No matching sessions</p>';
}

function selectSession(value) {
  board.all = value === '*';
  if (!board.all) board.selection = value;
  board.member = board.peer = '';
}

const allowsAllSessions = tab => tab === 'messages' || tab === 'usage';

function teamBoard() {
  const {choices, selected} = teamScope();
  if (!selected && !choices.length) return empty('No observed sessions', 'Waiting for local Codex activity.');
  if (!selected) return empty('Choose a session', 'Select a session in the header to view its team.');
  const list = board.all ? choices : [selected];
  const tasks = taskEntries(selected);
  const settings = embedded && board.tab === 'team' && selected.delegation ? delegationPanel(selected) : '';
  const tab = (key, label, count) => `<button data-board="${key}" aria-pressed="${board.tab === key}">
    ${label}${count === undefined ? '' : `<small>${count}</small>`}</button>`;
  const tabs = `<div class="board-bar"><div class="board-tabs" role="group" aria-label="Agent views">
    ${tab('team','Team',board.all ? undefined : selected.agents.length)}
    ${root.dataset.source === 'snapshot' ? '' : tab('tasks','Tasks',
      board.all ? undefined : tasks.length)}
    ${tab('messages','Messages',list.reduce((n,s) => n+s.messages.length, 0) || undefined)}
    ${tab('usage','Usage')}
  </div>${settings ? delegationToggle(selected) : ''}
  ${board.tab === 'team' && selected.agents.length ? teamTools() : ''}</div>`;
  let contents;
  if (board.tab === 'messages') contents = messagesPanel(list);
  else if (board.tab === 'tasks') contents = (embedded && selected.delegation ?
    '<h2>Latest team</h2><p>Tasks follow the latest team in this conversation, regardless of the Coordinator selected in Team.</p>' : '') +
    tasksPanel(selected, tasks);
  else if (board.tab === 'usage') contents = usagePanel(list);
  else {
    const view = teamVisibility(selected.agents);
    contents = `${teamFilter(view)}<div class="org-viewport">${teamTree(selected, view)}</div>
      ${recentTasks(selected)}
      <div class="section-head">
        <h2>Latest messages</h2><button class="view-link" data-board="messages">View all${icon('ChevronRight', 13)}</button>
      </div>${messageList(list, true)}`;
  }
  const attention = board.tab === 'team' || board.tab === 'tasks' ? attentionPanel(selected, tasks) : '';
  return `<section id="board" aria-label="Session team">${tabs}${attention}${settings}${contents}</section>`;
}

function updateBoard(control) {
  const {board: tab, boardSelect: key, member} = control.dataset;
  if (tab) {
    board.tab = tab;
    if (!allowsAllSessions(tab)) board.all = false;
    board.member = member || '';
    board.peer = '';
  } else if (key === 'member') {
    board.member = control.value;
    board.peer = '';
  } else if (key === 'peer') {
    board.peer = control.value;
  }
  renderShell();
  $('#board').outerHTML = teamBoard();
  layoutTeam();
  const target = tab ? $(`.board-tabs [data-board="${tab}"]`) : $(`${control.localName}[data-board-select="${key}"]`);
  target.focus({preventScroll:true});
  target.scrollIntoView({block:'nearest'});
}
