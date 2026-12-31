// Drive the UI bridge with a deterministic clock and an in-memory MCP host.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '../plugin/ui/app.js'), 'utf8');
const bridge = script.slice(script.indexOf('function loadDashboard('));

function fixture(mode = 'mcp', panel = false) {
  let now = 100000, serial = 0, renders = 0;
  const timers = new Map(), listeners = {}, sent = [];
  const dom = {
    '#popover': {hidden: true}, '#dialog': {open: false},
    '[data-action="refresh"]': {disabled: false},
    '#orbit-data': {textContent: JSON.stringify({observed: now, library: {}})},
  };
  const parent = {postMessage: message => sent.push(message)};
  const on = (event, cb) => { listeners[event] = cb; };
  const page = {
    setTimeout(fn, ms) { timers.set(++serial, {fn, at: now + ms}); return serial; },
    clearTimeout: id => timers.delete(id), Date: {now: () => now}, $: key => dom[key],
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
    deliver({method: 'ui/notifications/tool-result', params: result()});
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

test('files and demo views never schedule MCP tool calls', () => {
  for (const mode of ['demo', 'snapshot']) {
    const h = fixture(mode);
    h.advance(60000);
    assert.equal(h.sent.length, 0);
  }
});
