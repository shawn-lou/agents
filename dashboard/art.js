function icon(name, size = 18) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"
    aria-hidden="true">${icons[name]}</svg>`;
}

function mark(project, size = 34) {
  const shapes = {
    agents: `<path fill="#3356d4" d="M20 19 38 25 20 36 2 25Z"/>
      <path fill="#638dff" d="M2 25 20 35 38 25v2L20 38 2 27Z"/>
      <path fill="#5781ff" d="M20 11 38 18 20 29 2 18Z"/>
      <path fill="#92caff" d="m2 18 18 9 18-9v2L20 31 2 20Z"/>
      <path fill="#b0ddff" d="M20 2 38 12 20 22 2 12Z"/>
      <path fill="#73b5ff" d="M2 12 20 22 38 12v2L20 24 2 14Z"/>`,
    studio: `<g transform="rotate(30 20 20)">
      <rect x="4" y="12" width="12" height="25" rx="6" fill="#855ef8"/>
      <rect x="14" y="2" width="12" height="36" rx="6" fill="#ad8aff"/>
      <rect x="24" y="3" width="12" height="25" rx="6" fill="#d9c2ff"/></g>`,
    atlas: `<path fill="#128c7b" d="m20 2 17 33H3Z"/><path fill="#5ce0be" d="m20 2 4 8-12 25H3Z"/>
      <path fill="#9fffe7" d="m20 2 17 33-12-9Z"/><path fill="#41c7a9" d="M12 35 25 26 37 35Z"/>`,
    ember: Array.from({length: 8}, (_, i) =>
      `<rect width="8.4" height="15" rx="4.2" x="15.8" y="1" fill="${['#ffe0ba','#ffb27d','#ff896e','#ff6b5e','#e94a51','#ff6b5e','#ff896e','#ffb27d'][i]}" transform="rotate(${45*i} 20 20)"/>`).join(''),
    docs: `<path fill="#f4a633" d="M2 5q10 0 18 6v26Q10 31 2 31Z"/>
      <path fill="#ffdd86" d="M38 5q-10 0-18 6v26q10-6 18-6Z"/>
      <path fill="#ffbf4d" d="m23 9 10-7v26l-10 6Z"/>`,
  };
  return `<svg class="mark" width="${size}" height="${size}" aria-hidden="true" viewBox="0 0 40 40">${shapes[project.key]}</svg>`;
}

// The visor and the number of antennae distinguish the three roles at small sizes.
function avatar(agent, size = 27) {
  const color = ['#8bbfff', '#bea2ff', '#83deca', '#ffb991', '#ff9cbf'][agent.index];
  const crown = [
    '<path d="m11 10-2-4m10 4 2-4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
    '<path d="M15 6v5" stroke="currentColor" stroke-width="1.6"/><circle cx="15" cy="6" r="2" fill="currentColor"/>',
    '',
  ][Math.min(agent.index, 2)];
  return `<span class="avatar" style="--avatar:${color};width:${size}px;height:${size}px" role="img"
    aria-label="${agent.name}" title="${agent.name}">
    <svg viewBox="0 0 30 30" aria-hidden="true">${crown}
      <rect x="5" y="9" width="20" height="14.5" rx="6.8" fill="currentColor"/>
      <rect x="11" y="13" width="2.4" height="5" rx="1.2" fill="${color}"/>
      <rect x="17.5" y="13" width="2.4" height="5" rx="1.2" fill="${color}"/>
    </svg></span>`;
}

function crew(agents) {
  const more = agents.length - 3;
  return `<span class="crew">${agents.slice(0, 3).map(a => avatar(a)).join('')}
    ${more > 0 ? `<span class="more" title="${more} more agents">+${more}</span>` : ''}</span>`;
}
