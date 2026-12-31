'use strict';

const $ = selector => document.querySelector(selector);
const root = document.documentElement;
const embedded = root.dataset.source === 'mcp';
const live = embedded || root.dataset.source === 'snapshot';
const source = {status: 'Connecting', observed: null, scope: null, focus: null};
let threadPanel = false;
let frameRoute = '';
const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
const state = {
  wideChart: false, range: 1440, metric: 0,
  filter: '', actor: '', shown: 12, format: 'codex',
};
const navigation = [
  ['', 'LayoutGrid', 'Overview'], ['projects', 'Folders', 'Projects'],
  ['sessions', 'MessagesSquare', 'Sessions'], ['library', 'Library', 'Agent library'],
];
const formats = {codex: 'Codex', antigravity: 'Antigravity', 'claude-code': 'Claude Code'};
const fallback = ['coordinator', 'leader'].map((name, index) => ({
  name, description: index ? 'Own a delegated outcome and verify the work.' : 'Coordinate project requests and bring the team’s work together.',
}));
let library = {records: live ? [] : fallback, unexpected: [],
  note: live ? 'Waiting for the Orbit plugin.' : 'Sample profiles with unchecked file status.'};
const html = value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const titleCase = name => html(name[0]?.toUpperCase() + name.slice(1));
const path = project => project.path || (isMac ? '~/Projects/' : 'F:\\Project\\') + project.key;
const route = () => embedded ? frameRoute : location.hash.slice(1).replace(/^\//, '');
function url(page) {
  if (embedded) return '#/' + page;
  return location.pathname + '#/' + page;
}
const currentProject = () => projects.find(p => route() === 'project/' + p.key);
const currentSession = () => sessions.find(s => route() === 'session/' + s.id);
const projectSessions = project => sessions.filter(s => s.project === project && s.age < state.range);
const profileUrl = name => 'library/' + encodeURIComponent(name);

function currentView() {
  const area = route().split('/')[0];
  const active = ({project:'projects', session:'sessions'})[area] ?? area;
  return navigation.find(([page]) => page === active);
}

function sessionHeading() {
  if (route() && !currentProject() && !currentSession()) return '';
  const {choices, selected, project} = teamScope();
  const title = board.all ? 'All sessions' : selected?.title || (choices.length ? 'Select session' : project?.name);
  if (!title) return '';
  if (!choices.length) return `<b class="headline">${html(title)}</b>`;
  return `<button class="choose-team" data-menu="session" aria-controls="popover" aria-expanded="false"
      aria-label="Select session, ${html(title)}" title="${html(title)}">
    <b>${html(title)}</b>${icon('ChevronDown', 15)}</button>`;
}

function renderShell() {
  const view = currentView();
  const profile = currentProfile();
  const scope = profile ? `<b class="headline">${titleCase(profile.name)}</b>` : sessionHeading();
  const time = source.observed ? new Date(source.observed).toTimeString().slice(0,8) : '';
  const status = live ? source.status : 'Sample data';
  const hint = embedded && time ? status+' · Last updated '+time : status;
  const sample = view && view[0] !== 'library' ?
    `<button class="sample" data-menu="snapshot" data-status="${html(status)}" title="${html(hint)}" aria-label="${html(hint)}" aria-expanded="false">
      <span>${html(status)}</span>${embedded && time ? `<time>${time}</time>` : ''}
    </button>` : '';
  const shortcut = isMac ? '⌘K' : 'Ctrl+K';
  const header = $('#shell');
  header.classList.toggle('scoped', Boolean(scope));
  header.innerHTML = `
    <button class="view-picker" data-menu="views" aria-expanded="false" aria-label="${view?.[2] || 'Dashboard'}" title="Switch view">
      ${icon(view?.[1] || 'LayoutGrid', 17)}<span>${view?.[2] || 'Dashboard'}</span>${icon('ChevronDown', 14)}
    </button>
    ${scope}
    <div class="shell-actions">${sample}
      ${embedded ? `<button class="square" data-action="refresh" title="Refresh from Codex" aria-label="Refresh from Codex">${icon('Refresh',16)}</button>` : ''}
      <button data-action="search" class="square" aria-label="Search projects, sessions and agents" title="Search (${shortcut})" aria-haspopup="dialog">
        ${icon('Search', 17)}
      </button>
    </div>`;
}

function picker(label, symbol, menu) {
  return `<button class="picker" data-menu="${menu}" aria-expanded="false">
    ${icon(symbol, 15)}<span>${label}</span>${icon('ChevronDown', 14)}</button>`;
}

const timeFilter = () => picker(ranges[state.range], 'CalendarDays', 'range');
const projectPicker = p => picker(p ? html(p.name) : 'All projects', 'Folder', 'project');
const viewLink = (page, label) => `<a class="view-link" href="${url(page)}" aria-label="View all ${label}">View all${icon('ChevronRight', 13)}</a>`;
const eventLabel = type => `<span class="event ${type}">${icon(events[type][1], 13)}${events[type][0]}</span>`;

function filters(p) {
  return `<div class="filters">${projectPicker(p)}${timeFilter()}</div>`;
}

function projectData() {
  return projects.map(p => {
    const list = projectSessions(p);
    return {p, list, count: summarize(list, state.range, 1).totals[0]};
  }).sort((a,b) => b.count-a.count);
}

function projectPanel(detailed = false) {
  const head = detailed ? `<h1>All projects</h1>${timeFilter()}` : `<h2>Projects</h2>${viewLink('projects','projects')}`;
  return `<section class="ranking"><div class="section-head">${head}</div>
    ${projectData().map(({p, list, count}) =>
      `<a class="rank" href="${url('project/'+p.key)}">
        ${icon('Folder', 17)}
        <span class="info"><b>${html(p.name)}</b>
          ${detailed ? `<small>${html(path(p))}</small>` : ''}
          <small>${list.length} session${list.length === 1 ? '' : 's'}${detailed && list.length ? ' · '+ago(list[0].age) : ''}</small>
        </span>
        ${spark(list)}<span class="info total"><b>${count}</b><small>events</small></span>
      </a>`).join('')}</section>`;
}

function empty(title, message, action = '') {
  return `<div class="empty">${icon('Inbox', 26)}<h2>${title}</h2><p>${message}</p>${action}</div>`;
}

function sessionPanel(list, title = '', link = '') {
  const head = title ? `<div class="section-head"><h2>${title}</h2>${link}</div>` : '';
  const rows = list.map(s => `
    <a class="session-row" href="${url('session/'+s.id)}">
      <b>${html(s.title)}</b>
      <span class="meta">
        ${currentProject() ? '' : `<span>${html(s.project.name)}</span>`}
        <span title="${html(s.agents.map(a => a.name).join(', '))}">${icon('Bot', 14)}${s.agents.length}<span class="sr"> agent${s.agents.length === 1 ? '' : 's'}</span></span>
        ${eventLabel(s.last)}
      </span>
      <time title="${day(s.age)}, ${clock(s.age)}">${ago(s.age)}</time>
    </a>`).join('');
  return `<section aria-label="${title || 'Sessions'}">${head}
    ${rows || empty('No sessions in this range', 'Choose a longer time range or another project.')}
    </section>`;
}

function overview() {
  const list = sessions.filter(s => s.age < state.range);
  return `<h1 class="sr">Overview</h1>` + teamBoard() +
    '<h2 class="activity-heading">Project activity</h2>' + filters() + activityChart(list) +
    sessionPanel(list.slice(0, 5), 'Recent sessions', viewLink('sessions', 'sessions')) + projectPanel();
}

function sessionsPage() {
  const p = projects.find(project => project.key === state.filter);
  const list = sessions.filter(s => (!p || s.project === p) && s.age < state.range);
  return `<h1 class="sr">Sessions</h1>` + filters(p) + sessionPanel(list);
}

function eventFeed(list, limit = 8) {
  const rows = list.flatMap(s => s.log.filter(e => e.age < state.range).map(e => ({...e, session:s})))
    .sort((a,b) => a.age - b.age).slice(0, limit);
  return `<section><div class="section-head"><h2>Latest activity</h2></div>
    ${rows.map(e => `<a class="feed-row" href="${url('session/'+e.session.id)}">
      <span class="info"><b>${agentIcon(e.agent)}${html(e.agent.name)}</b>${eventLabel(e.type)}</span>
      <time>${clock(e.age, true)}</time></a>`).join('') || empty('No recent events', 'Try a longer time range.')}</section>`;
}

function projectPage(p) {
  const list = projectSessions(p);
  return `<h1 class="sr">${html(p.name)}</h1>` + teamBoard() +
    '<h2 class="activity-heading">Project activity</h2>' + filters(p) + activityChart(list) +
    sessionPanel(list,'Project sessions') + eventFeed(list);
}

function sessionPage(s) {
  const log = s.log.filter(e => !state.actor || e.agent.id === state.actor);
  const team = s.agents.map(a => {
    const count = s.log.filter(e => e.agent === a).length;
    return `<button class="person" data-actor="${a.id}" aria-pressed="${a.id === state.actor}" title="Filter by ${html(a.name)}">
      ${agentIcon(a, icon(state.actor === a.id ? 'Check' : 'Bot', 15))}${html(a.name)}<small>${count}<span class="sr"> event${count === 1 ? '' : 's'}</span></small></button>`;
  }).join('');
  const entries = log.slice(0, state.shown).map(e =>
    `<div class="log-row">
      <span class="info"><b>${agentIcon(e.agent)}${html(e.agent.name)}</b>${eventLabel(e.type)}</span>
      <span class="info"><time>${clock(e.age, true)}</time><small>${day(e.age)}</small></span>
    </div>`).join('');
  return `<h1 class="sr">${html(s.title)}</h1>
    ${teamBoard()}
    <section class="timeline"><div class="section-head"><h2>Activity timeline</h2>
      ${state.actor ? '<button class="view-link" data-actor="">Clear filter '+icon('X', 14)+'</button>' : '<small>'+log.length+' events</small>'}</div>
      <div class="people" role="group" aria-label="Filter timeline by agent">${team}</div>
      ${entries}${log.length > state.shown ? '<button class="more-log" data-action="more">Show more '+icon('ChevronDown', 15)+'</button>' : ''}
    </section>`;
}

function statusLabel(name, file) {
  const status = html(file?.status || 'Unchecked');
  return `<span class="file-status ${['Current', 'Valid'].includes(status) ? 'valid' : ''}">
    ${icon(['Current', 'Valid'].includes(status) ? 'CircleCheck' : 'CircleDashed', 15)}
    ${name}<small>${status}</small></span>`;
}

function libraryPage() {
  const profiles = library.records.map(profile =>
    `<a class="profile" href="${url(profileUrl(profile.name))}">
      <div class="detail-head">${icon('Bot', 17)}<h2>${titleCase(profile.name)}</h2>${icon('ChevronRight')}</div>
      <p>${html(profile.description)}</p>
      <div class="files">${Object.entries(formats).map(([key,label]) => statusLabel(label,profile.files?.[key])).join('')}</div>
    </a>`).join('');
  const extras = library.unexpected.map(path => `<p>Unexpected output · ${html(path)}</p>`).join('');
  return `<h1 class="sr">Agent library</h1>
    <p>${library.note ? html(library.note) : 'Saved Codex profiles and their generated files. File checks don’t confirm installation.'}</p>
    <button class="view-link request" data-action="request">${icon('Copy',15)} Copy creation request</button>
    <section>${profiles || empty('No saved agents yet', 'Save a Codex profile to see it here.')}</section>${extras}`;
}

function profilePage(profile) {
  const {name, description, files} = profile;
  const format = state.format;
  const file = files?.[format];
  const path = `dates/${format}/${name}.${format === 'codex' ? 'toml' : 'md'}`;
  return `<h1 class="sr">${titleCase(name)}</h1><p>${html(description)}</p>
    <button class="view-link request" data-action="request">${icon('Copy',15)} Copy revision request</button>
    <section class="profile-view">
      <div class="format-list">${Object.entries(formats).map(([key, label]) =>
        `<button data-format="${key}" aria-pressed="${key === format}">${statusLabel(label,files?.[key])}</button>`).join('')}</div>
      <div class="file-path">${icon('FileText', 15)}<span>${html(path)}</span>
        ${file?.text ? `<button class="square" data-action="source" aria-label="Copy file contents" title="Copy file contents">${icon('Copy')}</button>` : ''}</div>
      ${!file ? `<p>${html(library.note)}</p>` :
        file.text ? `<pre>${html(file.text)}</pre>` : file.status === 'Missing' ? '<p>This file is missing.</p>' :
        '<p>Profile contents are private. Request a local snapshot with profile text to inspect this file.</p>'}
      ${file?.extra ? `<h2>Platform addition</h2><pre>${html(file.extra)}</pre>` : ''}
    </section>`;
}

function currentProfile() {
  return library.records.find(p => route() === profileUrl(p.name));
}

function pageContent() {
  if (live && !source.observed && !route().startsWith('library')) {
    return empty(source.status === 'Offline' ? 'Activity unavailable' : 'Connecting to Codex',
      'Run Orbit in a local Codex workspace to load the team.');
  }
  switch (route()) {
    case '': return overview();
    case 'projects': return projectPanel(true);
    case 'sessions': return sessionsPage();
    case 'library': return libraryPage();
  }
  if (currentProject()) return projectPage(currentProject());
  if (currentSession()) return sessionPage(currentSession());
  if (currentProfile()) return profilePage(currentProfile());
  return empty('Record unavailable', 'This link doesn’t match a project, session or saved profile.',
    `<a class="view-link" href="${url('')}">Back to overview</a>`);
}

function renderPage() {
  $('#main').innerHTML = pageContent();
  layoutTeam();
  bindChart();
  document.title = ($('#main h1')?.textContent || 'Unavailable') + ' · Orbit';
}

function navigate() {
  closeMenu();
  $('#dialog').close();
  resetBoard();
  Object.assign(state, {filter:'', actor:'', shown:12, wideChart:false, format:'codex'});
  renderShell();
  renderPage();
  window.scrollTo(0, 0);
  $('#main').focus({preventScroll:true});
}

function menuContent(kind) {
  if (kind === 'session') return sessionMenu();
  if (kind === 'views') {
    const view = currentView();
    return `<nav aria-label="Dashboard views">${navigation.map(([page, glyph, label]) =>
      `<a href="${url(page)}" ${view?.[0] === page ? 'aria-current="true"' : ''}>
        ${icon(glyph)}${label}${view?.[0] === page ? icon('Check') : ''}</a>`).join('')}</nav>`;
  }
  const choice = (value, label, active, art = '') =>
    `<button data-option="${value}" aria-pressed="${active}">${art}${label}${active ? icon('Check') : ''}</button>`;
  if (kind === 'project') {
    const selected = currentProject()?.key || state.filter;
    return choice('', 'All projects', !selected, icon('Folders')) +
      projects.map(p => choice(p.key,html(p.name),selected === p.key,icon('Folder'))).join('');
  }
  if (kind === 'range') return Object.entries(ranges).map(([mins,label]) => choice(mins,label,state.range === +mins)).join('');
  if (kind === 'snapshot' && live) return `<h3>Orbit ${html(root.dataset.version)} · ${source.status}</h3>
    <p>${source.observed ? 'Collected ' + new Date(source.observed).toLocaleString() : 'No snapshot received.'}</p>
    <p>${source.status === 'Stale' ? 'Showing the last successful reading. Retrying automatically.' :
      source.status === 'Partial' ? source.partialReason :
      embedded ? 'Checks every 10 seconds while visible.' : 'Run Orbit again for a new snapshot.'}</p>
    <p>Coordinator labels the main thread by convention. Context is estimated from the last request.${embedded ? ' Select a Native subagent for updates or expand a Session Worker for message counts.' : ''}</p>`;
  if (kind === 'snapshot') return `<h3>Demo snapshot</h3><p>Dec 30, 2026 · 18:00</p>
    <p>Teams, models, effort, context, token counts, messages and activity are illustrative. No Codex conversations are connected.</p>`;
  return '';
}

function sessionMenu() {
  const {direct, project, selected} = teamScope();
  const folder = project || selected?.project;
  const rootLink = folder ? `<a class="folder-link" href="${url('project/'+folder.key)}" title="${html(path(folder))}">
    ${icon('Folder', 14)}<span>${html(folder.name)}</span></a>` : '';
  const open = selected && !direct && !board.all ?
    `<a class="view-link" href="${url('session/'+selected.id)}">Open session ${icon('ChevronRight', 13)}</a>` : '';
  const copyId = selected && !board.all ?
    `<button data-action="link" aria-label="Copy session ID" title="Copy ${selected.id}">${shortId(selected.id)}${icon('Copy', 13)}</button>` : '';
  return `<div class="session-context">${rootLink}${copyId}${open}</div>
    <div class="query">${icon('Search',16)}
      <input type="search" aria-label="Search sessions" placeholder="Search sessions or IDs" autocomplete="off">
    </div><div class="session-options" role="group" aria-label="Sessions"></div>`;
}

function bindSessionMenu(pop) {
  const {choices, direct, selected} = teamScope();
  const input = pop.querySelector('input');
  const results = pop.querySelector('.session-options');
  const current = board.all ? '*' : selected?.id;
  function update() {
    results.innerHTML = sessionRows(choices, input.value, current, !direct && allowsAllSessions(board.tab));
    results.scrollTop = 0;
  }
  input.oninput = update;
  input.onkeydown = e => {
    if (e.isComposing) return;
    if (e.key === 'Enter' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      e.stopPropagation();
      const item = results.querySelector(e.key === 'ArrowUp' ? 'button:last-child' : 'button');
      if (e.key === 'Enter') item?.click();
      else item?.focus();
    }
  };
  update();
}

function closeMenu(returnFocus = false) {
  const anchor = $('[data-menu][aria-expanded="true"]');
  if (anchor) anchor.setAttribute('aria-expanded','false');
  if (returnFocus) anchor?.focus();
  $('#popover').hidden = true;
}

let menuScrollY;
function openMenu(anchor, keyboard = false) {
  const same = anchor.getAttribute('aria-expanded') === 'true';
  closeMenu();
  if (same) return;
  const pop = $('#popover');
  pop.dataset.kind = anchor.dataset.menu;
  pop.innerHTML = menuContent(anchor.dataset.menu);
  if (pop.dataset.kind === 'session') bindSessionMenu(pop);
  anchor.setAttribute('aria-expanded','true');
  pop.hidden = false;
  menuScrollY = window.scrollY;
  const box = anchor.getBoundingClientRect();
  const above = box.bottom + pop.offsetHeight + 16 > innerHeight && box.top > pop.offsetHeight;
  const left = ['views','project','session'].includes(pop.dataset.kind) ? box.left : box.right - pop.offsetWidth;
  pop.style.left = Math.max(10,Math.min(innerWidth - pop.offsetWidth - 10,left))+'px';
  pop.style.top = Math.max(8, Math.min(innerHeight - pop.offsetHeight - 8, above ? box.top - pop.offsetHeight - 8 : box.bottom + 8))+'px';
  if (pop.dataset.kind === 'session') pop.querySelector('input').focus({preventScroll:true});
  else if (keyboard) pop.querySelector('button, a')?.focus({preventScroll:true});
}

function choose(option) {
  const kind = $('#popover').dataset.kind;
  closeMenu(true);
  if (kind === 'session') {
    if (currentSession()) {
      if (option !== currentSession().id) go('session/'+option);
      return;
    }
    selectSession(option);
    renderShell();
  }
  if (kind === 'project') {
    if (route() === 'sessions') state.filter = option;
    else return go(option ? 'project/'+option : '');
  }
  if (kind === 'range') state.range = +option;
  renderPage();
  $(`[data-menu="${kind}"]`)?.focus({preventScroll:true});
}

function openSearch() {
  closeMenu();
  const dialog = $('#dialog');
  dialog.setAttribute('aria-label', 'Search');
  dialog.innerHTML = `<div class="query">${icon('Search',21)}
    <input autofocus placeholder="Search dashboard…" aria-label="Search" autocomplete="off">
    <button class="square" aria-label="Close" data-action="close">${icon('X')}</button></div>
    <div class="results"></div>`;
  const input = dialog.querySelector('input');
  function results() {
    const query = input.value.trim().toLowerCase();
    const items = [
      ...projects.map(p => [p.name, 'Project', 'project/'+p.key, icon('Folder')]),
      ...library.records.map(p => [p.name, 'Profile', profileUrl(p.name), icon('Bot')]),
      ...sessions.map(s => [s.title, s.project.name+' · '+shortId(s.id), 'session/'+s.id, icon('MessageSquare')]),
    ];
    $('.results').innerHTML = items.filter(([title,kind]) => (title+' '+kind).toLowerCase().includes(query))
      .map(([label,kind,page,symbol]) =>
        `<a href="${url(page)}">${symbol}<span>${html(label)}</span><small>${html(kind)}</small></a>`).join('') ||
      empty('No matches','Try a project name or session ID.');
    $('.results').scrollTop = 0;
  }
  results();
  input.oninput = results;
  dialog.onkeydown = e => {
    const entries = Array.from(dialog.querySelectorAll('a'));
    if (e.key === 'Enter' && document.activeElement === input) entries[0]?.click();
    if (['ArrowDown','ArrowUp'].includes(e.key)) {
      e.preventDefault();
      const pos = entries.indexOf(document.activeElement) + (e.key === 'ArrowDown' ? 1 : -1);
      (entries[pos] || input).focus();
    }
  };
  dialog.showModal();
  input.focus();
}

let dismiss;
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    $('#notice').textContent = 'Copied to clipboard';
    clearTimeout(dismiss);
    dismiss = setTimeout(() => { $('#notice').textContent = ''; }, 1800);
  } catch {
    const dialog = $('#dialog');
    dialog.setAttribute('aria-label','Copy manually');
    dialog.innerHTML = `<div class="query">Copy the selected text<button data-action="close" class="square" aria-label="Close">${icon('X')}</button></div>
      <textarea readonly>${html(text)}</textarea>`;
    dialog.onkeydown = null;
    dialog.showModal();
    dialog.querySelector('textarea').select();
  }
}

function go(page) {
  if (embedded) frameRoute = page;
  else history.pushState(null, '', url(page));
  navigate();
}

function act(button) {
  const {action, option, menu, metric, actor, format} = button.dataset;
  if (button.dataset.policy) return changePolicy(button);
  if (action === 'agent' || button.dataset.attentionAgent) return openAgent(button);
  if (button.dataset.attentionTask) return openTask(button);
  if (action === 'agent-back') return $('#agent-view').close();
  if (action === 'agent-refresh') return readAgent();
  if (action === 'agent-older') return readAgent(viewer.before);
  if (menu) return openMenu(button, button.matches(':focus-visible'));
  if (button.dataset.layout || button.dataset.zoom) return layoutTeam(button);
  if (button.dataset.board || button.dataset.boardSelect) return updateBoard(button);
  if (action === 'inactive') {
    teamPreferences.showInactive = !teamPreferences.showInactive;
    refreshPage();
    return layoutTeam();
  }
  if (option !== undefined) return choose(option);
  if (action === 'refresh') return requestRefresh();
  if (action === 'search') return openSearch();
  if (action === 'close') return $('#dialog').close();
  if (action === 'source') return copy(currentProfile().files[state.format].text);
  if (action === 'link') {
    closeMenu(true);
    return copy(teamScope().selected.id);
  }
  if (action === 'request') return copy(currentProfile() ?
    `Revise the ${currentProfile().name} profile to [describe the change]. Update the Codex source, rebuild both adaptations, and check them. Leave installation separate.` :
    'Create a profile for [role] to [goal]. Include [preferences and limits]. Build and check both adaptations without installing it.');
  if (action === 'more') state.shown += 16;
  if (action === 'expand') state.wideChart = !state.wideChart;
  if (actor !== undefined) { state.actor = actor === state.actor ? '' : actor; state.shown = 12; }
  if (format) state.format = format;
  if (metric !== undefined) state.metric = +metric;
  renderPage();
  const query = metric !== undefined ? 'metric' : actor !== undefined ? 'actor' : format ? 'format' : 'action';
  const next = $(`[data-${query}="${button.dataset[query]}"]`);
  next?.focus({preventScroll:true});
}

document.addEventListener('error', e => {
  if (e.target.matches?.('.agent-icon img')) e.target.remove();
}, true);

document.addEventListener('change', e => {
  if (e.target.dataset.policy === 'coordinator') return changePolicy(e.target);
  if (e.target.matches('select[data-board-select]')) updateBoard(e.target);
});

document.addEventListener('input', e => {
  if (e.target.closest('#delegation')) editPolicy(e.target);
});

document.addEventListener('click', e => {
  if (e.target.closest('#project-form')) return;
  if (e.target === $('#dialog')) return $('#dialog').close();
  if (!e.target.closest('#popover,[data-menu]')) closeMenu();
  const link = e.target.closest('a');
  if (link) {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || link.target) return;
    e.preventDefault();
    if (link.classList.contains('skip')) return $('#main').focus();
    const page = link.getAttribute('href').split('#/')[1] || '';
    if (page !== route()) go(page);
    else { $('#dialog').close(); closeMenu(true); }
    return;
  }
  const button = e.target.closest('button');
  if (button) act(button);
});

document.addEventListener('keydown', e => {
  if (viewer) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (!$('#dialog').open) openSearch();
  }
  if (e.isComposing) return;
  if (e.key === 'Escape') closeMenu(true);
  if (!$('#popover').hidden && ['ArrowDown', 'ArrowUp'].includes(e.key)) {
    const options = [...$('#popover').querySelectorAll('input,button:enabled,a')];
    if (options.length) {
      e.preventDefault();
      const i = options.indexOf(document.activeElement);
      const next = e.key === 'ArrowDown' ? i + 1 : (i < 0 ? -1 : i - 1);
      options[(next + options.length) % options.length].focus();
    }
  }
  if (e.key === 'Tab' && !$('#popover').hidden && !e.target.closest('#popover')) closeMenu();
});

document.addEventListener('focusin', e => {
  if (!e.target.closest('#popover,[data-menu]')) closeMenu();
});
window.addEventListener('resize', () => {
  closeMenu();
  layoutTeam();
});
window.addEventListener('scroll', () => {
  if (window.scrollY !== menuScrollY && $('#main [data-menu][aria-expanded="true"]')) closeMenu();
});
window.addEventListener('popstate', navigate);

function refreshPage() {
  const open = [...document.querySelectorAll('.node[open]')].map(n => n.dataset.id);
  const scroll = $('.org-viewport')?.scrollLeft;
  const focus = document.activeElement;
  const ref = focus.closest('.node')?.dataset.id;
  const attention = ['attentionAgent','attentionTask','taskId','member'].find(k =>
    !ref && Object.hasOwn(focus.dataset, k));
  const position = attention && focus.getBoundingClientRect();
  const controls = ['board','layout','zoom','metric','actor','boardSelect','menu','action','policy','setting'];
  const key = controls.find(k => Object.hasOwn(focus.dataset, k));
  renderPage();
  for (const node of document.querySelectorAll('.node')) node.open = open.includes(node.dataset.id);
  if (scroll !== undefined && $('.org-viewport')) $('.org-viewport').scrollLeft = scroll;
  if (attention) {
    // A task ID can recur across sessions and in both assignment and blocked links.
    const next = [...document.querySelectorAll('[data-session]')].find(b =>
      b.dataset.session === focus.dataset.session && b.dataset[attention] === focus.dataset[attention] &&
      b.dataset.assigned === focus.dataset.assigned);
    const target = next || $('.board-tabs [aria-pressed="true"]') || $('#main');
    target.focus({preventScroll:true});
    if (position.bottom > 0 && position.top < innerHeight) target.scrollIntoView({block:'nearest'});
  } else if (ref) {
    const node = [...document.querySelectorAll('.node')].find(n => n.dataset.id === ref);
    node?.querySelector(focus.localName)?.focus({preventScroll:true});
  } else if (key && !focus.isConnected) {
    const next = [...document.querySelectorAll('#main button, #main select')].find(b =>
      b.localName === focus.localName && b.dataset[key] === focus.dataset[key] &&
      b.dataset.model === focus.dataset.model);
    next?.focus({preventScroll:true});
  }
}

function loadDashboard(data, scope) {
  applyActivity(data, data.observed);
  source.historyUnavailable = Boolean(data.historyUnavailable);
  source.focus = data.focus;
  source.observed = data.observed;
  source.scope = scope;
  source.status = data.partial ? 'Partial' : embedded ? 'Live' : 'Snapshot';
  source.partialReason = [
    data.historyUnavailable && 'Activity history is unavailable.',
    data.tasksUnavailable && 'Task data is unavailable.',
    data.sessionsUnavailable && 'Session Worker activity is unavailable.',
  ].filter(Boolean).join(' ') || 'Some data is unavailable.';
  library = data.library;
  renderShell();
  refreshPage();
}

function chooseProject(note) {
  source.status = 'Select project';
  document.title = 'Orbit';
  renderShell();
  $('#main').innerHTML = `<form id="project-form">
    <h1>Open a local project</h1>
    <p>${html(note)}</p>
    <label>Project directory<input required autocomplete="off" placeholder="Absolute path"></label>
    <button type="submit">Open project</button></form>`;
  $('#project-form input').value = source.scope?.project || '';
  $('#project-form').onsubmit = event => {
    event.preventDefault();
    const project = $('#project-form input').value.trim();
    if (!project || pending) return;
    source.scope = {project};
    requestRefresh();
  };
}

function unavailable() {
  if (threadPanel && !source.observed && source.scope) return chooseProject('Unable to read this project. Check the directory and local Codex index.');
  source.status = source.observed ? 'Stale' : 'Offline';
  if (source.observed && interacting()) return;
  renderShell();
  if (!source.observed) renderPage();
  else if ($('#board')) refreshPage();
}

// MCP Apps communicates with the embedding host. A snapshot has no bridge.
let requestId = 0;
let viewer;
let policyRequest;

function openAgent(button) {
  if (viewer || !embedded) return;
  const {session, attentionAgent, agent = attentionAgent} = button.dataset;
  const selected = teamScope().selected;
  const member = selected?.agents.find(a => a.id === agent && a.parentId !== null);
  if (!member || selected.id !== session || member.runtime === 'session') return;
  const pane = $('#agent-view');
  const {scrollX, scrollY} = window;
  const back = attentionAgent && board.tab === 'tasks' ? 'Tasks' : 'Team';
  viewer = {session, agent, pane};
  pane.innerHTML = `<header>
    <button class="view-link" data-action="agent-back" autofocus>${icon('ChevronRight', 15)} ${back}</button>
    <b>${html(member.name)}</b>
    <button class="square" data-action="agent-refresh" title="Refresh updates" aria-label="Refresh updates">${icon('Refresh',16)}</button>
  </header>
  <section class="agent-feed">
    <code class="agent-path">${html(member.agentPath || member.id)}</code>
    <p role="status">Loading updates…</p>
    <button class="view-link" data-action="agent-older" hidden>Show earlier updates</button>
    <div class="agent-entries"></div>
  </section>`;
  pane.onclose = () => {
    clearTimeout(viewer.timer);
    viewer = null;
    pane.replaceChildren();
    if (button.isConnected && teamScope().selected?.id === session) {
      button.focus({preventScroll:true});
      window.scrollTo(scrollX, scrollY);
    }
    scheduleRefresh();
  };
  pane.showModal();
  readAgent();
}

function openTask(button) {
  const {session, attentionTask: taskId} = button.dataset;
  const {selected} = teamScope();
  if (!embedded || viewer || !selected || selected.id !== session || selected.tasksUnavailable ||
      !selected.tasks?.some(task => task.id === taskId)) return;
  if (board.tab !== 'tasks') updateBoard($('.board-tabs [data-board="tasks"]'));
  const target = [...document.querySelectorAll('[data-task-id]')].find(row => row.dataset.taskId === taskId);
  target?.focus({preventScroll:true});
  target?.scrollIntoView({block:'nearest'});
}

function readAgent(before) {
  if (!viewer || viewer.request) return;
  const {session, agent, pane} = viewer;
  clearTimeout(viewer.timer);
  const id = ++requestId;
  viewer.request = {id, before};
  pane.querySelector('[data-action="agent-refresh"]').disabled = true;
  viewer.timer = setTimeout(() => finishAgentRead(null), 10000);
  window.parent.postMessage({jsonrpc:'2.0', id, method:'tools/call',
    params:{name:'orbit_agent_context', arguments:before ? {session, agent, before} : {session, agent}}}, '*');
}

function finishAgentRead(data) {
  const {session, agent, pane, request} = viewer;
  clearTimeout(viewer.timer);
  viewer.request = null;
  pane.querySelector('[data-action="agent-refresh"]').disabled = false;
  const status = pane.querySelector('[role="status"]');
  const entries = pane.querySelector('.agent-entries');
  const feed = pane.querySelector('.agent-feed');
  if (data?.session !== session || data.agent !== agent || !Array.isArray(data.messages)) {
    status.textContent = 'Could not load updates. Try refreshing.';
  } else {
    const rows = data.messages.map(m => `<article>
      <small>${m.phase === 'final_answer' ? 'Reply' : 'Progress'} · ${html(new Date(m.at).toLocaleString())}</small>
      <div>${html(m.text)}</div></article>`).join('');
    const height = feed.scrollHeight;
    const follow = !entries.children.length || height - feed.clientHeight - feed.scrollTop < 32;
    if (request.before) entries.insertAdjacentHTML('afterbegin', rows);
    else if (viewer.latest !== rows) entries.innerHTML = rows;
    viewer.latest = request.before ? null : rows;
    viewer.before = data.before;
    pane.querySelector('[data-action="agent-older"]').hidden = !data.before;
    status.textContent = entries.children.length ? '' : 'No visible updates from this agent yet.';
    if (request.before) feed.scrollTop += feed.scrollHeight - height;
    else if (follow) feed.scrollTop = feed.scrollHeight;
    if (request.before) return; // Keep older messages in view until a manual refresh.
  }
  viewer.timer = setTimeout(() => {
    if (!document.hidden && inView) readAgent();
  }, refreshMs);
}

let pending;
let initialized = false;
const refreshMs = 10000;
let refreshTimer;
let inView = true;

function interacting() {
  return Boolean(viewer || policyRequest) || $('#dialog').open || !$('#popover').hidden || $('.plot:focus-visible') ||
    document.activeElement?.matches(':is(input, textarea, select:open)');
}

function scheduleRefresh(delay = refreshMs) {
  clearTimeout(refreshTimer);
  if (!embedded || (!source.observed && source.status !== 'Offline') || pending || document.hidden || !inView) return;
  refreshTimer = setTimeout(() => {
    if (document.hidden || !inView) return;
    if (interacting()) return scheduleRefresh(1000);
    requestRefresh();
  }, delay);
}

function visibilityChanged() {
  if (viewer) {
    if (!document.hidden && inView && viewer.latest !== null) readAgent();
    return;
  }
  const age = Math.max(0, Date.now() - source.observed);
  scheduleRefresh(Math.max(0, refreshMs - age));
}

function finishRequest() {
  clearTimeout(pending.timer);
  pending = null;
  const button = $('[data-action="refresh"]');
  if (button) button.disabled = false;
}

function request(method, params) {
  if (pending) return;
  const id = ++requestId;
  pending = {id, method, timer: setTimeout(() => {
    finishRequest();
    unavailable();
    scheduleRefresh();
  }, 15000)};
  window.parent.postMessage({jsonrpc: '2.0', id, method, params}, '*');
}

function requestRefresh() {
  if (!embedded || pending || policyRequest) return;
  clearTimeout(refreshTimer);
  $('[data-action="refresh"]').disabled = true;
  if (!initialized) return initialize();
  request('tools/call', source.scope
    ? {name: 'orbit_get_dashboard', arguments: source.scope}
    : {name: 'orbit_open_panel', arguments: {}});
}

function initialize() {
  request('ui/initialize', {protocolVersion:'2026-01-26',
    appInfo:{name:'orbit',version:root.dataset.version}, appCapabilities:{}});
}

function startBridge() {
  document.addEventListener('visibilitychange', visibilityChanged);
  if ('IntersectionObserver' in window) {
    // An inline widget can scroll off-screen while the conversation stays visible.
    const observer = new IntersectionObserver(entries => {
      inView = entries[entries.length - 1].isIntersecting;
      visibilityChanged();
    });
    observer.observe(root);
  }
  window.addEventListener('message', event => {
    const rpc = event.data;
    if (event.source !== window.parent || rpc?.jsonrpc !== '2.0') return;
    if (policyRequest && rpc.id === policyRequest.id && !rpc.method) {
      return finishPolicySave(rpc.result, rpc.error?.code);
    }
    if (viewer?.request && rpc.id === viewer.request.id && !rpc.method) {
      return finishAgentRead(rpc.result?._meta?.agentContext);
    }
    let result, scope;
    if (rpc.method === 'ui/notifications/tool-result') {
      // Host notifications have no request ID. Only use one to bootstrap the view.
      if (pending?.method === 'tools/call' || source.observed || source.scope || threadPanel) return;
      result = rpc.params;
    } else if (pending && rpc.id === pending.id && !rpc.method) {
      const {method} = pending;
      finishRequest();
      if (method === 'ui/initialize') {
        if (rpc.error) {
          unavailable();
          return scheduleRefresh();
        }
        initialized = true;
        window.parent.postMessage({jsonrpc:'2.0', method:'ui/notifications/initialized', params:{}}, '*');
        if (source.observed || source.status === 'Offline') visibilityChanged();
        return;
      }
      scope = source.scope;
      result = rpc.result;
    } else return;
    try {
      // Keep an open picker or search intact if interaction began in flight.
      if (source.observed && interacting()) return;
      if (result?._meta?.chooseProject) {
        threadPanel = true;
        return chooseProject('Codex did not identify a local workspace for this conversation.');
      }
      if (!source.scope && result?._meta?.scope?.project) source.scope = result._meta.scope;
      if (!result?._meta?.orbit || result.isError) return unavailable();
      if (result._meta.panel) threadPanel = true;
      loadDashboard(result._meta.orbit, scope || result._meta.scope);
    } catch {
      unavailable();
    } finally {
      scheduleRefresh();
    }
  });
  initialize();
}

if (root.dataset.source === 'snapshot') {
  loadDashboard(JSON.parse($('#orbit-data').textContent), null);
} else {
  renderShell();
  renderPage();
  if (embedded) startBridge();
}
