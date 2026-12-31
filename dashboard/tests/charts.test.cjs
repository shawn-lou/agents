const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ui = file => fs.readFileSync(path.join(__dirname, '../plugin/ui', file), 'utf8');

test('Project activity uses a flatter responsive plot while enlargement keeps the same data', () => {
  const css = ui('codex.css');
  assert.match(css, /^\.plot\s*\{[^}]*height:\s*clamp\(96px,\s*24vw,\s*160px\)/m);
  assert.match(css, /^\.wide \.plot\s*\{[^}]*height:\s*clamp\(250px,\s*54vh,\s*580px\)/m);
  const state = {metric:0, range:60, wideChart:false};
  const chart = vm.runInNewContext(ui('activity.js') + '\n' + ui('charts.js') + '\nactivityChart',
    {state, icon:() => ''});
  const session = {id:'session', log:[{age:1, agent:{id:'agent'}}]};
  const compact = chart([session]);
  assert.match(compact, /aria-label="Enlarge chart"/);
  assert.doesNotMatch(compact, /class="chart wide"/);
  state.wideChart = true;
  const expanded = chart([session]);
  assert.match(expanded, /class="chart wide"/);
  assert.match(expanded, /aria-label="Reduce chart"/);
  const values = markup => markup.match(/data-values="([^"]+)"/)[1].split(',').map(Number);
  assert.equal(values(compact).at(-1), 1);
  assert.deepEqual(values(expanded), values(compact));
});
