// Summarize the latest coding per retained paper, without mixing taxonomy versions.
window.ResultsUI = (() => {
  let actor = 'all';
  const t = text => translateText(text);
  // Display hints come from the taxonomy definition (`results`) or from a downstream app
  // (window.CRIVO_RESULTS). Core assumes no field IDs:
  //   {maps: [{title, fields: [id, id, ...]}], split: {fieldId: ','}, list: [fieldId]}
  function hints(definition) {
    const own = definition.results || {}, extra = window.CRIVO_RESULTS || {};
    return {maps: [...(own.maps || []), ...(extra.maps || [])], split: {...extra.split, ...own.split}, list: [...(own.list || []), ...(extra.list || [])]};
  }
  // Pairwise co-occurrences are not additive flows: a paper may choose several values.
  function cooccurrenceMap(items, definition, map) {
    const fields = (map.fields || []).map(id => definition.fields.find(field => field.id === id));
    if (fields.length < 2 || fields.some(field => !field || field.type === 'text')) return '';
    const title = map.title || t('Co-occurrence map');
    const values = (item, field) => {
      const answer = item.coding.data.values?.[field.id];
      const selected = field.type === 'multi' ? answer?.values || [] : answer?.value ? [answer.value] : [];
      return selected.filter(value => !['not_reported', 'unclear'].includes(value));
    };
    const columns = fields.map(field => field.values.map(([id, label]) => ({id, label, count: items.filter(item => values(item, field).includes(id)).length})).filter(node => node.count));
    if (columns.some(column => !column.length)) return `<section class="results-map"><h3 data-no-translate>${esc(title)}</h3><p class="muted">${esc(t('Not enough coded dimensions to draw the map.'))}</p></section>`;
    const rowHeight = 48, last = fields.length - 1;
    const height = Math.max(180, ...columns.map(column => column.length * rowHeight + 40));
    const width = Math.max(1100, 370 + last * 325);
    const xs = fields.map((_, col) => 185 + col * ((width - 370) / last));
    columns.forEach(column => column.forEach((node, index) => { node.y = 45 + index * rowHeight; }));
    const paths = [];
    const linkRows = [];
    for (let col = 0; col < last; col++) {
      for (const from of columns[col]) for (const to of columns[col + 1]) {
        const count = items.filter(item => values(item, fields[col]).includes(from.id) && values(item, fields[col + 1]).includes(to.id)).length;
        if (!count) continue;
        const x1 = xs[col] + 8, x2 = xs[col + 1] - 8;
        linkRows.push(`<li><span data-no-translate>${esc(from.label)} → ${esc(to.label)}</span>: ${count}</li>`);
        paths.push(`<path d="M ${x1} ${from.y} C ${x1 + 110} ${from.y}, ${x2 - 110} ${to.y}, ${x2} ${to.y}" stroke-width="${Math.min(16, 2 + count * 1.2)}"><title>${esc(from.label)} → ${esc(to.label)}: ${count} ${esc(t('papers'))}</title></path>`);
      }
    }
    const nodes = columns.map((column, col) => column.map(node => `<g><rect x="${xs[col] - 7}" y="${node.y - 12}" width="14" height="24" rx="4"/><text x="${col === last ? xs[col] + 15 : xs[col] - 15}" y="${node.y + 4}" text-anchor="${col === last ? 'start' : 'end'}">${esc(node.label)} (${node.count})</text><title>${esc(node.label)}: ${node.count} ${esc(t('papers'))}</title></g>`).join('')).join('');
    const headings = fields.map((field, col) => `<text class="map-heading" x="${xs[col]}" y="18" text-anchor="middle">${esc(field.label)}</text>`).join('');
    const label = `${t('Co-occurrences between')} ${fields.map(field => field.label).join(' · ')}`;
    return `<section class="results-map"><div class="results-card-head"><h3 data-no-translate>${esc(title)}</h3><span>${esc(t('Co-occurrence map'))}</span></div><p class="muted">${esc(t('Links show papers sharing two categories. Papers can appear in multiple links; widths are not additive or causal. Hover for counts.'))}</p><div class="results-map-scroll"><svg class="results-sankey" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(label)}">${headings}<g class="map-links">${paths.join('')}</g><g class="map-nodes">${nodes}</g></svg></div><details class="results-detail"><summary>${esc(t('View connections and counts'))}</summary><ul class="results-link-list">${linkRows.join('')}</ul></details></section>`;
  }
  function render() {
    if (section !== 'results') return;
    const target = document.getElementById('resultsContent');
    const taxonomy = taxonomies.at(-1);
    if (!current || !taxonomy) {
      target.innerHTML = `<div class="empty">${esc(t('Add an article taxonomy to see results.'))}</div>`;
      return;
    }
    const eligible = records.filter(r => !r.duplicate_of && !r.filtered_out && eligibilityOf(r)?.data.decision === 'retain');
    const coded = eligible.map(record => ({record, coding: record.codings?.at(-1)}))
      .filter(item => item.coding?.data.taxonomy_id === taxonomy.id);
    const items = coded.filter(item => actor === 'all' || (item.coding.data.actor_type || 'human') === actor);
    const human = coded.filter(item => (item.coding.data.actor_type || 'human') === 'human').length;
    const paper = item => `<a href="/runs/${encodeURIComponent(current.id)}/coding/${encodeURIComponent(item.record.id)}" data-no-translate>${esc(item.record.data.title || t('Untitled'))}</a>`;
    const response = (item, field) => item.coding.data.values?.[field.id];
    const hint = hints(taxonomy.definition);
    const listed = field => hint.list.includes(field.id);
    const cards = taxonomy.definition.fields.map(field => {
      const answered = items.filter(item => response(item, field));
      const header = `<div class="results-card-head"><h3 data-no-translate>${esc(field.label)}</h3><span>${answered.length} / ${items.length} <span>${esc(t('answered'))}</span></span></div>`;
      if (field.type === 'text' || listed(field)) {
        if (field.type === 'text' && !listed(field)) {
          const separator = hint.split[field.id];
          const counts = new Map();
          answered.forEach(item => {
            const text = response(item, field).text;
            const unique = new Set((separator ? text.split(separator) : [text]).map(value => value.trim()).filter(Boolean));
            for (const name of unique) {
              const key = name.toLocaleLowerCase();
              const entry = counts.get(key) || {label: name, count: 0};
              entry.count++; counts.set(key, entry);
            }
          });
          const bars = [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)).map(({label, count}) => `<div class="results-row"><div><span data-no-translate>${esc(label)}</span><strong>${count} <small>(${answered.length ? Math.round(100 * count / answered.length) : 0}%)</small></strong></div><progress max="${answered.length || 1}" value="${count}"></progress></div>`).join('');
          const entries = answered.map(item => `<li><span data-no-translate>${esc(response(item, field).text)}</span><small>${paper(item)}</small></li>`).join('');
          return `<article class="results-card">${header}<p class="muted">${esc(separator ? `${t('Answers are split at')} “${separator}”; ${t('names are shown as entered.')}` : t('Answers are grouped as entered, ignoring letter case.'))}</p>${bars || `<p class="muted">${esc(t('No answers yet.'))}</p>`}${entries ? `<details class="results-detail"><summary>${esc(t('View individual answers'))}</summary><ul class="results-answers">${entries}</ul></details>` : ''}</article>`;
        }
        const labels = Object.fromEntries([...(field.values || []), ['not_reported', t('Not reported')], ['unclear', t('Unclear')]]);
        const entries = answered.map(item => {
          const answer = response(item, field);
          const value = field.type === 'text' ? answer.text : labels[answer.value] || answer.value;
          return `<li><span data-no-translate>${esc(value)}</span><small>${paper(item)}</small></li>`;
        }).join('');
        const note = field.type !== 'text' ? `<p class="muted">${esc(t('Answers are listed individually and are not counted.'))}</p>` : '';
        return `<article class="results-card">${header}${note}${entries ? `<ul class="results-answers">${entries}</ul>` : `<p class="muted">${esc(t('No answers yet.'))}</p>`}</article>`;
      }
      const options = [...field.values, ['not_reported', t('Not reported')], ['unclear', t('Unclear')]];
      const rows = options.map(([value, label]) => {
        const count = answered.filter(item => {
          const answer = response(item, field);
          return field.type === 'multi' ? answer.values.includes(value) : answer.value === value;
        }).length;
        return `<div class="results-row"><div><span data-no-translate>${esc(label)}</span><strong>${count} <small>(${answered.length ? Math.round(100 * count / answered.length) : 0}%)</small></strong></div><progress max="${answered.length || 1}" value="${count}"></progress></div>`;
      }).join('');
      return `<article class="results-card">${header}${field.type === 'multi' ? `<p class="muted">${esc(t('Multiple answers allowed; percentages may add up to more than 100%.'))}</p>` : ''}${rows}</article>`;
    }).join('');
    target.innerHTML = `<div class="section-title"><div><h2>${esc(t('Results'))}</h2><p class="muted">${esc(t('Latest coding per retained paper'))} · <span data-no-translate>${esc(taxonomy.definition.name)} · v${esc(taxonomy.definition.version)}</span></p></div></div>
      <div class="results-summary"><div><strong>${coded.length} / ${eligible.length}</strong><span>${esc(t('retained papers coded with this version'))}</span></div><div><strong>${human}</strong><span>${esc(t('human codings'))}</span></div><div><strong>${coded.length - human}</strong><span>${esc(t('agent codings — review needed'))}</span></div></div>
      <label class="results-filter">${esc(t('Show codings'))} <select id="resultsActor"><option value="all">${esc(t('All codings'))}</option><option value="human">${esc(t('Human'))}</option><option value="agent">${esc(t('Agent'))}</option></select></label>
      <p class="muted">${esc(t('Agent codings are pre-fills and may require review. Counts use answered papers as the denominator.'))}</p>
      ${hint.maps.map(map => cooccurrenceMap(items, taxonomy.definition, map)).join('')}
      <div class="results-section-heading"><h3>${esc(t('Results by question'))}</h3><p class="muted">${esc(t('Explore the answers for each dimension.'))}</p></div>
      <div class="results-grid">${cards}</div>`;
    target.querySelector('#resultsActor').value = actor;
    target.querySelector('#resultsActor').onchange = event => { actor = event.target.value; render(); };
  }
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'results') render(); });
  return {render};
})();
