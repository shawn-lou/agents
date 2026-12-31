const metrics = [['Events', 'Activity'], ['Sessions', 'MessagesSquare'], ['Agents', 'Bot']];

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

function spark(list, color, key) {
  const data = summarize(list, state.range, 24).data.map(row => row[0]);
  const d = curve(data, Math.max(1, ...data), 96, 26);
  return `<svg class="spark" viewBox="0 -2 96 30" fill="none" aria-hidden="true" preserveAspectRatio="none">
    <defs><linearGradient id="spark-${key}" x1="0" y1="0" x2="0" y2="1">
      <stop stop-color="${color}" stop-opacity=".33"/><stop offset="1" stop-color="${color}" stop-opacity="0"/>
    </linearGradient></defs>
    <path d="${d} V28 H0 Z" fill="url(#spark-${key})"/>
    <path d="${d}" stroke="${color}" stroke-width="1.7" vector-effect="non-scaling-stroke"/>
  </svg>`;
}

function activityChart(list) {
  const bars = state.style === 'graphite';
  const bins = state.range === 10080 ? (bars ? 84 : 42) : state.range === 60 ? (bars ? 60 : 30) : (bars ? 96 : 48);
  const {totals, data} = summarize(list, state.range, bins);
  const tabs = metrics.map(([name, glyph], i) =>
    `<button data-metric="${i}" aria-pressed="${state.metric === i}">
      <span>${icon(glyph, 17)}${name}</span><strong>${totals[i].toLocaleString('en-US')}</strong>
    </button>`).join('');
  const values = data.map(row => row[state.metric]);
  const max = Math.max(...values);
  const unit = max > 80 ? 10 : max > 20 ? 5 : 1;
  const roof = Math.max(4, Math.ceil(max / (unit * 4)) * unit * 4);
  const grid = Array.from({length: 5}, (_, i) =>
    `<div style="top:${i*25}%"><span>${roof - i*roof/4}</span></div>`).join('');
  const labels = Array.from({length: state.range === 10080 ? 8 : 7}, (_, i) => {
    const age = state.range - (state.range === 10080 ? i * 1440 : i * state.range / 6);
    return `<span>${age === 0 ? 'Now' : state.range === 10080 ? day(age) : clock(age)}</span>`;
  }).join('');
  const path = curve(values, roof, 800, 200);
  const graph = bars ? values.map(value =>
    `<i class="bar" style="height:${value / roof * 100}%"></i>`).join('') :
    `<svg class="area" viewBox="0 0 800 200" preserveAspectRatio="none" fill="none">
      <defs>
        <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
          <stop stop-color="#51ceff" stop-opacity=".52"/><stop offset=".6" stop-color="#3982ff" stop-opacity=".26"/>
          <stop offset="1" stop-color="#3582ff" stop-opacity=".025"/>
        </linearGradient>
        <linearGradient id="stroke">
          <stop stop-color="#7d91ff"/><stop offset=".52" stop-color="#56baff"/>
          <stop offset=".85" stop-color="#75e9ff"/><stop offset="1" stop-color="#62b5ff"/>
        </linearGradient>
      </defs>
      <path d="${path} V200 H0 Z" fill="url(#fill)"/>
      <path class="line" d="${path}" vector-effect="non-scaling-stroke" stroke="url(#stroke)" stroke-width="2.8" stroke-linecap="round"/>
    </svg>`;
  const action = state.wideChart ? 'Minimize2' : 'Maximize2';
  return `<section class="panel chart ${state.wideChart ? 'wide' : ''}" aria-label="Activity">
    <div class="chart-head">
      <div class="metrics" role="group" aria-label="Measure">${tabs}</div>
      <button class="square expand" data-action="expand" aria-label="${state.wideChart ? 'Reduce' : 'Enlarge'} chart">${icon(action, 16)}</button>
    </div>
    <div class="plot" role="slider" tabindex="0" data-values="${values}" data-scale="${roof}"
      aria-label="${metrics[state.metric][0]} by time" aria-valuemin="1" aria-valuemax="${bins}">
      <div class="grid" aria-hidden="true">${grid}</div>
      <div class="drawing" aria-hidden="true">${graph}</div>
      <div class="axis" aria-hidden="true">${labels}</div>
      <div class="crosshair" aria-hidden="true"><span></span></div>
      <output aria-hidden="true"></output>
    </div>
  </section>`;
}

function bindChart() {
  const plot = document.querySelector('.plot');
  if (!plot) return;
  const values = plot.dataset.values.split(',').map(Number);
  const count = values.length;
  const initial = values.indexOf(Math.max(...values.slice(0, Math.ceil(count * .72))));
  const bars = plot.querySelectorAll('.bar');
  const output = plot.querySelector('output');
  const span = state.range / count;
  let pos;
  function show(i) {
    if (i === pos) return;
    bars[pos]?.classList.remove('picked');
    pos = Math.min(count - 1, Math.max(0, i));
    bars[pos]?.classList.add('picked');
    const x = bars.length ? (pos + .5) / count : pos / (count - 1);
    const y = 1 - values[pos] / Number(plot.dataset.scale);
    const time = (count - pos) * span;
    const interval = (state.range === 10080 ? day(time) + ' ' : '') + clock(time) + ' – ' + clock(time - span);
    const metric = metrics[state.metric][0].toLowerCase();
    const text = values[pos] + ' ' + (values[pos] === 1 ? metric.slice(0, -1) : metric);
    plot.style.setProperty('--x', 100 * x + '%');
    plot.style.setProperty('--y', 100 * y + '%');
    output.classList.toggle('below', x < .55 && y < .25);
    output.innerHTML = `<b>${text}</b><span>${interval}</span>`;
    plot.setAttribute('aria-valuenow', pos + 1);
    plot.setAttribute('aria-valuetext', interval + ', ' + text);
  }
  show(initial);
  function track(e) {
    const box = plot.getBoundingClientRect();
    const x = (e.clientX - box.left) / box.width;
    show(bars.length ? Math.floor(x * count) : Math.round(x * (count - 1)));
  }
  plot.onpointermove = plot.onpointerdown = track;
  plot.onpointerleave = e => { if (e.pointerType === 'mouse' && !plot.matches(':focus-visible')) show(initial); };
  plot.onblur = () => show(initial);
  plot.onkeydown = e => {
    const next = {ArrowLeft:pos-1, ArrowRight:pos+1, ArrowUp:pos+1, ArrowDown:pos-1, Home:0, End:count-1};
    if (e.key in next) { e.preventDefault(); show(next[e.key]); }
  };
}
