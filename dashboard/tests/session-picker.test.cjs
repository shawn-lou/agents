const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;')
  .replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const source = ['activity.js', 'icons.js', 'team.js']
  .map(file => fs.readFileSync(path.join(__dirname, '../plugin/ui', file), 'utf8')).join('\n');
const sessionRows = vm.runInNewContext(source + '\nsessionRows', {html});

const a = {id: '12345678-1234-1234-1234-1234aabbccdd', title: 'Review changes',
  project: {key: 'one', name: 'Orbit'}, age: 3, agents: [{}]};
const b = {id: '12345678-1234-1234-1234-12341122eeff', title: 'Inspect events',
  project: {key: 'two', name: 'Studio'}, age: 65, agents: [{}, {}]};

function options(rows) {
  return Array.from(rows.matchAll(/<button\b[^>]*>/g), ([tag]) =>
    [tag.match(/data-option="([^"]+)"/)[1], tag.match(/aria-pressed="(true|false)"/)[1]]);
}

test('session search trims and matches title, project, full ID and short ID without changing selection', () => {
  for (const query of ['  reVIEW  ', ' ORBIT ', a.id.toUpperCase(), 'AAbbCCdd']) {
    assert.deepEqual(options(sessionRows([a, b], query, b.id, false)), [[a.id, 'false']], query);
  }
  assert.deepEqual(options(sessionRows([a, b], 'missing', b.id, true)), []);
});

test('identical titles retain separate targets, short IDs and one checked selection', () => {
  const rows = sessionRows([a, {...b, title: a.title, project: a.project}], '', b.id, false);
  assert.deepEqual(options(rows), [[a.id, 'false'], [b.id, 'true']]);
  const text = rows.replace(/<[^>]*>/g, '');
  assert.ok(text.includes(a.id.slice(-8)) && text.includes(b.id.slice(-8)));
  assert.doesNotMatch(text, /Orbit/);
});

test('All sessions is selectable only when the view allows aggregation', () => {
  const rows = query => sessionRows([a, b], query, '*', true);
  assert.deepEqual(options(rows('')), [['*', 'true'], [a.id, 'false'], [b.id, 'false']]);
  assert.deepEqual(options(rows('ALL SESSIONS')), [['*', 'true']]);
  assert.deepEqual(options(sessionRows([a, b], 'all sessions', a.id, false)), []);
});

test('titles and cross-project metadata are escaped as text', () => {
  const title = 'Audit <img> & "preview"';
  const project = {key: 'three', name: 'Reports <b> & Charts'};
  const rows = sessionRows([a, {...b, title, project}], 'audit', b.id, false);
  assert.ok(rows.includes(html(title)));
  assert.ok(rows.includes(html(project.name)));
  assert.doesNotMatch(rows, /<img>|Reports <b>/);
  assert.match(rows, /2 agents/);
  assert.match(rows, /1h ago/);
});
