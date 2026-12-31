// Drive the UI bridge with a deterministic clock and an in-memory MCP host.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '../plugin/ui/app.js'), 'utf8');
const bridge = script.slice(script.indexOf('function menuContent('), script.indexOf('function sessionMenu(')) +
  script.slice(script.indexOf('function act('), script.indexOf("document.addEventListener('error'")) +
  script.slice(script.indexOf('function loadDashboard('));

function fixture(mode = 'mcp', panel = false, initial) {
  let now = 100000, serial = 0, renders = 0;
  const timers = new Map(), listeners = {}, sent = [];
  const dom = {
    '#popover': {hidden: true}, '#dialog': {open: false},
    '#main': {}, '#project-form': {}, '#project-form input': {value: '/workspace'},
    '[data-action="refresh"]': {disabled: false},
    '#orbit-data': {textContent: JSON.stringify({observed: now, library: {}})},
  };
  const parent = {postMessage: message => sent.push(message)};
  const on = (event, cb) => { listeners[event] = cb; };
  const page = {
    setTimeout(fn, ms) { timers.set(++serial, {fn, at: now + ms}); return serial; },
    clearTimeout: id => timers.delete(id), Date: class extends Date { static now() {return now;} },
    $: key => dom[key], html: String, live: mode !== 'demo',
    root: {dataset: {source: mode, version: 'test'}}, source: {observed: null, scope: null},
    threadPanel: false, embedded: mode === 'mcp',
    document: {hidden: false, activeElement: {matches: () => false}, addEventListener: on},
    window: {parent, IntersectionObserver: true, addEventListener: on},
    IntersectionObserver: class { constructor(cb) { listeners.intersection = cb; } observe() {} },
    applyActivity() {}, renderShell() { renders++; }, renderPage() {}, refreshPage() {}, library: null,
  };
  vm.runInNewContext(bridge, page);
  function advance(ms) {
    const end = now + ms;
    while (timers.size) {
      const [id, next] = [...timers].sort((a,b) => a[1].at - b[1].at)[0];
      if (next.at > end) break;
      timers.delete(id);
      now = next.at;
      next.fn();
    }
    now = end;
  }
  const scope = {project: '/workspace', thread: 'current'};
  const deliver = response => listeners.message({source: parent, data: {jsonrpc: '2.0', ...response}});
  const result = () => ({_meta: {orbit: {observed: now, library: {}, focus: 'current'}, scope, panel}});
  const reply = (id = sent.at(-1).id) => deliver({id, result: result()});
  if (page.embedded) {
    deliver({id: 1, result: {}});
    deliver({method: 'ui/notifications/tool-result', params: initial ?? result()});
  }
  return {page, advance, listeners, deliver, reply, dom, scope, sent, get renders() {return renders;},
    get calls() {return sent.filter(x => x.method === 'tools/call');}};
}

for (const panel of [false, true]) {
  test((panel ? 'panel' : 'inline') + ' refreshes every 10 seconds, retries errors and ignores late replies', () => {
    const h = fixture('mcp', panel);
    h.advance(9999);
    assert.equal(h.calls.length, 0);
    h.advance(1);
    h.page.requestRefresh();
    assert.equal(h.calls.length, 1);
    assert.deepEqual(h.calls[0].params.arguments, h.scope);
    h.deliver({id: h.calls[0].id, error: {message: 'Transient error'}});
    assert.equal(h.page.source.status, 'Stale');
    h.advance(10000);
    assert.equal(h.calls.length, 2);
    h.advance(15000);
    h.advance(10000);
    assert.equal(h.calls.length, 3);
    h.reply(h.calls[1].id);
    assert.equal(h.page.source.status, 'Stale');
    h.reply();
    assert.equal(h.page.source.status, 'Live');
  });
}

test('an initial failure without scope can retry the panel and recover', () => {
  const h = fixture('mcp', true, {isError: true});
  h.page.requestRefresh();
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].params.name, 'orbit_open_panel');
  h.reply();
  assert.equal(h.page.source.status, 'Live');
  h.advance(10000);
  assert.equal(h.calls[1].params.name, 'orbit_get_dashboard');
  assert.deepEqual(h.calls[1].params.arguments, h.scope);
});

test('an initial failure with scope retries the original project automatically', () => {
  const scope = {project: '/requested', thread: 'requested'};
  const h = fixture('mcp', false, {isError: true, _meta: {scope}});
  h.advance(10000);
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].params.name, 'orbit_get_dashboard');
  assert.deepEqual(h.calls[0].params.arguments, scope);
});

test('a manual project choice can be corrected after a failed request', () => {
  const h = fixture('mcp', true, {_meta: {chooseProject: true}});
  const submit = project => {
    h.dom['#project-form input'].value = project;
    h.dom['#project-form'].onsubmit({preventDefault() {}});
  };
  submit('/missing');
  h.deliver({id: h.calls[0].id, result: {isError: true}});
  submit('/workspace');
  assert.equal(h.calls[1].params.arguments.project, '/workspace');
  h.reply();
  assert.equal(h.page.source.status, 'Live');
});

test('a late host notification cannot replace the active session or consume its refresh', () => {
  const h = fixture('mcp', true);
  h.advance(10000);
  const stale = {orbit: {observed: 90000, focus: 'old'}, scope: {project: '/old', thread: 'old'}};
  h.deliver({method: 'ui/notifications/tool-result', params: {_meta: stale}});
  assert.equal(h.page.source.focus, 'current');
  h.reply(h.calls[0].id);
  assert.equal(h.page.source.observed, 110000);
  h.advance(10000);
  assert.deepEqual(h.calls[1].params.arguments, h.scope);
});

test('partial status identifies only the unavailable data sources', () => {
  for (const [historyUnavailable, tasksUnavailable] of [[true, false], [false, true], [true, true]]) {
    const orbit = {observed: 100000, partial: true, historyUnavailable, tasksUnavailable};
    const h = fixture('mcp', false, {_meta: {orbit, scope: {project: '/workspace'}}});
    assert.equal(h.page.source.historyUnavailable, historyUnavailable);
    const help = h.page.menuContent('snapshot');
    assert.equal(/history/i.test(help), historyUnavailable);
    assert.equal(/task/i.test(help), tasksUnavailable);
    h.advance(10000);
    h.reply();
    assert.equal(h.page.source.status, 'Live');
    assert.equal(h.page.source.historyUnavailable, false);
    assert.doesNotMatch(h.page.menuContent('snapshot'), /unavailable/i);
  }
});

test('hidden tabs and offscreen embeds pause, and open menus are not replaced', () => {
  const h = fixture();
  h.page.document.hidden = true;
  h.listeners.visibilitychange();
  h.advance(30000);
  assert.equal(h.calls.length, 0);
  h.page.document.hidden = false;
  h.listeners.visibilitychange();
  h.advance(0);
  assert.equal(h.calls.length, 1);
  h.reply();
  h.listeners.intersection([{isIntersecting: false}]);
  h.advance(20000);
  assert.equal(h.calls.length, 1);
  h.listeners.intersection([{isIntersecting: true}]);
  h.advance(0);
  assert.equal(h.calls.length, 2);
  const before = h.renders;
  h.dom['#popover'].hidden = false;
  h.reply();
  h.advance(20000);
  assert.equal(h.renders, before);
  assert.equal(h.calls.length, 2);
  h.dom['#popover'].hidden = true;
  h.advance(1000);
  assert.equal(h.calls.length, 3);
});

test('agent context stays in the panel, ignores late replies and resumes Team refresh', () => {
  const h = fixture('mcp', true);
  const pane = {showModal() {}, replaceChildren() {}, querySelector: key => h.dom[key] ??= {children:[]}};
  h.dom['#agent-view'] = pane;
  h.page.teamScope = () => ({selected:{id:'current', agents:[{id:'child', parentId:'current', name:'Sam'}]}});
  h.page.icon = () => '';
  h.page.html = value => String(value).replaceAll('<', '&lt;');
  h.advance(10000);
  const target = {session:'current', agent:'child'};
  h.page.openAgent({dataset:target});
  h.reply(h.calls[0].id);
  assert.equal(h.calls[1].params.name, 'orbit_agent_context');
  assert.equal(h.calls[1].params.arguments.agent, 'child');
  const reply = id => h.deliver({id, result:{_meta:{agentContext:{...target,
    messages:[{at:100, phase:'final_answer', text:'<b>sample</b>'}]}}}});
  reply(h.calls[1].id);
  assert.match(h.dom['.agent-entries'].innerHTML, /&lt;b>sample/);
  h.advance(10000);
  assert.equal(h.calls[2].params.name, 'orbit_agent_context');
  pane.onclose();
  h.page.openAgent({dataset:target});
  h.dom['.agent-entries'].innerHTML = '';
  reply(h.calls[2].id);
  assert.equal(h.dom['.agent-entries'].innerHTML, '');
  pane.onclose();
  h.advance(10000);
  assert.equal(h.calls.at(-1).params.name, 'orbit_get_dashboard');
});

test('Attention opens worker updates on demand and restores the Tasks origin without accepting late replies', () => {
  const h = fixture('mcp', true);
  const {page, dom} = h;
  const pane = {showModal() {}, replaceChildren() {}, querySelector: key => dom[key] ??= {children:[]}};
  dom['#agent-view'] = pane;
  const selected = {id:'current', agents:[{id:'child', parentId:'current', name:'Sam'}]};
  page.teamScope = () => ({selected});
  page.board = {tab:'tasks'};
  page.icon = () => '';
  let focused, scroll;
  Object.assign(page.window, {scrollX:4, scrollY:99, scrollTo:(...args) => scroll = args});
  const origin = {dataset:{session:'current', attentionAgent:'child'}, isConnected:true,
    focus() { focused = this; }};
  page.act({dataset:{...origin.dataset, session:'other'}});
  assert.equal(h.calls.length, 0);
  page.act(origin);
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].params.name, 'orbit_agent_context');
  assert.equal(h.calls[0].params.arguments.agent, 'child');
  assert.match(pane.innerHTML, /Tasks/);
  page.window.scrollY = 0;
  pane.onclose();
  assert.equal(focused, origin);
  assert.deepEqual(scroll, [4,99]);

  selected.id = 'other';
  page.act(origin);
  assert.equal(h.calls.length, 1);
  page.act({dataset:{...origin.dataset, session:'other'}});
  assert.equal(h.calls.length, 2);
  h.deliver({id:h.calls[0].id, result:{_meta:{agentContext:{session:'current', agent:'child',
    messages:[{at:100, phase:'final_answer', text:'previous session'}]}}}});
  assert.equal(dom['.agent-entries']?.innerHTML, undefined);
  assert.equal(dom['[data-action="agent-refresh"]'].disabled, true);
});

test('Attention focuses a registered task only in its session and restores the exact link after refresh', () => {
  const h = fixture('mcp', true);
  const {page, dom} = h;
  const selected = {id:'current', tasks:[{id:'T1'}, {id:'T2'}]};
  page.teamScope = () => ({selected});
  page.board = {tab:'team'};
  let focused, scrolled, nodes;
  const control = dataset => ({dataset, closest:() => null,
    focus() { focused = this; }, scrollIntoView() { scrolled = this; }});
  const tasks = control({board:'tasks'});
  dom['.board-tabs [data-board="tasks"]'] = dom['.board-tabs [aria-pressed="true"]'] = tasks;
  page.updateBoard = button => page.board.tab = button.dataset.board;
  const origin = {session:'current', attentionTask:'T2', assigned:'child'};
  const row = control({session:'current', taskId:'T2'});
  nodes = [control({session:'current', taskId:'T1'}), row];
  page.document.querySelectorAll = key => ['[data-task-id]', '[data-session]'].includes(key) ? nodes : [];
  page.act(control({...origin, session:'other'}));
  page.act(control({...origin, attentionTask:'gone'}));
  selected.tasksUnavailable = true;
  page.act(control(origin));
  assert.equal(page.board.tab, 'team');
  assert.equal(focused, undefined);
  selected.tasksUnavailable = false;
  page.act(control(origin));
  assert.equal(page.board.tab, 'tasks');
  assert.equal(focused, row);
  assert.equal(scrolled, row);
  assert.equal(h.calls.length, 0);

  vm.runInNewContext(script.slice(script.indexOf('function refreshPage('), script.indexOf('function loadDashboard(')), page);
  page.innerHeight = 600;
  page.document.activeElement = control(origin);
  page.document.activeElement.getBoundingClientRect = () => ({top:10, bottom:40});
  const match = control(origin);
  nodes = [control({...origin, session:'other'}), control({session:'current', attentionTask:'T2'}), match];
  page.refreshPage();
  assert.equal(focused, match);
  assert.equal(scrolled, match);
  nodes.pop();
  page.document.activeElement.getBoundingClientRect = () => ({top:700, bottom:730});
  scrolled = null;
  page.refreshPage();
  assert.equal(focused, tasks);
  assert.equal(scrolled, null);
});

test('files and demo views never schedule MCP tool calls', () => {
  for (const mode of ['demo', 'snapshot']) {
    const h = fixture(mode);
    h.advance(60000);
    assert.equal(h.sent.length, 0);
  }
});

test('Session Worker activity failures are identified and Session Workers never request Native context', () => {
  const orbit = {observed:100000, partial:true, sessionsUnavailable:true};
  const h = fixture('mcp', false, {_meta:{orbit, scope:{project:'/workspace'}}});
  assert.match(h.page.menuContent('snapshot'), /Session Worker activity is unavailable/);
  h.page.teamScope = () => ({selected:{id:'main', agents:[{id:'worker', runtime:'session', parentId:'main'}]}});
  h.page.openAgent({dataset:{session:'main', agent:'worker'}});
  assert.equal(h.calls.length, 0);
});
