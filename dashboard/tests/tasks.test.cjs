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
    '\nsource.focus = sessions[0].id; ({source, board, sessions, teamBoard, teamVisibility, attentionPanel, tasksPanel, selectSession, allowsAllSessions, applyActivity})', context);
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
  assert.match(rows, /data-task-id="&lt;img src=&quot;x&quot;&gt;"/);
  assert.equal(rows.replace(/<[^>]*>/g, '').match(/&lt;img src=&quot;x&quot;&gt;/g).length, 5);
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

function liveTasks() {
  const {board, sessions, teamBoard, applyActivity, selectSession} = fixture('mcp');
  board.tab = 'tasks';
  const agents = [
    {id: 'root', parentId: null, name: 'Main thread', status: 'working'},
    {id: 'one', parentId: 'root', name: 'Iris', status: 'completed', agentPath: '/root/check_api'},
    {id: 'two', parentId: 'one', name: 'Lin', status: 'working', agentPath: '/root/check_api/read-log'},
  ];
  const current = {id: sessions[0].id, project: 'p', agents, tasks: [], messages: [], log: [[100, 'root', 'turn']]};
  const other = {...current, id: 'other', agents: [agents[0], {...agents[1], name: 'Elsewhere'}]};
  const refresh = () => {
    applyActivity({projects: [{key: 'p'}], sessions: [current, other]}, 200);
    return teamBoard();
  };
  return {current, agents, refresh, selectSession};
}

function attentionCase(status = 'failed', count = 1, mode = 'mcp') {
  const h = fixture(mode);
  const [session] = h.sessions;
  const id = '00000000-0000-0000-0000-000000000001';
  const worker = {id: '00000000-0000-0000-0000-000000000002', parentId: id,
    name: 'API', agentPath: '/root/api', status};
  const tasks = Array.from({length: count}, (_, i) => ({
    id: 'T' + (i + 1), owner: worker.agentPath, title: 'Check API ' + i,
    status: i ? 'pending' : 'running',
  }));
  Object.assign(session, {id, agents: [{id, parentId: null, name: 'Main', status: 'working'}, worker],
    tasks, messages: []});
  h.selectSession(id);
  return {...h, session, worker, tasks, summary: () => h.attentionPanel(session)};
}

for (const status of ['failed', 'interrupted', 'completed', 'unknown', 'working']) {
  for (const count of [0, 1, 2]) {
    test(`Attention and task outcomes for worker status ${status} with ${count} tasks`, () => {
      const {board, session, worker, tasks, summary, teamBoard, teamVisibility, tasksPanel} = attentionCase(status, count);
      const before = JSON.stringify(session);
      const notice = summary();
      assert.equal(teamVisibility(session.agents).visible.has(worker.id), ['working', 'unknown'].includes(status));
      if (status === 'failed' || status === 'interrupted') {
        assert.equal(notice.match(/data-attention-agent=/g)?.length, 1);
        assert.ok(notice.includes(`data-attention-agent="${worker.id}"`));
        assert.ok(notice.includes(`data-session="${session.id}"`));
        assert.match(notice, new RegExp('Last turn ' + status, 'i'));
        assert.match(notice, /Worker updates/);
        for (const task of tasks) assert.ok(notice.includes(`data-attention-task="${task.id}"`));
        assert.ok(teamBoard().includes(notice));
        board.tab = 'tasks';
        assert.ok(teamBoard().includes(notice));
      } else assert.equal(notice, '');
      const labels = Array.from(tasksPanel(session).matchAll(/class="agent-status [^"]+"[^>]*>([^<]+)/g),
        match => match[1].toLowerCase());
      assert.deepEqual(labels, count ? tasks.map(t => t.status) : [status]);
      assert.equal(JSON.stringify(session), before);
    });
  }
}

test('only explicitly blocked tasks raise alerts and only unmet prerequisites appear in the summary', () => {
  const {session, tasks, summary, tasksPanel} = attentionCase('working', 2);
  tasks[1].dependencies = ['T1'];
  assert.equal(summary(), '');
  tasks.push({id:'T3', title:'Review', owner:'/root', status:'done'},
    {id:'T4', title:'Ship changes', owner:'/root', status:'blocked', dependencies:['T1','T3','T5']});
  const notice = summary();
  assert.equal(notice.match(/data-attention-task="T4"/g)?.length, 1);
  assert.match(notice, /Blocked/);
  assert.match(notice, /T1[\s\S]*Running[\s\S]*T5[\s\S]*Unknown/);
  assert.doesNotMatch(notice, /T2|T3/);
  const row = tasksPanel(session).match(/<article [^>]*data-task-id="T4"[^>]*>[\s\S]*?<\/article>/)?.[0];
  assert.match(row, /tabindex="-1"/);
  assert.match(row, /T1[\s\S]*Running/);
});

test('Attention never infers task ownership from duplicate paths, missing paths or matching names', () => {
  const {session, worker, summary, selectSession, sessions, teamBoard} = attentionCase();
  session.agents.push({...worker, id:'00000000-0000-0000-0000-000000000003'});
  assert.equal(summary().match(/data-attention-agent=/g)?.length, 2);
  assert.doesNotMatch(summary(), /T1/);
  session.agents.pop();
  worker.name = worker.agentPath;
  delete worker.agentPath;
  assert.doesNotMatch(summary(), /T1/);
  selectSession(sessions[1].id);
  assert.ok(!teamBoard().includes(worker.id));
});

test('Attention escapes untrusted values and never links a non-thread identifier or a root', () => {
  const {worker, session, tasks, summary} = attentionCase();
  session.agents[0].status = 'failed';
  worker.id = 'bad-id';
  const unsafe = '<img src="x">';
  worker.name = worker.agentPath = unsafe;
  tasks.push({id:unsafe, title:unsafe, status:'blocked', dependencies:[unsafe]});
  assert.match(summary(), /&lt;img src=&quot;x&quot;&gt;/);
  assert.doesNotMatch(summary(), /<img|data-attention-agent=|data-attention-task=/);
});

test('a stale capture preserves warnings, a fresh turn clears them, and incomplete coverage stays distinct', () => {
  const {worker, session, source, summary} = attentionCase();
  source.status = 'Stale';
  source.observed = 100000;
  assert.match(summary(), /stale/i);
  assert.ok(summary().includes(new Date(source.observed).toTimeString().slice(0, 8)));
  assert.match(summary(), /Last turn failed/i);
  source.status = 'Live';
  session.tasksUnavailable = true;
  assert.doesNotMatch(summary(), /T1/);
  assert.match(summary(), /task.+unavailable/i);
  worker.status = 'working';
  session.tasksUnavailable = false;
  assert.equal(summary(), '');
  source.historyUnavailable = true;
  assert.match(summary(), /history.+unavailable/i);
  const snapshot = attentionCase('failed', 2, 'snapshot');
  assert.equal(snapshot.summary(), '');
  assert.doesNotMatch(snapshot.teamBoard(), /data-attention-|Worker updates/);
});

test('live Tasks shows native activity at every non-root level without implying acceptance', () => {
  const {refresh} = liveTasks();
  const view = refresh();
  assert.match(view, /Tasks<small>2<\/small>/);
  assert.equal(view.match(/data-source="native"/g)?.length, 2);
  assert.match(view, /Agent activity/);
  assert.match(view, /Working[\s\S]*Read log/);
  assert.match(view, /Completed[\s\S]*Check api/);
  assert.doesNotMatch(view, /Main thread|Elsewhere|\bDone\b|No tasks recorded/);
});

test('a refresh replaces only the matched activity with all assignments for its owner', () => {
  const {current, agents, refresh, selectSession} = liveTasks();
  assert.match(refresh(), /Check api/);
  const task = {id: 'A', owner: agents[1].agentPath, title: 'Inspect exports', status: 'running'};
  current.tasks = [task, {...task, id: 'B', title: 'Share results', status: 'pending'}];
  const view = refresh();
  assert.match(view, /Tasks<small>3<\/small>/);
  assert.equal(view.match(/data-source="native"/g)?.length, 1);
  assert.equal(view.match(/data-source="registered"/g)?.length, 2);
  assert.match(view, /Inspect exports/);
  assert.match(view, /Share results/);
  assert.match(view, /Read log/);
  assert.doesNotMatch(view, /Check api|Elsewhere/);
  selectSession('other');
  const other = refresh();
  assert.match(other, /Tasks<small>1<\/small>/);
  assert.match(other, /Elsewhere/);
  assert.doesNotMatch(other, /Inspect exports|Share results|Read log|Iris/);
});

test('missing and ambiguous paths keep native instances separate and escape their labels', () => {
  const {current, agents, refresh} = liveTasks();
  agents[1].agentPath = '/root/<script>';
  agents[2].agentPath = agents[1].agentPath;
  agents.push({id: 'third', parentId: 'root', name: '<img src="x">', status: 'failed'});
  current.tasks = [{id: 'A', owner: agents[1].agentPath, title: 'Check output', status: 'blocked'}];
  const view = refresh();
  assert.match(view, /Tasks<small>4<\/small>/);
  assert.equal(view.match(/data-source="native"/g)?.length, 3);
  assert.match(view, /&lt;img src=&quot;x&quot;&gt;/);
  assert.match(view, /Failed/);
  assert.match(view, /third/);
  assert.doesNotMatch(view, /<img|<script>|Owner Iris|Owner Lin|undefined/);
});

test('the task store warning leaves observed native activity visible', () => {
  const {current, refresh} = liveTasks();
  current.tasks = [{id: 'old', owner: '/root/check_api', title: 'Previous result', status: 'done'}];
  current.tasksUnavailable = true;
  const view = refresh();
  assert.match(view, /Tasks unavailable/);
  assert.match(view, /Tasks<small>2<\/small>/);
  assert.match(view, /Read log/);
  assert.match(view, /Check api/);
  assert.doesNotMatch(view, /No tasks recorded|Previous result|\bDone\b/);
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

test('Overview previews only the two newest registrations between Agents and Latest messages', () => {
  const {board, sessions, teamBoard} = fixture('mcp');
  const [session] = sessions;
  session.tasks = [
    {id:'old', owner:'/root/old', title:'Earlier running task', status:'running', revision:9},
    {id:'second', owner:'/root/review', title:'Review output', status:'done'},
    {id:'new', owner:'/root/<worker>', title:'Check <export>', status:'pending', scope:'full-only'},
  ];
  const before = structuredClone(session.tasks);
  const view = teamBoard();
  assert.match(view, /class="org-viewport"[\s\S]*class="recent-tasks"[\s\S]*Latest messages/);
  const preview = view.match(/<section class="recent-tasks"[^>]*>([\s\S]*?)<\/section>/)[1];
  assert.match(preview, /<h2>Tasks<\/h2>[\s\S]*<button[^>]*data-board="tasks"[^>]*>View all/);
  assert.match(preview, /Check &lt;export&gt;[\s\S]*Review output/);
  assert.match(preview, /Pending/);
  assert.match(preview, /Done/);
  assert.match(preview, /\/root\/&lt;worker&gt;/);
  assert.doesNotMatch(preview, /Earlier running task|full-only|<export>|<worker>|Agent activity|data-source="native"/);
  assert.deepEqual(session.tasks, before);
  board.tab = 'tasks';
  const all = teamBoard();
  assert.doesNotMatch(all, /class="recent-tasks"/);
  assert.match(all, /Earlier running task/);
  assert.match(all, /full-only/);
  assert.match(all, /data-source="native"/);
});

test('Overview distinguishes empty and unavailable registrations and omits the preview in snapshots', () => {
  const {sessions, teamBoard} = fixture('mcp');
  const [session] = sessions;
  session.tasks = [];
  assert.match(teamBoard(), /class="recent-tasks"[\s\S]*No tasks recorded/);
  session.tasks = [{id:'one', owner:'/root', title:'Sole registration', status:'done'}];
  assert.match(teamBoard(), />Sole registration</);
  assert.equal(teamBoard().match(/<article class="task-row"/g)?.length, 1);
  session.tasksUnavailable = true;
  assert.match(teamBoard(), /class="recent-tasks"[\s\S]*Tasks unavailable/);
  assert.doesNotMatch(teamBoard(), /Sole registration|No tasks recorded/);
  assert.doesNotMatch(fixture('snapshot').teamBoard(), /class="recent-tasks"|data-board="tasks"/);
});

test('Session lifecycle uses the Team filter, preserves zero tokens and never opens a Native thread', () => {
  const {session, worker, tasks, summary, teamBoard, board, teamVisibility} = attentionCase('failed');
  // Even a UUID-shaped identifier cannot authorize the Native context action.
  Object.assign(worker, {runtime:'session', taskId:'T1', revision:2, followups:1,
    model:'<model>', observedModel:'<model>', effort:'high', usage:{input:0, output:0}});
  Object.assign(tasks[0], {agentId:worker.id, revision:2});
  assert.match(summary(), /Last turn failed[\s\S]*data-attention-task="T1"[\s\S]*data-member=/);
  assert.doesNotMatch(summary(), /data-attention-agent/);
  assert.equal(teamVisibility(session.agents).inactive, 1);
  worker.status = 'working';
  const view = teamBoard();
  assert.match(view, /class="runtime">Native[\s\S]*class="runtime session">Session/);
  assert.match(view, /Working[\s\S]*0 tokens[\s\S]*Follow-up 1/);
  assert.match(view, /&lt;model&gt;<span class="effort">high effort \(requested\)/);
  assert.doesNotMatch(view, /data-action="agent"|<model>/);
  board.tab = 'usage';
  assert.match(teamBoard(), /1 of 2 agents[\s\S]*<strong>0<\/strong>[\s\S]*Session[\s\S]*Follow-up 1/);
  Object.assign(worker, {status:'unknown', available:false, usage:null});
  assert.match(teamBoard(), /<strong>Unavailable<\/strong>[\s\S]*Unknown[\s\S]*Session unavailable locally/);
  board.tab = 'team';
  assert.match(teamBoard(), /1 unknown[\s\S]*Session unavailable locally/);
});

test('Session task ownership follows explicit registry links without duplicating activity or guessing from paths', () => {
  const {session, worker, tasks, board, teamBoard} = attentionCase('completed', 2);
  Object.assign(worker, {runtime:'session', taskId:'T1', revision:2});
  Object.assign(tasks[0], {status:'done', revision:3, agentId:worker.id});
  board.tab = 'tasks';
  const view = teamBoard();
  assert.match(view, /Tasks<small>2<\/small>/);
  assert.equal(view.match(/Owner API/g).length, 1);
  assert.doesNotMatch(view, /Agent activity|data-source="native"/);
  session.tasksUnavailable = true;
  assert.match(teamBoard(), /Tasks unavailable/);
  assert.doesNotMatch(teamBoard(), /Agent activity/);
});

test('Session assignment, follow-up, relay and result metadata survive refresh and filter by both endpoints', () => {
  const {board, sessions, applyActivity, teamBoard} = fixture('mcp');
  const id = sessions[0].id, a = 'session-abc', b = 'session-def';
  const agents = [{id, name:'Coordinator', parentId:null}, ...[a,b].map(key =>
    ({id:key, name:'Worker', runtime:'session', parentId:id, taskId:'<'+key+'>', revision:2, agentPath:'/root/'+key}))];
  const messages = [[id,a,'Assignment'], [a,id,'Result'], [id,a,'Follow-up'], [b,a,'Relay']]
    .map(([from,to,kind],i) => ({from,to,kind,at:100+i,summary:'<metadata>'}));
  const refresh = () => {
    applyActivity({projects:[{key:'p'}], sessions:[{id, project:'p', agents, messages,
      log:[[112,a,'unknown'], [110,a,'stopRequest'], [100,id,'turn']]}]}, 200);
    return teamBoard();
  };
  board.tab = 'messages';
  board.member = a;
  assert.match(refresh(), /Relay[\s\S]*Follow-up[\s\S]*Result[\s\S]*Assignment/);
  board.peer = b;
  const filtered = refresh();
  assert.match(filtered, /Relay[\s\S]*Task &lt;session-def&gt; → Task &lt;session-abc&gt;/);
  assert.doesNotMatch(filtered, /Assignment|Follow-up|Result|metadata|Body not collected/);
  board.tab = 'team';
  assert.match(refresh(), /Latest messages[\s\S]*Relay[\s\S]*Follow-up[\s\S]*Revision 2/);
  board.tab = 'messages';
  agents.pop();
  messages.pop();
  assert.match(refresh(), /Follow-up[\s\S]*Result[\s\S]*Assignment/);
  assert.equal(board.peer, '');
});
