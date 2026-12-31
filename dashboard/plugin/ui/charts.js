const metrics = ['Events', 'Sessions', 'Agents'];

// Interpolate between observed counts without overshooting local peaks or zero.
function curve(values, max, w, h) {
  const step = w / (values.length - 1);
  const y = values.map(v => h - v / max * h);
  const slope = y.map((v, i) => {
    const a = v - y[i - 1], b = y[i + 1] - v;
    return a * b > 0 ? 2 * a * b / (a + b) : 0;
  });
  return y.slice(1).reduce((d, v, i) => d + ` C${(i + 1/3)*step} ${y[i]+slope[i]/3} ${(i + 2/3)*step} ${v-slope[i+1]/3} ${(i+1)*step} ${v}`, 'M0 ' + y[0]);
}

function spark(list) {
  const data = summarize(list, state.range, 24).data.map(row => row[0]);
  const d = curve(data, Math.max(1, ...data), 96, 26);
  return `<svg class="spark" viewBox="0 -2 96 30" fill="none" aria-hidden="true" preserveAspectRatio="none">
    <path d="${d}" stroke="currentColor" stroke-width="1.4" vector-effect="non-scaling-stroke"/>
  </svg>`;
}

function activityChart(list) {
  const bins = state.range === 10080 ? 42 : state.range === 60 ? 30 : 48;
  const {totals, data} = summarize(list, state.range, bins);
  const tabs = metrics.map((name, i) =>
    `<button data-metric="${i}" aria-pressed="${state.metric === i}">
      <span>${name}</span><strong>${totals[i].toLocaleString('en-US')}</strong>
    </button>`).join('');
  const values = data.map(row => row[state.metric]);
  const max = Math.max(...values);
  const unit = max > 80 ? 10 : max > 20 ? 5 : 1;
  const roof = Math.max(4, Math.ceil(max / (unit * 4)) * unit * 4);
  const grid = Array.from({length: 5}, (_, i) =>
    `<div style="top:${i*25}%"><span>${roof - i*roof/4}</span></div>`).join('');
  const ticks = state.range === 10080 ? 7 : 6;
  const labels = Array.from({length: ticks + 1}, (_, i) => {
    const age = state.range - i * state.range / ticks;
    return `<span style="left:${100 * i / ticks}%">${age === 0 ? 'Now' : state.range === 10080 ? day(age) : clock(age)}</span>`;
  }).join('');
  const path = curve(values, roof, 800, 200);
  const action = state.wideChart ? 'Minimize2' : 'Maximize2';
  return `<section class="chart ${state.wideChart ? 'wide' : ''}" aria-label="Activity">
    <div class="metrics" role="group" aria-label="Measure">
      ${tabs}
      <button class="square" data-action="expand" aria-label="${state.wideChart ? 'Reduce' : 'Enlarge'} chart">${icon(action, 15)}</button>
    </div>
    <div class="plot" role="slider" tabindex="0" data-values="${values}" data-scale="${roof}"
      aria-label="${metrics[state.metric]} by time" aria-valuemin="1" aria-valuemax="${bins}">
      <div class="grid" aria-hidden="true">${grid}</div>
      <svg class="drawing" viewBox="0 0 800 200" preserveAspectRatio="none" aria-hidden="true">
        <path d="${path} V200 H0 Z" fill="currentColor" fill-opacity=".09"/>
        <path d="${path}" fill="none" stroke="currentColor" stroke-width="1.8" vector-effect="non-scaling-stroke"/>
      </svg>
      <div class="axis" aria-hidden="true">${labels}</div>
      <div class="crosshair" aria-hidden="true"></div>
      <output aria-hidden="true"></output>
    </div>
  </section>`;
}

function bindChart() {
  const plot = document.querySelector('.plot');
  if (!plot) return;
  const values = plot.dataset.values.split(',').map(Number);
  const count = values.length;
  const output = plot.querySelector('output');
  const span = state.range / count;
  let pos;
  function show(i) {
    if (i === pos) return;
    pos = Math.min(count - 1, Math.max(0, i));
    const x = pos / (count - 1);
    const y = 1 - values[pos] / Number(plot.dataset.scale);
    const time = (count - pos) * span;
    const interval = (state.range === 10080 ? day(time) + ' ' : '') + clock(time) + ' – ' + clock(time - span);
    const metric = metrics[state.metric].toLowerCase();
    const text = values[pos] + ' ' + (values[pos] === 1 ? metric.slice(0, -1) : metric);
    plot.style.setProperty('--x', 100 * x + '%');
    plot.style.setProperty('--y', 100 * y + '%');
    output.classList.toggle('below', y < .5);
    output.innerHTML = `<b>${text}</b><span>${interval}</span>`;
    plot.setAttribute('aria-valuenow', pos + 1);
    plot.setAttribute('aria-valuetext', interval + ', ' + text);
  }
  show(count - 1);
  function track(e) {
    const box = plot.getBoundingClientRect();
    show(Math.round((e.clientX - box.left) / box.width * (count - 1)));
  }
  plot.onpointermove = plot.onpointerdown = track;
  plot.onkeydown = e => {
    const next = {ArrowLeft:pos-1, ArrowRight:pos+1, ArrowUp:pos+1, ArrowDown:pos-1, Home:0, End:count-1};
    if (e.key in next) { e.preventDefault(); show(next[e.key]); }
  };
}
