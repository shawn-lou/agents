// A fixed demo snapshot. All times are minutes before 18:00.
snapshot = new Date(2026, 11, 30, 18);
projects = [
  { key: 'agents', name: 'Agents', demo: 's-42' },
  { key: 'studio', name: 'Studio', demo: 's-41' },
  { key: 'atlas', name: 'Atlas API', demo: 's-40' },
  { key: 'ember', name: 'Ember', demo: 's-38' },
  { key: 'docs', name: 'Docs', demo: 's-37' },
];

// Title, project, latest event age, duration, team size, event type, tool count.
const activity = [
  ['Design the agent dashboard', 0, 1, 49, 5, 'tool', 30],
  ['Refine the motion system', 1, 3, 35, 3, 'join', 21],
  ['Add cursor pagination', 2, 8, 84, 4, 'stop', 38],
  ['Review profile conversions', 0, 14, 12, 2, 'leave', 8],
  ['Build a color palette', 3, 23, 71, 3, 'end', 22],
  ['Write the setup guide', 4, 37, 59, 2, 'end', 29],
  ['Update the component library', 1, 58, 68, 4, 'tool', 25],
  ['Verify the project picker', 0, 82, 104, 3, 'end', 45],
  ['Polish checkout states', 3, 123, 48, 3, 'stop', 27],
  ['Index agent events', 2, 135, 73, 4, 'end', 50],
  ['Sketch navigation options', 1, 157, 25, 2, 'end', 20],
  ['Compare hook metadata', 0, 191, 52, 3, 'end', 22],
  ['Update the command reference', 4, 231, 35, 1, 'stop', 13],
  ['Implement keyboard navigation', 1, 275, 78, 5, 'end', 31],
  ['Design the session timeline', 0, 299, 102, 4, 'end', 40],
  ['Validate event filters', 2, 308, 64, 4, 'end', 26],
  ['Prototype the activity chart', 0, 322, 70, 3, 'end', 22],
  ['Review the icon set', 1, 336, 30, 2, 'end', 12],
  ['Refactor the project lookup', 0, 366, 59, 4, 'end', 32],
  ['Improve the empty state', 3, 417, 92, 2, 'end', 28],
  ['Check distribution examples', 4, 480, 55, 1, 'end', 22],
  ['Plan a local event collector', 0, 506, 97, 3, 'end', 45],
  ['Build preview components', 1, 536, 66, 4, 'end', 58],
  ['Review timestamp handling', 2, 609, 79, 3, 'end', 35],
  ['Explore profile validation', 0, 676, 86, 2, 'end', 48],
  ['Revise the installation notes', 4, 758, 96, 2, 'end', 24],
  ['Tune the loading animation', 3, 823, 130, 2, 'end', 41],
  ['Test session boundaries', 2, 944, 125, 3, 'end', 62],
  ['Add typography tokens', 1, 1011, 85, 4, 'end', 65],
  ['Review the leader profile', 0, 1076, 87, 3, 'end', 42],
  ['Check the search index', 4, 1152, 84, 1, 'end', 29],
  ['Adjust the workspace layout', 1, 1228, 92, 3, 'end', 49],
  ['Compare agent roles', 0, 1242, 115, 4, 'end', 77],
  ['Build the product grid', 3, 1331, 50, 2, 'end', 35],
  ['Document response shapes', 2, 1387, 76, 2, 'end', 23],
  ['Plan accessibility checks', 1, 1500, 21, 1, 'end', 10],
  ['Draft a test plan', 0, 1800, 90, 2, 'end', 35],
  ['Prepare the v1 checklist', 4, 2990, 120, 3, 'end', 39],
  ['Review rendering performance', 3, 4700, 149, 4, 'end', 76],
  ['Map endpoint ownership', 2, 6100, 98, 2, 'end', 32],
  ['Review button states', 1, 7450, 82, 3, 'end', 46],
  ['Define the coordinator role', 0, 9210, 57, 1, 'end', 23],
];

// Explicit sample reporting lines, independent of the order of events or messages.
// Parent index, assignment, effort, input tokens, output tokens, occupied context.
const demoTeam = [
  [null, 'Coordinate the dashboard design', 'Medium', 198240, 9320, 67840],
  [0, 'Own the Codex panel', 'High', 150320, 14860, 104960],
  [1, 'Build the narrow layout', 'Medium', 82500, 5340, 43520],
  [1, 'Draw the activity chart', 'High', 47280, 3980, 37120],
  [0, 'Review keyboard navigation', 'Low', 12980, 1720, 11520],
];

const demoTasks = [
  {id: 'T1', owner: '/root/panel/layout', title: demoTeam[2][1], status: 'done',
    scope: 'ui/codex.css', dependencies: [], revision: 2},
  {id: 'T2', owner: '/root/panel/chart', title: demoTeam[3][1], status: 'running',
    scope: 'ui/charts.js', dependencies: ['T1'], revision: 2},
  {id: 'T3', owner: '/root/review', title: demoTeam[4][1], status: 'blocked',
    scope: 'Session picker and chart controls', dependencies: ['T1', 'T2'], revision: 1},
];

// Minutes before the last event, sender, recipient, kind and illustrative summary.
const demoMessages = [
  [38, 0, 1, 'Assignment', 'Design a single column for the Codex panel. Keep all four views accessible.'],
  [35, 1, 0, 'Plan', 'I’ll split the layout and chart work, then check them together.'],
  [27, 1, 2, 'Assignment', 'Build the session list and view switcher at 300 px.'],
  [19, 2, 1, 'Update', 'Session titles now wrap above the project and event details.'],
  [16, 1, 3, 'Assignment', 'Fit the activity chart into the available panel width.'],
  [13, 3, 2, 'Question', 'How much width is left for the chart after the side margins?'],
  [12, 2, 3, 'Reply', 'At 300 px the chart has 264 px before the axis labels.'],
  [9, 3, 1, 'Update', 'Four time labels fit. The arrow keys still reach every interval.'],
  [7, 1, 0, 'Review', 'The layout and chart are ready for a keyboard check.'],
  [5, 0, 4, 'Assignment', 'Check keyboard navigation from the chart to the session list.'],
  [3, 4, 2, 'Question', 'Where should focus return after dismissing the view menu?'],
  [2, 2, 4, 'Reply', 'Return focus to the title button. Escape should close only the open menu.'],
  [1, 4, 0, 'Update', 'Chart navigation passed. I’m checking focus after the menu closes.'],
];

function sampleAgents(id, size, last, index) {
  return demoTeam.slice(0, size).map(([parent, task, effort, input, output, used], i) => {
    const missing = last === 'join' && i === size - 1;
    const status = id === 's-42' ? ['working', 'working', 'completed', 'working', 'interrupted'][i] :
      missing ? 'unknown' : ['end', 'stop'].includes(last) ? 'completed' :
      last === 'leave' && i === size - 1 ? 'closed' : 'working';
    const scale = value => Math.round(value / (1 + index % 9));
    return {
      id: id + '-' + i, name: ['Coordinator', 'Leader'][i] || 'Worker ' + (i - 1),
      parentId: parent === null ? null : id + '-' + parent, status,
      task: id === 's-42' ? task : null,
      model: 'GPT-6.3 Astra', effort: missing ? null : effort,
      usage: missing ? null : {input: scale(input), output: scale(output)},
      context: missing ? null : {used: scale(used), limit: 128000},
    };
  });
}

function sampleMessages(id, agents, age, log) {
  if (id === 's-42') {
    return demoMessages.map(([offset, from, to, kind, summary]) =>
      ({age: age + offset, from: agents[from].id, to: agents[to].id, kind, summary}));
  }
  // Secondary examples contain only a brief handoff for each sampled delegation.
  return log.filter(e => e.type === 'join').map(({agent, age}) => ({
    age, from: agent.parentId, to: agent.id, kind: 'Assignment',
    summary: ['Coordinate implementation and review.', 'Implement the change.',
      'Check edge cases and share the results.', 'Review the outcome independently.'][agents.indexOf(agent) - 1],
  }));
}

sessions = activity.map(([title, project, age, span, size, last, count], index) => {
  const id = 's-' + (42 - index);
  const agents = sampleAgents(id, size, last, index);
  const log = [];
  const add = (type, actor, offset) => log.push({type, agent: agents[actor], age: age + offset});
  add('open', 0, span);
  const late = last === 'join' ? 1 : 0;
  const joins = agents.map((a, i) => span * (1 - .89 * i / Math.max(1, size - 1)));
  for (let i = 1; i < size - late; i++) add('join', i, joins[i]);
  for (let i = 0; i < count; i++) {
    const offset = span * (0.08 + 0.72 * (count - i) / (count + 1));
    const present = joins.slice(0, size - late).filter(t => t >= offset).length;
    if (i > 0 && i % 25 === 0) add('compact', 0, offset);
    else add('tool', (i + index) % present, offset);
  }
  if (last === 'end' || last === 'stop') {
    for (let i = size - 1; i > 0; i--) add('leave', i, span * 0.015 * i);
  }
  if (last === 'end') add('stop', 0, span * 0.006);
  add(last, last === 'end' || last === 'stop' ? 0 : size - 1, 0);
  log.sort((a, b) => a.age - b.age);
  return {id, title, project: projects[project], age, agents, log, last,
    tasks: id === 's-42' ? demoTasks : [],
    messages: sampleMessages(id, agents, age, log)};
});
