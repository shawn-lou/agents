// Run with node --test dashboard/tests/team.test.cjs. No browser or packages required.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function loadBoard(icons = {}, live = false) {
  const source = ['activity.js', 'demo.js', 'icons.js', 'team.js']
    .map(file => fs.readFileSync(path.join(__dirname, '..', file === 'demo.js' ? '.' : 'plugin/ui', file), 'utf8')).join('\n');
  return vm.runInNewContext(source + '\n({board, sessions, teamTree, teamVisibility, teamFilter, teamLayout, treeScale, messageList, usagePanel, tokens})',
    {embedded:live, html: String, url: String, document: {getElementById: () => ({textContent: JSON.stringify(icons)})}});
}

test('only live subagents open in the panel, including compact ancestors', () => {
  const [id, parent, child] = [1, 2, 3].map(n => '00000000-0000-0000-0000-00000000000'+n);
  const session = {id, messages: [], agents: [
    {id, parentId:null, name:'Coordinator'},
    {id:parent, parentId:id, name:'Sam', status:'completed'},
    {id:child, parentId:parent, name:'Sam', status:'working'},
  ]};
  const {teamTree} = loadBoard({}, true);
  const tree = teamTree(session);
  assert.ok(tree.includes('data-agent="'+parent+'"'));
  assert.ok(tree.includes('data-agent="'+child+'"'));
  assert.ok(!tree.includes('data-agent="'+id+'"'));
  assert.doesNotMatch(tree, /codex:\/\//);
  assert.match(tree, /node-toggle/);
  assert.doesNotMatch(loadBoard().teamTree(session), /agent-thread/);
  session.agents[2].id = 'new?prompt=x';
  assert.doesNotMatch(teamTree(session), /data-agent="new/);
});

test('inactive filtering keeps the root and the reporting path to an active worker', () => {
  const {teamTree, teamVisibility} = loadBoard();
  const agents = [
    {id:'leaf', name:'Active worker', parentId:'lead', status:'working'},
    {id:'lead', name:'Past lead', parentId:'root', status:'completed'},
    {id:'root', name:'Coordinator', parentId:null, status:'completed'},
    {id:'peer', name:'Old worker', parentId:'lead', status:'failed'},
  ];
  const session = {agents, messages:[]};
  const view = teamVisibility(agents, false);
  assert.equal(view.working, 1);
  assert.equal(view.inactive, 2);
  assert.deepEqual([...view.ancestors], ['lead']);
  const filtered = teamTree(session, view);
  assert.match(filtered, /Coordinator[\s\S]*node ancestor[\s\S]*Past lead[\s\S]*Active worker/);
  assert.doesNotMatch(filtered, /Old worker/);
  const all = teamTree(session, teamVisibility(agents, true));
  assert.match(all, /Old worker/);
  assert.doesNotMatch(all, /node ancestor/);
  assert.equal((all.match(/<details/g) || []).length, 4);
});

test('all inactive leaves disappear by default and a resumed worker comes back', () => {
  const {teamTree, teamVisibility, teamFilter, usagePanel, messageList, sessions} = loadBoard();
  const session = sessions[0];
  const children = session.agents.slice(1);
  children.forEach((a,i) => { a.status = ['completed','interrupted','failed','closed'][i]; });
  const view = teamVisibility(session.agents);
  assert.equal(view.visible.size, 1);
  assert.equal(view.ancestors.size, 0);
  assert.match(teamFilter(view), /Show inactive \(4\)/);
  assert.doesNotMatch(teamTree(session), /Worker/);
  const all = teamTree(session, teamVisibility(session.agents, true));
  for (const label of ['Completed','Interrupted','Failed','Closed']) assert.ok(all.includes(label));
  assert.match(usagePanel([session]), /Worker 1/);
  assert.match(messageList([session]), /Worker 1/);
  children[1].status = 'working';
  assert.match(teamTree(session), /Worker 1/);
});

test('unknown and unrecognised states remain visible without an active tag', () => {
  const {teamTree, teamVisibility} = loadBoard();
  const agents = [{id:'root', name:'Main', parentId:null},
    {id:'worker', parentId:'root', name:'Worker', status:'other'}];
  const view = teamVisibility(agents);
  assert.equal(view.working, 0);
  assert.equal(view.inactive, 0);
  assert.equal(view.unknown, 1);
  assert.match(teamTree({agents, messages:[]}), /Worker[\s\S]*Unknown/);
});

test('the same child icon follows the instance across the tree, messages and usage', () => {
  const {sessions, teamTree, messageList, usagePanel} = loadBoard({0: 'YQ=='});
  const team = sessions[0];
  team.agents[0].avatarSlot = 0;
  team.agents[1].avatarSlot = 0;
  team.agents[2].avatarSlot = 99;
  const icon = /data:image\/svg\+xml;base64,YQ==/g;
  assert.equal(teamTree(team).match(icon).length, 1);
  assert.equal(usagePanel([team]).match(icon).length, 1);
  const leader = team.agents[1].id;
  const involved = team.messages.filter(m => m.from === leader || m.to === leader);
  assert.equal(messageList([team]).match(icon).length, involved.length);
});

test('wide and narrow panels remember separate layout choices', () => {
  const {teamLayout} = loadBoard();
  assert.equal(teamLayout(899).view, 'list');
  assert.equal(teamLayout(900).view, 'tree');
  teamLayout(580).view = 'tree';
  teamLayout(1200).view = 'list';
  assert.equal(teamLayout(340).view, 'tree');
  assert.equal(teamLayout(1920).view, 'list');
});

test('huge trees start at a readable zoom and Fit remains available', () => {
  const {treeScale, teamLayout} = loadBoard();
  const mode = teamLayout(580);
  assert.equal(treeScale(mode, 540, 18000), 60);
  assert.equal(treeScale(mode, 540, 18000, 'fit'), 3);
});

test('fit tracks available width and explicit zoom survives resizing until reset', () => {
  const {treeScale, teamLayout} = loadBoard();
  const mode = teamLayout(580);
  assert.equal(treeScale(mode, 525, 800), 65);
  assert.equal(treeScale(mode, 525, 800, 'in'), 75);
  assert.equal(treeScale(mode, 400, 800), 75);
  assert.equal(treeScale(mode, 400, 800, 'reset'), 100);
  assert.equal(treeScale(mode, 400, 800, 'fit'), 50);
  assert.equal(treeScale(mode, 900, 800), 100);
});

test('every example has one Coordinator and session-local reporting and message endpoints', () => {
  const {sessions} = loadBoard();
  const ids = new Set();
  for (const {agents, messages} of sessions) {
    const parents = new Map(agents.map(a => [a.id, a.parentId]));
    assert.equal(agents.filter(a => a.parentId === null).length, 1);
    for (const a of agents) {
      assert(!ids.has(a.id));
      ids.add(a.id);
      const visited = new Set();
      let id = a.id;
      while (parents.get(id) !== null) {
        assert(parents.has(id) && !visited.has(id));
        visited.add(id);
        id = parents.get(id);
      }
      assert.equal(agents.find(root => root.id === id).name, 'Coordinator');
    }
    for (const {from, to} of messages) {
      assert(parents.has(from) && parents.has(to) && from !== to);
    }
  }
});

test('missing parents and cycles do not silently attach agents to the Coordinator', () => {
  const {teamTree} = loadBoard();
  const rows = [['Coordinator', null], ['Solo', 'absent'], ['A', 'B'], ['B', 'A']];
  const agents = rows.map(([id, parentId]) => ({name: id, id, parentId}));
  const [known, unknown] = teamTree({agents, messages: []}).split('Reporting line unavailable');
  assert.equal(known.match(/<details/g).length, 1);
  assert.equal(unknown.match(/<details/g).length, 3);
});

test('a peer filter keeps both directions and excludes namesakes in other sessions', () => {
  const {board, sessions, messageList} = loadBoard();
  Object.assign(board, {all: true, member: 's-42-2', peer: 's-42-3'});
  const result = messageList(sessions);
  assert.equal(result.match(/<article/g).length, 2);
  assert.match(result, /Worker 1 <span>→<\/span> Worker 2/);
  assert.match(result, /Worker 2 <span>→<\/span> Worker 1/);
  assert.doesNotMatch(result, /session\/s-(?!42)/);
  board.peer = 's-42-0';
  assert.match(messageList(sessions), /No messages recorded/);
});

test('usage excludes incomplete records, preserves zero and never adds context to cumulative counts', () => {
  const {tokens, usagePanel} = loadBoard();
  const agents = [
    {usage: {input: 450, output: 50}, context: {used: 45, limit: 100}},
    {usage: {input: 0, output: 0}},
    {usage: {input: 300}},
  ];
  assert.equal(tokens(agents[1]), 0);
  assert.equal(tokens(agents[2]), null);
  const result = usagePanel([{agents}]);
  assert.match(result, /2 of 3 agents/);
  assert.match(result, /<strong>500<\/strong>/);
  assert.match(result, /45%/);
  assert.match(usagePanel([{agents: [agents[2]]}]), /<strong>Unavailable<\/strong>/);
});

test('Team and Usage share compact context readings and retain the full counts in details', () => {
  const {teamTree, usagePanel, sessions} = loadBoard();
  const session = sessions[0];
  session.agents[0].context = {used: 500000, limit: 1000000, estimate: true};
  session.agents[1].context = {used: 0, limit: 128000};
  for (const view of [teamTree(session), usagePanel([session])]) {
    assert.ok(view.includes('50%(500K/1M)'));
    assert.ok(view.includes('0%(0/128K)'));
    assert.ok(view.includes('500,000 / 1,000,000'));
    assert.ok(!view.includes('≈'));
  }
});
