// Summarize the latest coding per retained paper, without mixing taxonomy versions.
window.ResultsUI = (() => {
  let actor = 'all';
  const t = text => translateText(text);
  let selections = [];
  function selection(label, items) {
    const index = selections.push({label, ids: items.map(item => item.record.id)}) - 1;
    return `data-results-selection="${index}"`;
  }
  // Display-only aliases; original coding text remains unchanged and available below the chart.
  const countries = {
    'united states': ['United States', 'North America'], 'usa': ['United States', 'North America'], 'us': ['United States', 'North America'], 'u.s.': ['United States', 'North America'], 'u.s.a.': ['United States', 'North America'],
    'ca': ['Canada', 'North America'], 'canada': ['Canada', 'North America'], 'br': ['Brazil', 'South America'], 'brazil': ['Brazil', 'South America'], 'brasil': ['Brazil', 'South America'],
    'de': ['Germany', 'Europe'], 'germany': ['Germany', 'Europe'], 'netherlands': ['Netherlands', 'Europe'], 'the netherlands': ['Netherlands', 'Europe'], 'switzerland': ['Switzerland', 'Europe'],
    'pk': ['Pakistan', 'Asia'], 'pakistan': ['Pakistan', 'Asia'], 'indonesia': ['Indonesia', 'Asia'], 'taiwan': ['Taiwan', 'Asia'],
    'gb': ['United Kingdom', 'Europe'], 'united kingdom': ['United Kingdom', 'Europe'], 'uk': ['United Kingdom', 'Europe'], 'u.k.': ['United Kingdom', 'Europe'],
    'south korea': ['South Korea', 'Asia'], 'republic of korea': ['South Korea', 'Asia'], 'australia': ['Australia', 'Oceania'],
  };
  function geography(text) {
    const cleaned = text.replace(/\([^)]*\)/g, '');
    const pieces = cleaned.split(/[,;]+/).map(value => value.trim()).filter(Boolean);
    const unique = new Map();
    for (const value of pieces) {
      const key = value.toLocaleLowerCase().replace(/\s+/g, ' ');
      const known = countries[key];
      const missing = ['not_reported', 'not reported', 'unclear', 'unknown'].includes(key);
      const global = ['global', 'worldwide', 'international'].includes(key);
      const regionNames = {'north america': 'North America', 'south america': 'South America', 'europe': 'Europe', 'asia': 'Asia', 'africa': 'Africa', 'oceania': 'Oceania'};
      const namedRegion = regionNames[key];
      const label = known?.[0] || (namedRegion ? t(namedRegion) : missing ? t('Not reported / unclear') : global ? t('Global / unrestricted') : value);
      const region = (known ? t(known[1]) : '') || (namedRegion ? t(namedRegion) : missing ? t('Not reported / unclear') : global ? t('Global / unrestricted') : t('Unclassified'));
      unique.set(label.toLocaleLowerCase(), {label, region});
    }
    return [...unique.values()];
  }
  // Pairwise co-occurrences are not additive flows: a paper may choose several values.
  function politicalMap(items, definition) {
    const ids = ['platforms', 'political_outcome', 'direction'];
    const fields = ids.map(id => definition.fields.find(field => field.id === id));
    if (fields.some(field => !field)) return '';
    const values = (item, field) => {
      const answer = item.coding.data.values?.[field.id];
      const selected = field.type === 'multi' ? answer?.values || [] : answer?.value ? [answer.value] : [];
      return selected.filter(value => !['not_reported', 'unclear'].includes(value));
    };
    const columns = fields.map(field => field.values.map(([id, label]) => ({id, label, count: items.filter(item => values(item, field).includes(id)).length})).filter(node => node.count));
    if (columns.some(column => !column.length)) return `<section class="results-map"><h3>${esc(t('Political dimensions'))}</h3><p class="muted">${esc(t('Not enough coded dimensions to draw the map.'))}</p></section>`;
    const rowHeight = 48;
    const height = Math.max(180, ...columns.map(column => column.length * rowHeight + 40));
    const xs = [185, 510, 835];
    columns.forEach(column => column.forEach((node, index) => { node.y = 45 + index * rowHeight; }));
    const paths = [];
    const linkRows = [];
    for (let col = 0; col < 2; col++) {
      for (const from of columns[col]) for (const to of columns[col + 1]) {
        const matches = items.filter(item => values(item, fields[col]).includes(from.id) && values(item, fields[col + 1]).includes(to.id));
        const count = matches.length;
        if (!count) continue;
        const x1 = xs[col] + 8, x2 = xs[col + 1] - 8;
        linkRows.push(`<li><button type="button" class="results-link" ${selection(`${from.label} → ${to.label}`, matches)}><span data-no-translate>${esc(from.label)} → ${esc(to.label)}</span>: ${count} ${esc(t('papers'))}</button></li>`);
        paths.push(`<path tabindex="0" role="button" aria-label="${esc(`${from.label} → ${to.label}: ${count} ${t('papers')}`)}" ${selection(`${from.label} → ${to.label}`, matches)} d="M ${x1} ${from.y} C ${x1 + 110} ${from.y}, ${x2 - 110} ${to.y}, ${x2} ${to.y}" stroke-width="${Math.min(16, 2 + count * 1.2)}"><title>${esc(from.label)} → ${esc(to.label)}: ${count} ${esc(t('papers'))}</title></path>`);
      }
    }
    const nodes = columns.map((column, col) => column.map(node => `<g tabindex="0" role="button" aria-label="${esc(`${node.label}: ${node.count} ${t('papers')}`)}" ${selection(node.label, items.filter(item => values(item, fields[col]).includes(node.id)))}><rect x="${xs[col] - 7}" y="${node.y - 12}" width="14" height="24" rx="4"/><text x="${col === 2 ? xs[col] + 15 : xs[col] - 15}" y="${node.y + 4}" text-anchor="${col === 2 ? 'start' : 'end'}">${esc(node.label)} (${node.count})</text><title>${esc(node.label)}: ${node.count} ${esc(t('papers'))}</title></g>`).join('')).join('');
    const headings = fields.map((field, col) => `<text class="map-heading" x="${xs[col]}" y="18" text-anchor="middle">${esc(field.label)}</text>`).join('');
    return `<section class="results-map"><div class="results-card-head"><h3>${esc(t('Political dimensions'))}</h3><span>${esc(t('Co-occurrence map'))}</span></div><p class="muted">${esc(t('Read left to right: platform studied → political outcome → partisan direction reported. Node counts are papers in each category.'))}</p><p class="muted">${esc(t('Links show papers sharing two categories. Papers can appear in multiple links; widths are not additive or causal. Hover for counts.'))} ${esc(t('Select a node or connection to explore those papers. Missing and unclear responses are omitted from the map.'))}</p><div class="results-map-scroll"><svg class="results-sankey" viewBox="0 0 1100 ${height}" role="img" aria-label="${esc(t('Co-occurrences between platform, political outcome and partisan direction'))}">${headings}<g class="map-links">${paths.join('')}</g><g class="map-nodes">${nodes}</g></svg></div><details class="results-detail"><summary>${esc(t('View connections and counts'))}</summary><ul class="results-link-list">${linkRows.join('')}</ul></details></section>`;
  }
  function render() {
    if (section !== 'results') return;
    const target = document.getElementById('resultsContent');
    selections = [];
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
    const cards = taxonomy.definition.fields.map(field => {
      const answered = items.filter(item => response(item, field));
      const header = `<div class="results-card-head"><h3 data-no-translate>${esc(field.label)}</h3><span>${answered.length} / ${items.length} <span>${esc(t('answered'))}</span></span></div>`;
      if (field.type === 'text' || field.id === 'main_finding') {
        if (field.type === 'text' && field.id !== 'finding_summary') {
          const counts = new Map(), regions = new Map();
          answered.forEach(item => {
            const text = response(item, field).text;
            const entries = field.id === 'country' ? geography(text) : [{label: text.trim()}];
            const seenRegions = new Set();
            for (const entry of entries) {
              const key = entry.label.toLocaleLowerCase();
              if (!counts.has(key)) counts.set(key, {label: entry.label, items: []});
              counts.get(key).items.push(item);
              if (entry.region) seenRegions.add(entry.region);
            }
            for (const region of seenRegions) {
              if (!regions.has(region)) regions.set(region, {label: region, items: []});
              regions.get(region).items.push(item);
            }
          });
          const chart = groups => [...groups.values()].sort((a, b) => b.items.length - a.items.length || a.label.localeCompare(b.label)).map(({label, items: matching}) => `<button type="button" class="results-row results-bar" ${selection(`${field.label}: ${label}`, matching)}><span class="results-bar-label"><span data-no-translate>${esc(label)}</span><strong>${matching.length} <small>(${answered.length ? Math.round(100 * matching.length / answered.length) : 0}%)</small></strong></span><progress max="${answered.length || 1}" value="${matching.length}"></progress></button>`).join('');
          const bars = chart(counts);
          const entries = answered.map(item => `<li><span data-no-translate>${esc(response(item, field).text)}</span><small>${paper(item)}</small></li>`).join('');
          return `<article class="results-card">${header}<p class="muted">${esc(t(field.id === 'country' ? 'Country names are standardized for display; original entries are preserved. Click a bar to explore its papers.' : 'Answers are grouped as entered, ignoring letter case. Click a bar to explore its papers.'))}</p>${field.id === 'country' && regions.size ? `<h4>${esc(t('Regions'))}</h4>${chart(regions)}<h4>${esc(t('Countries and coverage'))}</h4>` : ''}${bars || `<p class="muted">${esc(t('No answers yet.'))}</p>`}${entries ? `<details class="results-detail"><summary>${esc(t('View individual answers'))}</summary><ul class="results-answers">${entries}</ul></details>` : ''}</article>`;
        }
        const labels = Object.fromEntries([...(field.values || []), ['not_reported', t('Not reported')], ['unclear', t('Unclear')]]);
        const entries = answered.map(item => {
          const answer = response(item, field);
          const value = field.type === 'text' ? answer.text : labels[answer.value] || answer.value;
          return `<li><span data-no-translate>${esc(value)}</span><small>${paper(item)}</small></li>`;
        }).join('');
        const note = field.id === 'main_finding' ? `<p class="muted">${esc(t('Findings are listed individually and are not counted.'))}</p>` : '';
        return `<article class="results-card">${header}${note}${entries ? `<ul class="results-answers">${entries}</ul>` : `<p class="muted">${esc(t('No answers yet.'))}</p>`}</article>`;
      }
      const options = [...field.values, ['not_reported', t('Not reported')], ['unclear', t('Unclear')]];
      const rows = options.map(([value, label]) => {
        const matching = answered.filter(item => {
          const answer = response(item, field);
          return field.type === 'multi' ? answer.values.includes(value) : answer.value === value;
        });
        const count = matching.length;
        return `<button type="button" class="results-row results-bar" ${selection(`${field.label}: ${label}`, matching)}><span class="results-bar-label"><span data-no-translate>${esc(label)}</span><strong>${count} <small>(${answered.length ? Math.round(100 * count / answered.length) : 0}%)</small></strong></span><progress max="${answered.length || 1}" value="${count}"></progress></button>`;
      }).join('');
      return `<article class="results-card">${header}${field.type === 'multi' ? `<p class="muted">${esc(t('Multiple answers allowed; percentages may add up to more than 100%.'))}</p>` : ''}${rows}</article>`;
    }).join('');
    target.innerHTML = `<div class="section-title"><div><h2>${esc(t('Results'))}</h2><p class="muted">${esc(t('Latest coding per retained paper'))} · <span data-no-translate>${esc(taxonomy.definition.name)} · v${esc(taxonomy.definition.version)}</span></p></div></div>
      <div class="results-summary"><div><strong>${coded.length} / ${eligible.length}</strong><span>${esc(t('retained papers coded with this version'))}</span></div><div><strong>${human}</strong><span>${esc(t('human codings'))}</span></div><div><strong>${coded.length - human}</strong><span>${esc(t('agent codings — review needed'))}</span></div></div>
      <label class="results-filter">${esc(t('Show codings'))} <select id="resultsActor"><option value="all">${esc(t('All codings'))}</option><option value="human">${esc(t('Human'))}</option><option value="agent">${esc(t('Agent'))}</option></select></label>
      <p class="muted">${esc(t('Agent codings are pre-fills and may require review. Counts use answered papers as the denominator.'))}</p>
      ${politicalMap(items, taxonomy.definition)}
      <div class="results-section-heading"><h3>${esc(t('Results by question'))}</h3><p class="muted">${esc(t('Explore the answers for each dimension.'))}</p></div>
      <div class="results-grid">${cards}</div>`;
    target.querySelectorAll('[data-results-selection]').forEach(element => {
      const open = () => { const choice = selections[Number(element.dataset.resultsSelection)]; window.ExplorerUI.showResults(choice.label, choice.ids); };
      element.addEventListener('click', open);
      if (element.namespaceURI === 'http://www.w3.org/2000/svg') element.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); open(); } });
    });
    target.querySelector('#resultsActor').value = actor;
    target.querySelector('#resultsActor').onchange = event => { actor = event.target.value; render(); };
  }
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'results') render(); });
  return {render};
})();
