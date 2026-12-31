let snapshot = new Date();
let projects = [];
let sessions = [];
const ranges = {60: 'Last hour', 360: 'Last 6 hours', 1440: 'Last 24 hours', 10080: 'Last 7 days'};
const events = {
  turn: ['Turn started', 'MessageSquare'],
  finished: ['Agent turn finished', 'CircleCheck'],
  interact: ['Agent interaction', 'MessagesSquare'],
  cancel: ['Turn interrupted', 'CircleStop'],
  stopRequest: ['Stop requested', 'CircleStop'],
  unknown: ['Turn outcome unknown', 'CircleDashed'],
  failure: ['Turn failed', 'CircleStop'],
  message: ['Agent communication', 'MessagesSquare'],
  open: ['Session started', 'MessageSquare'],
  join: ['Agent started', 'GitBranch'],
  tool: ['Tool used', 'Wrench'],
  compact: ['Compacted', 'Layers'],
  leave: ['Agent stopped', 'CircleStop'],
  stop: ['Turn stopped', 'CircleDashed'],
  end: ['Session ended', 'CircleCheck'],
};

// Rebuild object references once per snapshot, keeping the chart and team in sync.
function applyActivity(data, now) {
  const safeId = id => typeof id === 'string' && /^[a-z0-9-]+$/i.test(id);
  if (data.projects.some(p => !safeId(p.key)) ||
      data.sessions.some(s => !safeId(s.id) || s.agents.some(a => !safeId(a.id)))) {
    throw new Error('Invalid activity identifiers');
  }
  const age = at => Math.max(0, (now - at) / 60000);
  const byProject = new Map(data.projects.map(p => [p.key, p]));
  const next = data.sessions.map(s => {
    const project = byProject.get(s.project);
    const agents = new Map(s.agents.map(a => [a.id, a]));
    const log = s.log.map(([at, id, type]) => ({age: age(at), agent: agents.get(id), type}));
    if (!project || !log.length || log.some(e => !e.agent || !Object.hasOwn(events, e.type))) {
      throw new Error('Incomplete activity snapshot');
    }
    return {...s, project, log, age: log[0].age, last: log[0].type,
      messages: s.messages.map(m => ({...m, age: age(m.at)}))};
  });
  snapshot = new Date(now);
  projects = data.projects;
  sessions = next;
}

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
const ago = age => age < 1 ? 'Just now' : age < 60 ? `${Math.floor(age)}m ago` : age < 1440 ? `${Math.floor(age / 60)}h ago` : `${Math.floor(age / 1440)}d ago`;
