const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const thread = '12345678-1234-4321-8123-123456780001';
const first = 'a'.repeat(32), second = 'b'.repeat(32);
const script = fs.readFileSync(path.join(__dirname, '../plugin/ui/delegation.js'), 'utf8');

function settings(workers) {
  return {
    version:1, limits:{workers, parallel_workers:2, session_turns:3, runtimes:['native','session']},
    models:{astra:{efforts:['low','high']}, small:{efforts:['low']}},
    defaults:{model:'auto', effort:'auto'}, worker:{runtime:'auto'}, leader:{},
    advanced:{relay:'full', native_context:'auto', max_followups:null, independent_review:'auto'},
  };
}

function fixture() {
  const item = (activation, label, workers) => ({
    activation, label, confirmed:true, revision:1, applied_revision:1,
    settings:settings(workers), applied:settings(workers),
    preview:{workers:1, active:1, limit:3, process_active:1, sessions:[]},
  });
  const delegation = {thread, editable:true, current:first, sessions_enabled:true, defaults:settings(2),
    items:[item(first, 'Coordinator A', 4), item(second, 'Coordinator B', 8)]};
  const session = {id:thread, delegation};
  const calls = [];
  const page = {
    embedded:true, source:{status:'Live', focus:thread, scope:{thread}}, board:{tab:'team'},
    teamScope:() => ({selected:session}), requestId:0, policyRequest:null, pending:null, refreshTimer:0,
    shortId:id => id.slice(-8),
    html:value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;'),
    window:{parent:{postMessage:msg => calls.push(structuredClone(msg))}},
    setTimeout() {}, clearTimeout() {}, scheduleRefresh() {}, $:key => key === '#delegation' ? {} : null,
  };
  vm.runInNewContext(script, page);
  const render = () => page.delegationPanel(session);
  const click = (policy, value) => page.changePolicy({dataset:{policy}, value, isConnected:true});
  const editTotal = value => page.editPolicy({dataset:{setting:'limits.workers'}, inputMode:'numeric', value});
  return {page, calls, session, delegation, render, click, editTotal};
}

test('delegation preview escapes labels and never displays private metadata', () => {
  const {session, delegation, render} = fixture();
  Object.assign(delegation.items[0], {label:'A <b>quoted</b>', team:'private-team', path:'private-path'});
  const markup = render();
  assert.match(markup, /&lt;b&gt;quoted/);
  assert.doesNotMatch(markup, /private-team|private-path/);
  delete session.delegation;
  assert.doesNotMatch(render(), /data-policy="edit"/);
});

test('review accepts zero limits and rejects invalid budgets and incompatible model choices', () => {
  const {page} = fixture();
  assert.equal(page.validatePolicy(settings(0)), '');
  for (const count of [-1, 1.5, Number.NaN]) assert.ok(page.validatePolicy(settings(count)));
  const draft = settings(4);
  draft.worker = {runtime:'native', model:'small', effort:'high'};
  assert.ok(page.validatePolicy(draft));
  draft.worker.effort = 'low';
  assert.equal(page.validatePolicy(draft), '');
  draft.limits.runtimes = ['session'];
  assert.ok(page.validatePolicy(draft));
});

test('unrestricted settings display no Session cap and accept host model preferences', () => {
  const {page, delegation, render, click} = fixture();
  const item = delegation.items[0];
  item.preview.limit = null;
  item.settings.models = {};
  item.settings.worker.model = 'host-model';
  item.settings.worker.effort = 'host-effort';
  assert.equal(page.validatePolicy(item.settings), '');
  assert.match(render(), /Active shared Session turns · 1 · No cap/);
  assert.match(render(), /Any supported model/);
  delegation.sessions_enabled = false;
  assert.match(render(), /ORBIT_SESSIONS=1/);
  click('edit');
  assert.match(render(), /input data-setting="worker.model" value="host-model"/);
});

test('a draft survives dashboard refresh and stays local to its selected Coordinator', () => {
  const {page, calls, session, render, click, editTotal} = fixture();
  const current = () => page.policyState(session);
  render();
  click('edit');
  editTotal('6');
  session.delegation = structuredClone(session.delegation);
  session.delegation.current = second;
  render();
  assert.equal(current().item.activation, first);
  assert.equal(current().view.draft.limits.workers, 6);
  assert.equal(current().item.settings.limits.workers, 4);
  click('coordinator', second);
  assert.equal(current().item.activation, second);
  assert.equal(current().item.settings.limits.workers, 8);
  assert.ok(!current().view.draft);
  click('coordinator', first);
  assert.equal(current().view.draft.limits.workers, 6);
  assert.equal(session.delegation.current, second);
  assert.equal(calls.length, 0);
});

test('a staged edit sends only the reviewed activation and revision, leaving applied settings unchanged', () => {
  const {page, calls, session, delegation, render, click, editTotal} = fixture();
  render();
  click('edit');
  editTotal('6');
  click('review');
  assert.match(render(), /Save changes/);
  assert.equal(calls.length, 0);
  click('save');
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0].params, {name:'orbit_settings_save', arguments:{
    thread, activation:first, revision:1, settings:settings(6),
  }});
  const updated = structuredClone(delegation);
  Object.assign(updated.items[0], {revision:2, settings:settings(6)});
  page.finishPolicySave({_meta:{delegation:updated}});
  const {item, view} = page.policyState(session);
  assert.equal(item.settings.limits.workers, 6);
  assert.equal(item.applied.limits.workers, 4);
  assert.ok(!view.draft);
  assert.equal(session.delegation.items[1].revision, 1);
  assert.equal(calls.length, 1);
});

test('a conflicting revision compares the reloaded settings with the unsaved draft without retrying', () => {
  const {page, calls, session, delegation, render, click, editTotal} = fixture();
  click('edit');
  editTotal('9');
  click('review');
  click('save');
  page.finishPolicySave({isError:true, content:[{type:'text', text:'Coordinator revision conflict. Reload the settings and compare changes.'}]});
  assert.match(render(), /data-policy="reload"/);
  assert.doesNotMatch(render(), /data-policy="save"/);
  page.requestRefresh = () => {
    session.delegation = structuredClone(delegation);
    Object.assign(session.delegation.items[0], {revision:2, settings:settings(11)});
  };
  click('reload');
  assert.match(render(), /Saved r2[\s\S]*Draft[\s\S]*Total Workers[\s\S]*>11<[\s\S]*>9</);
  assert.doesNotMatch(render(), /data-policy="save"/);
  click('save');
  assert.equal(calls.length, 1);
  click('discard');
  assert.equal(page.policyState(session).item.settings.limits.workers, 11);
});

test('reset requires review and a late save cannot change another conversation', () => {
  const {page, calls, session, delegation, render, click} = fixture();
  delegation.defaults.limits.session_turns = 7;
  click('reset');
  assert.match(render(), /Reset to personal defaults[\s\S]*Save changes/);
  assert.equal(calls.length, 0);
  click('save');
  assert.deepEqual(calls[0].params.arguments.settings, settings(2));
  assert.equal(delegation.defaults.limits.session_turns, 7);
  const next = structuredClone(delegation);
  Object.assign(next.items[0], {revision:2, settings:settings(2)});
  const other = {id:'other'};
  page.teamScope = () => ({selected:other});
  page.finishPolicySave({_meta:{delegation:next}});
  assert.equal(other.delegation, undefined);
  assert.equal(session.delegation.items[0].revision, 1);
  assert.equal(calls.length, 1);
});

test('snapshots, mismatched roots, stale data and read-only hosts cannot write settings', () => {
  const {page, delegation, render, click, calls} = fixture();
  page.embedded = false;
  assert.equal(render(), '');
  click('reset');
  click('save');
  page.embedded = true;
  delegation.thread = 'elsewhere';
  assert.equal(render(), '');
  click('reset');
  click('save');
  delegation.thread = thread;
  for (const stale of [true, false]) {
    page.source.status = stale ? 'Stale' : 'Live';
    delegation.editable = stale;
    assert.doesNotMatch(render(), /data-policy="(edit|reset|save)"/);
    click('reset');
    click('save');
  }
  assert.equal(calls.length, 0);
});

function overview() {
  const h = fixture();
  const {page, session} = h;
  const panel = {hidden:true};
  const button = {dataset:{policy:'toggle'}, isConnected:true,
    setAttribute(key, value) { this[key] = String(value); }};
  Object.assign(session, {agents:[], messages:[], tasks:[]});
  Object.assign(page, {root:{dataset:{source:'mcp'}}, empty:() => '', icon:() => '',
    $:selector => selector === '#delegation' ? panel : null});
  const team = fs.readFileSync(path.join(__dirname, '../plugin/ui/team.js'), 'utf8');
  page.board = vm.runInNewContext(team + '\nboard', page);
  page.teamScope = () => ({selected:session, choices:[session]});
  return {...h, button, panel, toggle:() => page.changePolicy(button)};
}

function assertDisclosure(markup, expanded) {
  const buttons = markup.match(/<button\b[^>]*data-policy="toggle"[^>]*>/g) || [];
  assert.equal(buttons.length, 1);
  assert.match(buttons[0], /aria-controls="delegation"/);
  assert.match(buttons[0], new RegExp('aria-expanded="' + expanded + '"'));
  const section = markup.match(/<section\b[^>]*id="delegation"[^>]*>/);
  assert.ok(section);
  assert.equal(/\bhidden\b/.test(section[0]), !expanded);
}

test('Overview starts collapsed and retains a local draft through refresh, close and reopen', () => {
  const {page, session, panel, button, toggle, click, editTotal, calls} = overview();
  assertDisclosure(page.teamBoard(), false);
  toggle();
  assert.equal(panel.hidden, false);
  assert.equal(button['aria-expanded'], 'true');
  assertDisclosure(page.teamBoard(), true);
  click('edit');
  editTotal('6');
  const refresh = () => {
    const selected = structuredClone(session);
    page.teamScope = () => ({selected, choices:[selected]});
    return page.teamBoard();
  };
  assertDisclosure(refresh(), true);
  toggle();
  assert.equal(panel.hidden, true);
  assert.equal(button['aria-expanded'], 'false');
  assertDisclosure(refresh(), false);
  toggle();
  const reopened = page.teamBoard();
  assertDisclosure(reopened, true);
  assert.match(reopened, /data-setting="limits.workers"[^>]*value="6"/);
  assert.equal(page.teamScope().selected.delegation.items[0].settings.limits.workers, 4);
  assert.equal(calls.length, 0);
});

test('Delegation disclosure stays scoped to the selected live conversation and Team tab', () => {
  const {page, session, toggle} = overview();
  toggle();
  const other = structuredClone(session);
  other.id = other.delegation.thread = '12345678-1234-4321-8123-123456780002';
  page.teamScope = () => ({selected:other, choices:[session, other]});
  assertDisclosure(page.teamBoard(), false);
  page.teamScope = () => ({selected:session, choices:[session, other]});
  assertDisclosure(page.teamBoard(), true);
  const absent = () => assert.doesNotMatch(page.teamBoard(), /data-policy="toggle"|id="delegation"/);
  page.board.tab = 'tasks';
  absent();
  page.board.tab = 'team';
  page.embedded = false;
  absent();
  page.embedded = true;
  session.delegation.thread = other.id;
  absent();
  delete session.delegation;
  absent();
});
