'use strict';

const $ = selector => document.querySelector(selector);
const root = document.documentElement;
const localFile = location.protocol === 'file:';
const params = new URLSearchParams(location.search);
const prefersLess = matchMedia('(prefers-reduced-motion: reduce)');
const state = {
  style: params.get('style') === 'graphite' ? 'graphite' : 'glass',
  platform: ['mac', 'win'].includes(params.get('os')) ? params.get('os') : 'auto',
  reduce: false, collapsed: false, wideChart: false, range: 1440, metric: 0,
  filter: '', actor: '', shown: 12, format: 'codex',
};
const navigation = [
  ['', 'LayoutGrid', 'Overview'], ['projects', 'Folders', 'Projects'],
  ['sessions', 'MessagesSquare', 'Sessions'], ['library', 'Library', 'Agent library'],
];
const platforms = {auto: 'Auto', win: 'Windows', mac: 'macOS'};
const formats = {codex: 'Codex', antigravity: 'Antigravity', 'claude-code': 'Claude Code'};
const fallback = ['coordinator', 'leader'].map((name, index) => ({
  name, description: index ? 'Own a delegated outcome and verify the work.' : 'Coordinate project requests and bring the team’s work together.',
}));
let library = {records: fallback, unexpected: []};
const html = value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const titleCase = name => html(name[0]?.toUpperCase() + name.slice(1));
const system = () => state.platform === 'auto' ? (/Mac|iPhone|iPad/.test(navigator.platform) ? 'mac' : 'win') : state.platform;
const path = project => (system() === 'mac' ? '~/Projects/' : 'F:\\Project\\') + project.key;
const reduce = () => state.reduce || prefersLess.matches;
function syncMotion() {
  root.classList.toggle('reduce', state.reduce);
  if (reduce()) document.getAnimations().forEach(animation => animation.cancel());
  const toggle = $('#popover .motion');
  if (toggle) {
    toggle.disabled = prefersLess.matches;
    toggle.setAttribute('aria-checked', reduce());
  }
}
prefersLess.addEventListener('change', syncMotion);
const route = () => (localFile ? location.hash.slice(1) : location.pathname).replace(/^\//, '');
const url = page => localFile ? '#/' + page : '/' + page + location.search;
const currentProject = () => projects.find(p => route() === 'project/' + p.key);
const currentSession = () => sessions.find(s => route() === 'session/' + s.id);
const projectSessions = project => sessions.filter(s => s.project === project && s.age < state.range);
const profileUrl = name => 'library/' + encodeURIComponent(name);

function animate(element, frames, duration = 230) {
  if (!reduce() && element) element.animate(frames, {duration, easing:'cubic-bezier(.18,.78,.26,1.07)'});
}

function brand() {
  return `<a class="brand" href="${url('')}" aria-label="Orbit overview"><img src="./orbit.svg" alt="" width="38" height="38"><span>Orbit</span></a>`;
}

function renderShell() {
  root.dataset.style = state.style;
  root.dataset.os = system();
  root.classList.toggle('reduce', state.reduce);
  root.classList.toggle('collapsed', state.collapsed);
  const glass = state.style === 'glass';
  const area = route().split('/')[0];
  const active = ({project:'projects', session:'sessions'})[area] ?? area;
  const nav = navigation.map(([page, glyph, label]) =>
    `<a href="${url(page)}" aria-label="${label}" title="${label}" ${active === page ? 'aria-current="page"' : ''}>
      ${icon(glyph, 18)}<span>${label}</span></a>`).join('');
  const side = projects.map(p => `<a class="shortcut" aria-label="${p.name}" title="${p.name}" href="${url('project/'+p.key)}"
    ${p === currentProject() || p === currentSession()?.project ? 'aria-current="true"' : ''}>${mark(p, 20)}<span>${p.name}</span></a>`).join('');
  $('#shell').innerHTML = `
    <div class="masthead">${brand()}
      <button class="square collapse" aria-label="${state.collapsed ? 'Expand' : 'Collapse'} navigation" data-action="sidebar">${icon('PanelLeft', 18)}</button>
    </div>
    <nav aria-label="Main">${nav}</nav>
    <button data-action="search" class="search" aria-label="Search projects, sessions and agents" aria-haspopup="dialog">
      ${icon('Search', 18)}<span>Search</span><kbd>${system() === 'mac' ? '⌘ K' : 'Ctrl K'}</kbd>
    </button>
    <div class="pinned"><h3>Projects</h3>${side}</div>
    <button data-menu="style" class="appearance" aria-haspopup="true" aria-expanded="false" aria-label="Appearance and platform">
      ${icon(glass ? 'Droplet' : 'Layers', 17)}<span>${glass ? 'Liquid Glass' : 'Graphite'}</span>${icon('ChevronDown', 15)}
    </button>`;
}

function pill(label, symbol, menu) {
  return `<button class="pill" data-menu="${menu}" aria-expanded="false" aria-haspopup="true">
    ${icon(symbol, 16)}<span>${label}</span>${icon('ChevronDown', 15)}</button>`;
}

function heading(title, controls = '', crumbs = '', badge = true) {
  const sample = badge ? `<button class="sample" data-menu="snapshot" aria-expanded="false">
    <i></i>Sample data</button>` : '';
  return `${crumbs ? `<div class="crumbs">${crumbs}</div>` : ''}
    <div class="heading"><div class="title"><h1>${title}</h1>${sample}</div>
      ${controls ? `<div class="controls">${controls}</div>` : ''}</div>`;
}

function crumb(label, page) {
  return `<a href="${url(page)}">${label}</a>${icon('ChevronRight', 14)}`;
}

const timeFilter = () => pill(ranges[state.range], 'CalendarDays', 'range');
const projectPicker = p => pill(p ? p.name : 'All projects', 'Folder', 'project');
const viewLink = (page, label) => `<a class="view-link" href="${url(page)}" aria-label="View all ${label}">View all ${icon('ArrowRight', 15)}</a>`;
const eventLabel = type => `<span class="event ${events[type][2]}">${icon(events[type][1], 14)}${events[type][0]}</span>`;

function projectData() {
  return projects.map(p => {
    const list = projectSessions(p);
    return {p, list, count: summarize(list, state.range, 1).totals[0]};
  }).sort((a,b) => b.count-a.count);
}

function projectPanel() {
  return `<section class="panel ranking"><div class="panel-head"><h2>Projects</h2>${viewLink('projects','projects')}</div>
    <div class="rank-list">${projectData().map(({p, list, count}) =>
      `<a class="rank" href="${url('project/'+p.key)}">
        ${mark(p, 35)}<span class="info"><b>${p.name}</b><small>${list.length} session${list.length === 1 ? '' : 's'}</small></span>
        ${spark(list,p.color,p.key)}<span class="rank-count" title="${count} events">${count}<span class="sr"> events</span></span>
      </a>`).join('')}</div></section>`;
}

function empty(title, message, action = '') {
  return `<div class="empty">${icon('Inbox', 32)}<h2>${title}</h2><p>${message}</p>${action}</div>`;
}

function sessionPanel(list, title = '', link = '', compact = false) {
  const head = title ? `<div class="panel-head"><h2>${title}</h2>${link}</div>` : '';
  const rows = list.map(s => `
    <a class="session-row" href="${url('session/'+s.id)}">
      <span class="session-name">${icon('MessageSquare', 17)}<b>${s.title}</b></span>
      <span class="project-tag">${mark(s.project,19)}${s.project.name}</span>
      ${crew(s.agents)}${eventLabel(s.last)}
      <time title="${day(s.age)}, ${clock(s.age)}">${ago(s.age)}</time>${icon('ChevronRight', 16)}
    </a>`).join('');
  return `<section class="panel session-panel ${compact ? 'compact' : ''}" aria-label="${title || 'Sessions'}">${head}
    ${rows ? `<div class="session-labels" aria-hidden="true">
      <span>Session</span><span>Project</span><span>Agents</span><span>Last event</span><span>Updated</span></div>${rows}` :
      empty('No sessions in this range', 'Choose a longer time range or another project.')}
    </section>`;
}

function overview() {
  const list = sessions.filter(s => s.age < state.range);
  return heading('Overview', projectPicker() + timeFilter()) +
    `<div class="summary">${activityChart(list)}${projectPanel()}</div>` +
    sessionPanel(list.slice(0, 5), 'Recent sessions', viewLink('sessions', 'sessions'));
}

function projectsPage() {
  return heading('Projects', timeFilter()) +
    `<div class="projects">${projectData().map(({p, list, count}) =>
      `<a class="panel project-card" href="${url('project/'+p.key)}">
        <div class="panel-head">${mark(p, 42)}${icon('ArrowUpRight')}</div>
        <h2>${p.name}</h2><small>${html(path(p))}</small>
        ${spark(list,p.color,p.key)}
        <div class="facts"><span><b>${count}</b> events</span><span><b>${list.length}</b> sessions</span></div>
        <div class="latest">${icon('Clock3', 15)}${list[0] ? 'Updated '+ago(list[0].age) : 'No recent activity'}</div>
      </a>`).join('')}</div>`;
}

function sessionsPage() {
  const p = projects.find(project => project.key === state.filter);
  const list = sessions.filter(s => (!p || s.project === p) && s.age < state.range);
  return heading('Sessions', projectPicker(p) + timeFilter()) + sessionPanel(list);
}

function eventFeed(list, limit = 8) {
  const rows = list.flatMap(s => s.log.filter(e => e.age < state.range).map(e => ({...e, session:s})))
    .sort((a,b) => a.age - b.age).slice(0, limit);
  return `<section class="panel feed"><div class="panel-head"><h2>Latest activity</h2></div>
    ${rows.map(e => `<a class="feed-row" href="${url('session/'+e.session.id)}">
      ${avatar(e.agent, 31)}<span class="info"><b>${e.agent.name}</b><small>${events[e.type][0]}</small></span>
      <time>${clock(e.age, true)}</time></a>`).join('') || empty('No recent events', 'Try a longer time range.')}</section>`;
}

function projectPage(p) {
  const list = projectSessions(p);
  return heading(mark(p,36) + p.name, projectPicker(p) + timeFilter(), crumb('Overview','') + crumb('Projects','projects') + html(path(p))) +
    `<div class="project-detail"><div class="stack">${activityChart(list)}${sessionPanel(list,'Project sessions','',true)}</div>
      ${eventFeed(list)}</div>`;
}

function sessionPage(s) {
  const log = s.log.filter(e => !state.actor || e.agent.id === state.actor);
  const team = s.agents.map(a => {
    const events = s.log.filter(e => e.agent === a);
    return `<button class="person" data-actor="${a.id}" aria-pressed="${a.id === state.actor}">
      ${avatar(a, 36)}<span class="info"><b>${a.name}</b><small>${events.length} event${events.length === 1 ? '' : 's'}</small></span>
      ${icon(state.actor === a.id ? 'Check' : 'ListFilter', 16)}</button>`;
  }).join('');
  const entries = log.slice(0, state.shown).map(e =>
    `<div class="log-row">
      <span class="stamp"><time>${clock(e.age, true)}</time><small>${day(e.age)}</small></span>
      ${avatar(e.agent, 30)}<b>${e.agent.name}</b>${eventLabel(e.type)}
    </div>`).join('');
  const crumbs = crumb('Overview', '') + crumb(s.project.name, 'project/' + s.project.key) + s.id;
  return heading(s.title, `<button class="pill" data-action="link">${icon('Copy', 16)} Copy link</button>`, crumbs) +
    `<div class="session-detail">
      <section class="panel team"><div class="panel-head"><h2>Observed agents</h2><span class="count">${s.agents.length}</span></div>
        ${team}<p>Select an agent to filter the timeline.</p></section>
      <section class="panel timeline"><div class="panel-head"><h2>Activity timeline</h2>
        ${state.actor ? '<button class="view-link" data-actor="">Clear filter '+icon('X', 14)+'</button>' : '<span class="count">'+log.length+' events</span>'}</div>
        ${entries}${log.length > state.shown ? '<button class="more-log" data-action="more">Show more '+icon('ChevronDown', 16)+'</button>' : ''}
      </section></div>`;
}

function statusLabel(name, file) {
  const status = file?.status || 'Unchecked';
  return `<span class="file-status ${['Current', 'Valid'].includes(status) ? 'valid' : ''}">
    ${icon(['Current', 'Valid'].includes(status) ? 'CircleCheck' : 'CircleDashed', 15)}
    ${name}<small>${status}</small></span>`;
}

function libraryPage() {
  const action = `<button class="pill" data-action="request">${icon('Copy',16)} Copy creation request</button>`;
  const cards = library.records.map(profile =>
    `<a class="panel profile" href="${url(profileUrl(profile.name))}">
      <div class="panel-head">${avatar({name:html(profile.name),index:profile.name === 'coordinator' ? 0 : 1}, 46)}${icon('ArrowUpRight')}</div>
      <h2>${titleCase(profile.name)}</h2><p>${html(profile.description)}</p>
      <div class="files">${Object.entries(formats).map(([key,label]) => statusLabel(label,profile.files?.[key])).join('')}</div>
    </a>`).join('');
  const extras = library.unexpected.map(path => `<p>Unexpected output · ${html(path)}</p>`).join('');
  return heading('Agent library', action, '', false) +
    `<p class="explain">${library.note || 'Saved Codex profiles and their generated files. File checks don’t confirm installation.'}</p>
      <div class="profiles">${cards || empty('No saved agents yet', 'Save a Codex profile to see it here.')}</div>${extras}`;
}

function profilePage(profile) {
  const {name, description, files} = profile;
  const format = state.format;
  const file = files?.[format];
  const path = `dates/${format}/${name}.${format === 'codex' ? 'toml' : 'md'}`;
  return heading(titleCase(name), `<button class="pill" data-action="request">${icon('Copy',16)} Copy revision request</button>`,
    crumb('Agent library', 'library') + html(name) + '.toml', false) + `<p class="explain">${html(description)}</p>
    <section class="panel profile-view">
      <div class="format-list">${Object.entries(formats).map(([key, label]) =>
        `<button data-format="${key}" aria-pressed="${key === format}">${statusLabel(label,files?.[key])}</button>`).join('')}</div>
      <div class="file-path">${icon('FileText', 17)}${html(path)}
        ${file?.text ? `<button class="square" data-action="source" aria-label="Copy file contents">${icon('Copy',16)}</button>` : ''}</div>
      ${!file ? `<p>${library.note}</p>${localFile ? `<a class="view-link" href="../${html(path)}" target="_blank">Open local file ${icon('ExternalLink',16)}</a>` : ''}` :
        file.text ? `<pre>${html(file.text)}</pre>` : '<p>This file is missing.</p>'}
      ${file?.extra ? `<h2>Platform addition</h2><pre>${html(file.extra)}</pre>` : ''}
    </section>`;
}

function currentProfile() {
  return library.records.find(p => route() === profileUrl(p.name));
}

function pageContent() {
  switch (route()) {
    case '': return overview();
    case 'projects': return projectsPage();
    case 'sessions': return sessionsPage();
    case 'library': return libraryPage();
  }
  if (currentProject()) return projectPage(currentProject());
  if (currentSession()) return sessionPage(currentSession());
  if (currentProfile()) return profilePage(currentProfile());
  return empty('Record unavailable', 'This link doesn’t match a project, session or saved profile.',
    `<a class="pill" href="${url('')}">Back to overview</a>`);
}

function renderPage(transition = false) {
  $('#main').innerHTML = pageContent();
  bindChart();
  document.title = ($('#main h1')?.textContent || 'Unavailable') + ' · Orbit';
  if (transition) animate($('#main'), [{opacity:.38, transform:'translateY(5px)'},{opacity:1,transform:'none'}]);
}

function navigate() {
  closeMenu();
  $('#dialog').close();
  Object.assign(state, {filter:'', actor:'', shown:12, wideChart:false, format:'codex'});
  const old = $('nav [aria-current]')?.getBoundingClientRect();
  const focused = document.activeElement.closest('nav a') !== null;
  renderShell();
  const active = $('nav [aria-current]');
  if (old && active) {
    const rect = active.getBoundingClientRect();
    active.style.setProperty('--travel', `translate(${old.left - rect.left}px, ${old.top - rect.top}px) scaleX(${old.width / rect.width})`);
    active.classList.add('arrive');
    bounce(active);
  }
  renderPage(true);
  window.scrollTo(0, 0);
  (focused && active || $('#main')).focus({preventScroll:true});
}

function bounce(element) {
  const glyph = element.querySelector('svg, img');
  const target = glyph?.getClientRects().length ? glyph : element.querySelector('span') || element;
  animate(target,
    [{transform:'scale(1)'},{transform:'scale(.83) translateY(1px)',offset:.23},
     {transform:'scale(1.12) translateY(-2px)',offset:.58},{transform:'scale(1)'}], 320);
}

function menuContent(kind) {
  const choice = (value, label, active, art = '') =>
    `<button data-option="${value}" aria-pressed="${active}">${art}${label}${active ? icon('Check', 16) : ''}</button>`;
  if (kind === 'project') {
    const selected = currentProject()?.key || state.filter;
    return choice('', 'All projects', !selected, icon('Folders')) +
      projects.map(p => choice(p.key,p.name,selected === p.key,mark(p,20))).join('');
  }
  if (kind === 'range') return Object.entries(ranges).map(([mins,label]) => choice(mins,label,state.range === +mins)).join('');
  if (kind === 'snapshot') return `<h3>Demo snapshot</h3><p>Dec 30, 2026 · 18:00</p>
    <p>Projects, sessions and events are examples. No Codex conversations are connected.</p>`;
  return `<h3>Appearance</h3>
    ${choice('glass','Liquid Glass',state.style === 'glass','<i class="swatch glass"></i>')}
    ${choice('graphite','Graphite',state.style === 'graphite','<i class="swatch graphite"></i>')}
    <h3>Desktop preview</h3>
    <div class="platforms">${Object.entries(platforms).map(([key, label]) =>
      `<button data-os="${key}" aria-pressed="${key === state.platform}">${label}</button>`).join('')}</div>
    <button class="motion" data-action="motion" role="switch" aria-checked="${reduce()}" ${prefersLess.matches ? 'disabled' : ''}>
      Reduce motion<i></i></button>`;
}

function closeMenu(returnFocus = false) {
  const anchor = $('[aria-expanded="true"]');
  if (anchor) anchor.setAttribute('aria-expanded','false');
  if (returnFocus) anchor?.focus();
  $('#popover').hidden = true;
}

function openMenu(anchor, keyboard = false) {
  const same = anchor.getAttribute('aria-expanded') === 'true';
  closeMenu();
  if (same) return;
  const pop = $('#popover');
  pop.dataset.kind = anchor.dataset.menu;
  pop.innerHTML = menuContent(anchor.dataset.menu);
  anchor.setAttribute('aria-expanded','true');
  pop.hidden = false;
  const box = anchor.getBoundingClientRect();
  const above = box.bottom + pop.offsetHeight + 16 > innerHeight && box.top > pop.offsetHeight;
  pop.style.left = Math.max(10,Math.min(innerWidth - pop.offsetWidth - 10,box.right - pop.offsetWidth))+'px';
  pop.style.top = Math.max(8, Math.min(innerHeight - pop.offsetHeight - 8, above ? box.top - pop.offsetHeight - 8 : box.bottom + 8))+'px';
  animate(pop, [{opacity:0, transform:'translateY(-5px) scale(.97)'},{opacity:1, transform:'none'}], 165);
  if (keyboard) pop.querySelector('button')?.focus();
}

function choose(option) {
  const kind = $('#popover').dataset.kind;
  closeMenu(true);
  if (kind === 'project') {
    if (route() === 'sessions') state.filter = option;
    else return go(option ? 'project/'+option : '');
  }
  if (kind === 'range') state.range = +option;
  if (kind === 'style') {
    state.style = option;
    saveAppearance();
    renderShell();
    $('[data-menu="style"]').focus({preventScroll:true});
  }
  renderPage(true);
  $(`[data-menu="${kind}"]`)?.focus({preventScroll:true});
}

function saveAppearance() {
  const next = new URL(location.href);
  next.searchParams.set('style', state.style);
  if (state.platform === 'auto') next.searchParams.delete('os');
  else next.searchParams.set('os',state.platform);
  history.replaceState(null, '', next);
}

function openSearch() {
  closeMenu();
  const dialog = $('#dialog');
  dialog.setAttribute('aria-label', 'Search');
  dialog.innerHTML = `<div class="query">${icon('Search',21)}
    <input autofocus placeholder="Search projects, sessions, agents…" aria-label="Search" autocomplete="off">
    <button class="square" aria-label="Close" data-action="close">${icon('X')}</button></div>
    <div class="results"></div>`;
  const input = dialog.querySelector('input');
  function results() {
    const query = input.value.trim().toLowerCase();
    const items = [
      ...projects.map(p => [p.name, 'Project', 'project/'+p.key, mark(p,21)]),
      ...library.records.map(p => [p.name, 'Profile', profileUrl(p.name), icon('Bot')]),
      ...sessions.map(s => [s.title, s.project.name+' · '+s.id, 'session/'+s.id, icon('MessageSquare')]),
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

// Update only the lit edge of the surface under the pointer.
let sheenFrame;
$('#main').addEventListener('pointermove', e => {
  if (state.style !== 'glass' || e.pointerType !== 'mouse' || reduce()) return;
  const surface = e.target.closest('.panel');
  if (!surface) return;
  cancelAnimationFrame(sheenFrame);
  sheenFrame = requestAnimationFrame(() => {
    const box = surface.getBoundingClientRect();
    surface.style.setProperty('--pointer-x', e.clientX - box.left + 'px');
    surface.style.setProperty('--pointer-y', e.clientY - box.top + 'px');
  });
});

function go(page) {
  history.pushState(null, '', url(page));
  navigate();
}

function act(button) {
  const {action, option, menu, os, metric, actor, format} = button.dataset;
  bounce(button);
  if (menu) return openMenu(button, button.matches(':focus-visible'));
  if (option !== undefined) return choose(option);
  if (action === 'search') return openSearch();
  if (action === 'close') return $('#dialog').close();
  if (action === 'source') return copy(currentProfile().files[state.format].text);
  if (action === 'link') return copy(location.href);
  if (action === 'request') return copy(currentProfile() ?
    `Revise the ${currentProfile().name} profile to [describe the change]. Update the Codex source, rebuild both adaptations, and check them. Leave installation separate.` :
    'Create a profile for [role] to [goal]. Include [preferences and limits]. Build and check both adaptations without installing it.');
  if (action === 'motion') {
    state.reduce = !state.reduce;
    syncMotion();
    return;
  }
  if (os) {
    state.platform = os;
    saveAppearance();
    closeMenu();
    renderShell();
    renderPage();
    return openMenu($('[data-menu="style"]'), true);
  }
  if (action === 'sidebar') {
    state.collapsed = !state.collapsed;
    root.classList.toggle('collapsed',state.collapsed);
    button.setAttribute('aria-label', (state.collapsed ? 'Expand' : 'Collapse') + ' navigation');
    return animate($('#main'), [{transform:'translateX(8px)',opacity:.75},{transform:'none',opacity:1}]);
  }
  if (action === 'more') state.shown += 16;
  if (action === 'expand') state.wideChart = !state.wideChart;
  if (actor !== undefined) { state.actor = actor === state.actor ? '' : actor; state.shown = 12; }
  if (format) state.format = format;
  if (metric !== undefined) state.metric = +metric;
  renderPage();
  const query = metric !== undefined ? 'metric' : actor !== undefined ? 'actor' : format ? 'format' : 'action';
  const next = $(`[data-${query}="${button.dataset[query]}"]`);
  next?.focus({preventScroll:true});
  if (next) bounce(next);
  if (metric !== undefined) animate($('.drawing'), [{opacity:.15,transform:'scaleY(.85)'},{opacity:1,transform:'none'}]);
  else if (action !== 'more') animate($('.timeline, .profile-view, .chart'), [{opacity:.5},{opacity:1}]);
}

document.addEventListener('click', e => {
  if (e.target === $('#dialog')) return $('#dialog').close();
  if (!e.target.closest('#popover,[data-menu]')) closeMenu();
  const link = e.target.closest('a');
  if (link) {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || link.target) return;
    e.preventDefault();
    if (link.classList.contains('skip')) return $('#main').focus();
    const page = localFile ? link.hash.slice(2) : link.pathname.slice(1);
    if (page !== route()) go(page);
    else { $('#dialog').close(); bounce(link); }
    return;
  }
  const button = e.target.closest('button');
  if (button) act(button);
});

document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (!$('#dialog').open) openSearch();
  }
  if (e.key === 'Escape') closeMenu(true);
  if (!$('#popover').hidden && ['ArrowDown', 'ArrowUp'].includes(e.key)) {
    const options = [...$('#popover').querySelectorAll('button:enabled')];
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
window.addEventListener('resize', () => closeMenu());
window.addEventListener('scroll', () => closeMenu());
window.addEventListener('popstate', () => {
  const params = new URLSearchParams(location.search);
  state.style = params.get('style') === 'graphite' ? 'graphite' : 'glass';
  state.platform = ['mac','win'].includes(params.get('os')) ? params.get('os') : 'auto';
  navigate();
});

async function init() {
  renderShell();
  if (!route().startsWith('library')) renderPage();
  if (localFile) {
    library.note = 'Sample profiles. Run python dashboard/preview.py to read and validate the local files.';
  } else {
    try {
      const response = await fetch('/profiles.json');
      if (!response.ok) throw new Error();
      library = await response.json();
    } catch {
      library.note = 'Profile files unavailable. Showing sample profiles with unchecked status.';
    }
  }
  if (route().startsWith('library')) renderPage();
}
init();
