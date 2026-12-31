// Team views use session-scoped instance IDs. Reporting lines and message
// directions are independent, since peers can talk without delegating work.
const defaultBoard = {tab: 'team', selection: '', all: false, member: '', peer: ''};
const board = {...defaultBoard};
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
  narrow: {view: 'list', zoom: 'fit'},
  wide: {view: 'tree', zoom: 'fit'},
};

function teamLayout(width) {
  return width >= 900 ? teamLayouts.wide : teamLayouts.narrow;
}

function treeScale(mode, available, natural, action) {
  const fit = Math.max(1, Math.min(100, Math.floor(100 * available / natural)));
  if (action === 'fit') mode.zoom = 'fit';
  if (action === 'reset') mode.zoom = 100;
  if (action === 'in' || action === 'out') {
    const current = mode.zoom === 'fit' ? fit : mode.zoom;
    mode.zoom = Math.min(160, Math.max(20, current + (action === 'in' ? 10 : -10)));
  }
  return mode.zoom === 'fit' ? fit : mode.zoom;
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

function teamTree(session) {
  const {agents, messages} = session;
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
    const total = tokens(agent);
    const sent = messages.filter(m => m.from === agent.id).length;
    const received = messages.filter(m => m.to === agent.id).length;
    return `<li>
      <details class="node" data-id="${html(agent.id)}">
        <summary>
          <span class="node-marker">${agentIcon(agent, icon(reports.length ? 'GitBranch' : 'Bot', 15))}</span>
          <span class="node-body">
            <span class="node-name"><b>${html(agent.name)}</b>${icon('ChevronDown', 13)}
              <small>${total === null ? 'Tokens unavailable' : shortNumber.format(total) + ' tokens'}</small></span>
            ${agent.task ? `<span class="node-task">${html(agent.task)}</span>` : ''}
            <small>${html(agent.model || 'Model unavailable')}<span class="effort">${agent.effort ? html(agent.effort)+' effort' : 'Effort unavailable'}</span></small>
            ${contextMeter(agent)}
          </span>
        </summary>
        <div class="node-details">
          ${agent.task ? `<p>${html(agent.task)}</p>` : ''}
          <b>${number(total)}${total === null ? '' : ' tokens'}</b>
          ${tokenDetail(agent)}
          <button class="view-link" data-board="messages" data-member="${html(agent.id)}">
            ${sent} sent · ${received} received ${icon('ChevronRight', 13)}</button>
        </div>
      </details>
      ${reports.length ? `<ul>${reports.map(child => node(child)).join('')}</ul>` : ''}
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

function messageList(list, preview = false) {
  const rows = list.flatMap(session => session.messages.map(message => ({session, message})))
    .filter(({message: m}) => [board.member, board.peer].every(id => !id || m.from === id || m.to === id))
    .sort((a,b) => a.message.age - b.message.age);
  if (!rows.length) return '<p class="no-messages">No messages recorded for this selection.</p>';
  const visible = preview ? rows.slice(0, 2) : rows;
  return visible.map(({session, message: m}) => {
    const name = id => {
      const agent = session.agents.find(a => a.id === id);
      return agentIcon(agent) + html(agent?.name || 'Unknown agent');
    };
    return `<article class="message">
      ${board.all ? sessionLink(session) : ''}
      <div class="message-line"><b>${name(m.from)} <span>→</span> ${name(m.to)}</b>
        <time>${board.all ? day(m.age)+' · ' : ''}${clock(m.age, true)}</time></div>
      <p><span>${html(m.kind)}</span> ${html(m.summary || 'Body not collected')}</p>
    </article>`;
  }).join('');
}

function messagesPanel(list) {
  const agents = list.flatMap(s => s.agents.map(a => ({...a, session: s})));
  const member = agents.find(a => a.id === board.member);
  const picker = (key, label, options) =>
    `<label class="agent-picker"><span>${key === 'member' ? 'Participant' : 'With'}</span>
      <select data-board-select="${key}" ${options.length ? '' : 'disabled'}>
        <option value="">${label}</option>
        ${options.map(a => `<option value="${html(a.id)}" ${a.id === board[key] ? 'selected' : ''}>
          ${board.all ? shortId(a.session.id)+' · ' : ''}${html(a.name)}</option>`).join('')}
      </select></label>`;
  const peers = member ? agents.filter(a => a.session === member.session && a.id !== member.id) : [];
  return `<div class="message-filters">${picker('member', 'All agents', agents)}${picker('peer', 'Anyone', peers)}</div>
    ${messageList(list)}`;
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
    <div class="section-head"><b>${agentIcon(agent)}${html(agent.name)}</b><b>${number(total)}${total === null ? '' : ' tokens'}</b></div>
    ${contextMeter(agent)}${tokenDetail(agent)}
  </article>`).join('')}`;
}

function teamBoard() {
  const project = currentProject();
  const direct = currentSession();
  const choices = project ? sessions.filter(s => s.project === project) : sessions;
  const pin = board.selection || (live ? source.focus : project?.demo || 's-42');
  const selected = direct || choices.find(s => s.id === pin);
  const options = choices.map(s => `<option value="${s.id}" ${!board.all && s === selected ? 'selected' : ''}>${html(s.project.name)} · ${shortId(s.id)} · ${html(s.title)}</option>`).join('');
  if (!selected && !choices.length) return empty('No observed sessions', 'Waiting for local Codex activity.');
  if (!selected) return `<section id="board"><label class="agent-picker">Choose a session to view its team
    <select data-board-select="selection" aria-label="Select session"><option value="" disabled selected>Choose a session…</option>${options}</select>
    </label></section>`;
  const list = board.all ? choices : [selected];
  const scopeAction = board.tab === 'team' ?
    `<a class="view-link" href="${url('session/'+selected.id)}">Open session ${icon('ChevronRight', 13)}</a>` :
    `<button class="view-link" data-board-select="selection" value="${board.all ? selected.id : '*'}">
      ${board.all ? 'Back to session' : 'All sessions'}${icon('ChevronRight', 13)}</button>`;
  const scope = direct ? '' : `<div class="board-scope">
    <div class="section-head">
      <small>${icon('Folder', 14)}${html(board.all ? (project?.name || 'All projects') : selected.project.name+' · '+shortId(selected.id))}</small>
      ${scopeAction}
    </div>
    <label class="choose-team">
      <b>${board.all ? 'All sessions' : html(selected.title)}</b>${icon('ChevronDown', 15)}
      <select aria-label="Select session" data-board-select="selection">
        ${board.tab === 'team' ? '' : `<option value="*" ${board.all ? 'selected' : ''}>All sessions</option>`}
        ${options}
      </select>
    </label>
  </div>`;
  const tab = (key, label, count) => `<button data-board="${key}" aria-pressed="${board.tab === key}">
    ${label}${count === undefined ? '' : `<small>${count}</small>`}</button>`;
  const tabs = `<div class="board-bar"><div class="board-tabs" role="group" aria-label="Agent views">
    ${tab('team','Team',board.all ? undefined : selected.agents.length)}
    ${tab('messages','Messages',list.reduce((n,s) => n+s.messages.length, 0))}
    ${tab('usage','Usage')}
  </div>${board.tab === 'team' && selected.agents.length ? teamTools() : ''}</div>`;
  let contents;
  if (board.tab === 'messages') contents = messagesPanel(list);
  else if (board.tab === 'usage') contents = usagePanel(list);
  else contents = `<div class="org-viewport">${teamTree(selected)}</div><div class="section-head">
    <h2>Latest messages</h2><button class="view-link" data-board="messages">View all${icon('ChevronRight', 13)}</button>
    </div>${messageList(list, true)}`;
  return `<section id="board" aria-label="Session team">${scope}${tabs}${contents}</section>`;
}

function updateBoard(control) {
  const {board: tab, boardSelect: key, member} = control.dataset;
  if (tab) {
    board.tab = tab;
    if (tab === 'team') board.all = false;
    board.member = member || '';
    board.peer = '';
  } else if (key === 'selection') {
    board.all = control.value === '*';
    if (!board.all) board.selection = control.value;
    board.member = board.peer = '';
  } else if (key === 'member') {
    board.member = control.value;
    board.peer = '';
  } else if (key === 'peer') {
    board.peer = control.value;
  }
  $('#board').outerHTML = teamBoard();
  layoutTeam();
  const target = tab ? $(`.board-tabs [data-board="${tab}"]`) : $(`${control.localName}[data-board-select="${key}"]`);
  target.focus({preventScroll:true});
  target.scrollIntoView({block:'nearest'});
}
