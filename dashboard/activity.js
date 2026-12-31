// A fixed local snapshot for comparing the two designs. All times are minutes before 18:00.
const snapshot = new Date(2026, 11, 30, 18);
const projects = [
  { key: 'agents', name: 'Agents', color: '#76b6ff' },
  { key: 'studio', name: 'Studio', color: '#b692ff' },
  { key: 'atlas', name: 'Atlas API', color: '#54dabe' },
  { key: 'ember', name: 'Ember', color: '#ff927a' },
  { key: 'docs', name: 'Docs', color: '#ffd17b' },
];
const ranges = {60: 'Last hour', 360: 'Last 6 hours', 1440: 'Last 24 hours', 10080: 'Last 7 days'};
const events = {
  open: ['Session started', 'MessageSquare', 'blue'],
  join: ['Agent started', 'GitBranch', 'green'],
  tool: ['Tool used', 'Wrench', 'blue'],
  compact: ['Compacted', 'Layers', 'violet'],
  leave: ['Agent stopped', 'CircleStop', 'violet'],
  stop: ['Turn stopped', 'CircleDashed', 'orange'],
  end: ['Session ended', 'CircleCheck', 'gray'],
};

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

const sessions = activity.map(([title, project, age, span, size, last, count], index) => {
  const id = 's-' + (42 - index);
  const agents = Array.from({length: size}, (_, i) => ({
    id: id + '-' + i, index: i, name: ['Coordinator', 'Leader'][i] || 'Worker ' + (i - 1),
  }));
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
  return {id, title, project: projects[project], age, agents, log, last};
});

function summarize(list, range, bins) {
  const bucket = () => ({events: 0, sessions: new Set(), agents: new Set()});
  const total = bucket();
  const data = Array.from({length: bins}, bucket);
  const increment = (group, id, agent) => {
    group.events++;
    group.sessions.add(id);
    group.agents.add(agent.id);
  };
  for (const s of list) {
    for (const e of s.log) {
      if (e.age >= range) break;
      const pos = Math.floor(e.age / range * bins);
      increment(total, s.id, e.agent);
      increment(data[bins - pos - 1], s.id, e.agent);
    }
  }
  const counts = group => [group.events, group.sessions.size, group.agents.size];
  return {totals: counts(total), data: data.map(counts)};
}

const eventDate = age => new Date(snapshot.getTime() - age * 60000);
const clock = (age, seconds = false) => eventDate(age).toTimeString().slice(0, seconds ? 8 : 5);
const day = age => eventDate(age).toLocaleDateString('en-US', {month: 'short', day: 'numeric'});
const ago = age => age < 60 ? `${age}m ago` : age < 1440 ? `${Math.floor(age / 60)}h ago` : `${Math.floor(age / 1440)}d ago`;
