const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fixture(mode) {
  const script = ['plugin/ui/activity.js', 'demo.js', 'plugin/ui/icons.js', 'plugin/ui/team.js', 'plugin/ui/app.js']
    .map(file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8')).join('\n');
  const context = {document: {getElementById: () => null, documentElement: {dataset: {source: mode}}},
    navigator: {platform: ''}, location: {hash: '', pathname: ''}};
  return vm.runInNewContext(script.slice(0, script.indexOf("document.addEventListener('error'")) +
    '\nsource.focus = sessions[0].id; ({board, sessions, teamBoard, tasksPanel, selectSession, allowsAllSessions})', context);
}

test('the demo shows only the selected session’s assignments, including ownership and dependencies', () => {
  const {board, teamBoard, selectSession, allowsAllSessions} = fixture();
  board.tab = 'tasks';
  const view = teamBoard();
  assert.match(view, /Tasks<small>3<\/small>/);
  assert.match(view, /Running[\s\S]*Draw the activity chart[\s\S]*\/root\/panel\/chart/);
  assert.match(view, /ui\/charts.js/);
  assert.match(view, /Blocked[\s\S]*Depends on T1, T2/);
  assert.equal(allowsAllSessions('tasks'), false);
  selectSession('s-41');
  assert.match(teamBoard(), /\$orbit:coordinator/);
  assert.doesNotMatch(teamBoard(), /\/root\/panel/);
});

test('tasks distinguish a read failure from an empty session and stay out of static snapshots', () => {
  const {tasksPanel} = fixture('mcp');
  assert.match(tasksPanel({tasksUnavailable: true, tasks: []}), /Tasks unavailable/);
  assert.match(tasksPanel({tasks: []}), /No tasks recorded/);
  const snapshot = fixture('snapshot');
  snapshot.board.tab = 'usage';
  assert.doesNotMatch(snapshot.teamBoard(), /data-board="tasks"/);
});

test('all user-supplied task values are text, including invalid states', () => {
  const {tasksPanel} = fixture('mcp');
  const unsafe = '<img src="x">';
  const rows = tasksPanel({tasks: [{id: unsafe, title: unsafe, status: unsafe, owner: unsafe,
    scope: unsafe, dependencies: [unsafe]}]});
  assert.equal(rows.match(/&lt;img src=&quot;x&quot;&gt;/g).length, 5);
  assert.match(rows, /Unknown/);
  assert.doesNotMatch(rows, /<img|<button|<input/);
});

test('observed agent paths match task owners only within the selected session', () => {
  const {board, sessions, teamBoard} = fixture('mcp');
  const [session, other] = sessions;
  const worker = session.agents[3];
  worker.agentPath = session.tasks[1].owner;
  other.agents[0].agentPath = worker.agentPath;
  session.agents[1].agentPath = '/root/<script>';
  assert.match(teamBoard(), /class="agent-path">\/root\/panel\/chart/);
  assert.match(teamBoard(), /\/root\/&lt;script&gt;/);
  board.tab = 'tasks';
  assert.match(teamBoard(), /Owner Worker 2 · <code>\/root\/panel\/chart/);
  session.agents[1].agentPath = worker.agentPath;
  assert.doesNotMatch(teamBoard(), /Owner Worker 2/);
});

test('undirected activity remains visible without implying a sender or a message total', () => {
  const {board, sessions, teamBoard} = fixture('mcp');
  sessions[0].messages = [];
  sessions[0].undirectedInteractions = 1;
  sessions[1].undirectedInteractions = 6;
  assert.match(teamBoard(), /1 interaction record without sender/);
  assert.doesNotMatch(teamBoard(), /No messages recorded|0 sent|Messages<small>0/);
  board.tab = 'messages';
  board.member = sessions[0].agents[2].id;
  const filtered = teamBoard();
  assert.match(filtered, /1 interaction record without sender/);
  assert.match(filtered, /cannot be filtered by participant/);
  assert.doesNotMatch(filtered, /class="message"|No messages recorded/);
  board.member = '';
  board.all = true;
  const all = teamBoard();
  assert.match(all, /7 interaction records without sender/);
  assert.match(all, /class="message"/);
  assert.match(all, /may overlap with directed messages/);
});
