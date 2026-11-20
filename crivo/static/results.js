// Summarize the latest coding per retained paper, without mixing taxonomy versions.
window.ResultsUI = (() => {
  let shareBasis = 'source';
  let actor = 'all', mapKey = null, maps = [], selections = [], breakdowns = [];
  let clearBreakdowns = () => {};
  function selection(items, label, filters = {}) {
    const index = selections.push({ids: items.map(item => item.record.id), label, filters}) - 1;
    return `data-results-selection="${index}"`;
  }
  function breakdown(content, nodes, links = null, anchor = null) {
    return `data-breakdown="${breakdowns.push({content, nodes, links, anchor}) - 1}"`;
  }
  function paintMap(target) {
    target.querySelectorAll('[data-color]').forEach(element => {
      const color = element.dataset.color;
      if (element.tagName.toLowerCase() === 'rect') element.style.fill = color;
      else if (element.tagName.toLowerCase() === 'progress') element.style.accentColor = color;
      else element.style.backgroundColor = color;
    });
    target.querySelectorAll('[data-map-width]').forEach(svg => { svg.style.minWidth = `${svg.dataset.mapWidth}px`; });
    target.querySelectorAll('[data-from-color]').forEach(link => { link.style.stroke = link.dataset.fromColor; });
  }
  function bindBreakdowns(target) {
    paintMap(target);
    const resets = [];
    clearBreakdowns = () => resets.forEach(reset => reset());
    target.querySelectorAll('.results-map').forEach(map => {
      const panel = map.querySelector('.map-breakdown');
      if (!panel) return;
      const initial = panel.innerHTML;
      const clear = () => {
        map.classList.remove('map-inspecting');
        map.querySelectorAll('.map-active').forEach(element => element.classList.remove('map-active'));
        map.querySelectorAll('[data-from]').forEach(link => { link.style.stroke = link.dataset.fromColor; });
        panel.innerHTML = initial;
      };
      resets.push(clear);
      map.querySelectorAll('[data-breakdown]').forEach(element => {
        const show = () => {
          const detail = breakdowns[Number(element.dataset.breakdown)];
          clear();
          map.classList.add('map-inspecting');
          panel.innerHTML = detail.content;
          paintMap(panel);
          map.querySelectorAll('[data-node]').forEach(node => node.classList.toggle('map-active', detail.nodes.includes(node.dataset.node)));
          map.querySelectorAll('[data-from]').forEach(link => {
            link.classList.toggle('map-active', detail.links
              ? detail.links.includes(link.dataset.edge)
              : detail.nodes.includes(link.dataset.from) && detail.nodes.includes(link.dataset.to));
            link.style.stroke = detail.anchor === link.dataset.from ? link.dataset.toColor : link.dataset.fromColor;
          });
        };
        element.onmouseenter = show;
        element.onfocus = show;
      });
      map.onmouseleave = () => { if (!map.contains(document.activeElement)) clear(); };
      map.onfocusout = event => { if (!map.contains(event.relatedTarget)) clear(); };
      map.addEventListener('keydown', event => { if (event.key === 'Escape') clear(); });
    });
  }
  function choice(items, label, content, filters = {}) {
    return `<button type="button" class="results-choice" ${selection(items, label, filters)}>${content}</button>`;
  }
  function dimensionControls(definition, map, index) {
    const available = definition.fields.filter(field => field.type !== 'text');
    return `<div class="results-dimensions">${map.fields.map((id, dimension) => `<label><span>${esc(t('Dimension'))} ${dimension + 1}</span><select data-map="${index}" data-dimension="${dimension}">${available.map(field => `<option value="${esc(field.id)}" ${field.id === id ? 'selected' : ''} ${field.id !== id && map.fields.includes(field.id) ? 'disabled' : ''}>${esc(field.label)}</option>`).join('')}</select><button type="button" class="outline" data-move-map="${index}" data-dimension="${dimension}" ${dimension === 0 ? 'disabled' : ''}>${esc(t('Move left'))}</button><button type="button" class="outline" data-remove-map="${index}" data-dimension="${dimension}" ${map.fields.length <= 2 ? 'disabled' : ''}>${esc(t('Remove dimension'))}</button></label>`).join('')}<button type="button" class="outline" data-add-map="${index}" ${map.fields.length >= available.length ? 'disabled' : ''}>${esc(t('Add dimension'))}</button></div>`;
  }
  const t = text => translateText(text);
  // Display hints come from the taxonomy definition (`results`) or from a downstream app
  // (window.CRIVO_RESULTS). Core assumes no field IDs:
  //   {maps: [{title, fields: [id, id, ...]}], split: {fieldId: ','}, list: [fieldId]}
  function hints(definition) {
    const own = definition.results || {}, extra = window.CRIVO_RESULTS || {};
    return {maps: [...(own.maps || []), ...(extra.maps || [])], split: {...extra.split, ...own.split}, list: [...(own.list || []), ...(extra.list || [])]};
  }
  // Pairwise co-occurrences are not additive flows: a paper may choose several values.
  function cooccurrenceMap(allItems, definition, map, mapIndex) {
    const trail = map.trail || [];
    const fields = (map.fields || []).map(id => definition.fields.find(field => field.id === id));
    if (fields.length < 2 || fields.some(field => !field || field.type === 'text')) return '';
    const title = t(map.title || 'Co-occurrence map');
    const values = (item, field) => {
      const answer = item.coding.data.values?.[field.id];
      const selected = field.type === 'multi' ? answer?.values || [] : answer?.value ? [answer.value] : [];
      return selected.filter(value => !['not_reported', 'unclear'].includes(value));
    };
    const matches = (item, filters) => fields.every(field => !filters[field.id] || values(item, field).includes(filters[field.id]));
    const activeFilters = Object.assign({}, ...trail.map(step => step.filters));
    const items = allItems.filter(item => matches(item, activeFilters));
    const chips = fields.filter(field => activeFilters[field.id]).map(field => {
      const label = field.values.find(([id]) => id === activeFilters[field.id])?.[1];
      return `<button type="button" class="map-filter-chip" data-map-unfilter="${mapIndex}" data-field="${esc(field.id)}" aria-label="${esc(t('Remove filter'))}: ${esc(field.label)}: ${esc(label)}"><span data-no-translate>${esc(field.label)}: <strong>${esc(label)}</strong></span><span aria-hidden="true">×</span></button>`;
    }).join('');
    const navigation = `<nav class="map-navigation" tabindex="-1" aria-label="${esc(t('Subtotal navigation'))}">${chips ? `<div class="map-filter-chips">${chips}<button type="button" class="map-clear" data-map-clear="${mapIndex}">${esc(t('Clear filters'))}</button></div>` : ''}<p class="map-subtotal" role="status"><strong>${items.length} / ${allItems.length}</strong> ${esc(t('papers'))}</p><button type="button" class="outline" data-map-papers ${selection(items, trail.map(step => step.label).join(' → ') || t('All filtered papers'))}>${esc(t('View papers'))}</button></nav>`;
    const columns = fields.map(field => field.values.filter(([id]) => !activeFilters[field.id] || activeFilters[field.id] === id).map(([id, label]) => ({id, label, count: items.filter(item => values(item, field).includes(id)).length})).filter(node => node.count));
    if (columns.some(column => !column.length)) return `<section class="results-map" data-map-index="${mapIndex}">${navigation}<h3>${esc(title)}</h3><p class="muted">${esc(t('Not enough coded dimensions to draw the map.'))}</p></section>`;
    const rowHeight = 60, last = fields.length - 1;
    const height = Math.max(180, ...columns.map(column => column.length * rowHeight + 40));
    const width = Math.max(1100, 370 + last * 325);
    const xs = fields.map((_, col) => 185 + col * ((width - 370) / last));
    columns.forEach(column => column.forEach((node, index) => { node.y = 45 + index * rowHeight; }));
    const paths = [];
    const edges = [];
    const palette = ['#0072b2', '#d55e00', '#009e73', '#9b4f96', '#a47700', '#267f99', '#b44b65', '#5862ac'];
    const color = (col, id) => palette[(fields.slice(0, col).reduce((sum, field) => sum + field.values.length, 0) + fields[col].values.findIndex(([value]) => value === id)) % palette.length];
    const nodeKey = (col, id) => JSON.stringify([col, id]);
    const countLabel = count => `${count} ${esc(t('papers'))}`;
    const percentage = (count, total) => `${Number((100 * count / total).toFixed(1))}%`;
    const basisLabel = t({source: 'Share of source', target: 'Share of destination', all: 'Share of filtered papers'}[shareBasis]);
    const note = `<p class="muted">${esc(t('Percentages use the selected category’s papers. Multiple answers can overlap; totals may exceed 100%.'))}</p>`;
    for (let col = 0; col < last; col++) {
      for (const from of columns[col]) for (const to of columns[col + 1]) {
        const matching = items.filter(item => values(item, fields[col]).includes(from.id) && values(item, fields[col + 1]).includes(to.id));
        const count = matching.length;
        const label = `${fields[col].label}: ${from.label} → ${fields[col + 1].label}: ${to.label}`;
        if (!count) continue;
        const filters = {[fields[col].id]: from.id, [fields[col + 1].id]: to.id};
        const fromKey = nodeKey(col, from.id), toKey = nodeKey(col + 1, to.id);
        const edge = String(edges.length);
        const total = shareBasis === 'source' ? from.count : shareBasis === 'target' ? to.count : items.length;
        const share = percentage(count, total);
        edges.push({from: fromKey, to: toKey, edge, count, total, matching, label, fromLabel: from.label, toLabel: to.label, color: color(col, from.id), col, filters});
        const detail = `<h4 data-no-translate>${esc(label)}</h4><strong>${countLabel(count)}</strong><p><span data-no-translate>${esc(from.label)}</span>: ${count} / ${from.count} (${percentage(count, from.count)}) · <span data-no-translate>${esc(to.label)}</span>: ${count} / ${to.count} (${percentage(count, to.count)})</p>`;
        const x1 = xs[col] + 8, x2 = xs[col + 1] - 8;
        paths.push(`<path data-from-color="${color(col, from.id)}" data-to-color="${color(col + 1, to.id)}" data-from="${esc(fromKey)}" data-to="${esc(toKey)}" data-edge="${edge}" ${breakdown(detail, [fromKey, toKey], [edge])} role="button" tabindex="0" aria-label="${esc(label)}: ${share}, ${esc(basisLabel)}, ${count} / ${total}" ${selection(matching, label, filters)} d="M ${x1} ${from.y} C ${x1 + 110} ${from.y}, ${x2 - 110} ${to.y}, ${x2} ${to.y}" stroke-width="${32 * count / total}"><title>${esc(from.label)} → ${esc(to.label)}: ${share} · ${count} / ${total} ${esc(t('papers'))}</title></path>`);
      }
    }
    const nodes = columns.map((column, col) => column.map(node => {
      const matching = items.filter(item => values(item, fields[col]).includes(node.id));
      const key = nodeKey(col, node.id);
      const connected = edges.filter(edge => edge.from === key || edge.to === key);
      const neighbors = [...new Set([key, ...connected.flatMap(edge => [edge.from, edge.to])])];
      const groups = [col - 1, col + 1].filter(index => index >= 0 && index <= last).map(index => {
        const rows = columns[index].map(other => ({label: other.label, color: color(index, other.id), count: matching.filter(item => values(item, fields[index]).includes(other.id)).length}))
          .filter(row => row.count).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
        const missing = matching.filter(item => !values(item, fields[index]).length).length;
        if (missing) rows.push({label: t('No reported category'), color: '#68726b', count: missing});
        return `<section><h5>${esc(t(index < col ? 'Inputs' : 'Outputs'))} · <span data-no-translate>${esc(fields[index].label)}</span></h5><ul>${rows.map(row => `<li><span data-no-translate><i class="map-swatch" data-color="${row.color}" aria-hidden="true"></i>${esc(row.label)}</span><strong>${row.count} / ${node.count} (${percentage(row.count, node.count)})</strong><progress data-color="${row.color}" value="${row.count}" max="${node.count}"></progress></li>`).join('')}</ul></section>`;
      }).join('');
      const detail = `<h4 data-no-translate>${esc(fields[col].label)}: ${esc(node.label)}</h4><strong>${countLabel(node.count)}</strong><div class="map-breakdown-grid">${groups}</div>${note}`;
      return `<g data-selected="${activeFilters[fields[col].id] === node.id}" data-node="${esc(key)}" ${breakdown(detail, neighbors, connected.map(edge => edge.edge), key)} role="button" tabindex="0" aria-label="${esc(fields[col].label)}: ${esc(node.label)} (${node.count})" ${selection(matching, `${fields[col].label}: ${node.label}`, {[fields[col].id]: node.id})}><rect data-color="${color(col, node.id)}" x="${xs[col] - 7}" y="${node.y - 12}" width="14" height="24" rx="4"/><text x="${col === last ? xs[col] + 15 : xs[col] - 15}" y="${node.y + 4}" text-anchor="${col === last ? 'start' : 'end'}">${esc(node.label)}<tspan class="map-node-share" x="${col === last ? xs[col] + 15 : xs[col] - 15}" dy="19">${percentage(node.count, items.length)} · ${countLabel(node.count)}</tspan></text></g>`;
    }).join('')).join('');
    const headings = fields.map((field, col) => `<text class="map-heading" x="${xs[col]}" y="18" text-anchor="middle">${esc(field.label)}</text>`).join('');
    const flowCards = fields.slice(0, -1).map((field, col) => {
      const ranked = edges.filter(edge => edge.col === col).sort((a, b) => b.count / b.total - a.count / a.total || b.count - a.count);
      return `<section class="map-flow-group"><h4 data-no-translate>${esc(field.label)} → ${esc(fields[col + 1].label)}</h4><ol>${ranked.map(edge => `<li>${choice(edge.matching, edge.label, `<span class="map-flow-label" data-no-translate><i class="map-swatch" data-color="${edge.color}" aria-hidden="true"></i>${esc(edge.fromLabel)} → ${esc(edge.toLabel)}</span><span class="map-flow-value"><strong>${percentage(edge.count, edge.total)}</strong><small>${edge.count} / ${edge.total} ${esc(t('papers'))}</small></span><progress aria-label="${esc(edge.label)} · ${esc(basisLabel)}" data-color="${edge.color}" value="${edge.count}" max="${edge.total}"></progress>`, edge.filters)}</li>`).join('')}</ol></section>`;
    }).join('');
    const label = `${t('Co-occurrences between')} ${fields.map(field => field.label).join(' · ')}`;
    return `<section class="results-map" data-map-index="${mapIndex}"><div class="results-card-head"><h3>${esc(title)}</h3><span class="map-share-legend">${esc(basisLabel)}</span></div><p class="map-hint">${esc(t('Click a value to filter the next dimensions.'))}</p>${navigation}<div class="results-map-scroll"><svg class="results-sankey" data-map-width="${width}" viewBox="0 0 ${width} ${height}" role="group" aria-label="${esc(label)}">${headings}<g class="map-links">${paths.join('')}</g><g class="map-nodes">${nodes}</g></svg></div><aside class="map-breakdown" aria-live="polite"></aside><details class="results-detail" data-results-disclosure="connections-${mapIndex}"><summary>${esc(t('View connections and counts'))}</summary><div class="map-flow-grid">${flowCards}</div></details><p class="map-caption">${esc(t('Categories can overlap. Connections show co-occurrence, not causal flows.'))}</p></section>`;

  }
  function render() {
    if (section !== 'results') return;
    const target = document.getElementById('resultsContent');
    const taxonomy = taxonomies.at(-1);
    const openPanels = [...target.querySelectorAll('details[data-results-disclosure][open]')].map(panel => panel.dataset.resultsDisclosure);
    if (!current || !taxonomy) {
      target.innerHTML = `<div class="empty">${esc(t('Add an article taxonomy to see results.'))}</div>`;
      return;
    }
    selections = []; breakdowns = [];
    const key = JSON.stringify([current.id, taxonomy.id]);
    if (key !== mapKey) {
      mapKey = key; actor = 'all';
      const available = taxonomy.definition.fields.filter(field => field.type !== 'text').map(field => field.id);
      maps = hints(taxonomy.definition).maps.map(map => ({...map, fields: [...new Set(map.fields || [])].filter(id => available.includes(id))})).filter(map => map.fields.length >= 2);
      if (!maps.length && available.length >= 2) maps = [{fields: available.slice(0, 3)}];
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
              const entry = counts.get(key) || {label: name, count: 0, matching: []};
              entry.count++; entry.matching.push(item); counts.set(key, entry);
            }
          });
          const bars = [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)).map(({label, count, matching}) => `<div class="results-row">${choice(matching, `${field.label}: ${label}`, `<div><span data-no-translate>${esc(label)}</span><strong>${count} <small>(${answered.length ? Math.round(100 * count / answered.length) : 0}%)</small></strong></div><progress max="${answered.length || 1}" value="${count}"></progress>`)}</div>`).join('');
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
        const matching = answered.filter(item => {
          const answer = response(item, field);
          return field.type === 'multi' ? answer.values.includes(value) : answer.value === value;
        });
        const count = matching.length;
        return `<div class="results-row">${choice(matching, `${field.label}: ${label}`, `<div><span data-no-translate>${esc(label)}</span><strong>${count} <small>(${answered.length ? Math.round(100 * count / answered.length) : 0}%)</small></strong></div><progress max="${answered.length || 1}" value="${count}"></progress>`)}</div>`;
      }).join('');
      return `<article class="results-card">${header}${field.type === 'multi' ? `<p class="muted">${esc(t('Multiple answers allowed; percentages may add up to more than 100%.'))}</p>` : ''}${rows}</article>`;
    }).join('');
    target.innerHTML = `<div class="section-title"><div><h2>${esc(t('Findings'))}</h2><p class="muted">${esc(t('Latest coding per retained paper'))} · <span data-no-translate>${esc(taxonomy.definition.name)} · v${esc(taxonomy.definition.version)}</span></p></div></div>
      <div class="results-summary"><div><strong>${coded.length} / ${eligible.length}</strong><span>${esc(t('retained papers coded with this version'))}</span></div><div><strong>${human}</strong><span>${esc(t('human codings'))}</span></div><div><strong>${coded.length - human}</strong><span>${esc(t('agent codings — review needed'))}</span></div></div>
      ${coded.length ? `<div class="results-actions"><a href="/api/runs/${encodeURIComponent(current.id)}/coding-report" class="button outline" target="_blank" rel="noopener">${esc(t('Download coding report (PDF)'))}</a></div>` : ''}
      <details class="results-settings" data-results-disclosure="settings"><summary>${esc(t('Chart settings'))}</summary><label class="results-filter">${esc(t('Show codings'))} <select id="resultsActor"><option value="all">${esc(t('All codings'))}</option><option value="human">${esc(t('Human'))}</option><option value="agent">${esc(t('Agent'))}</option></select></label>
      <p class="muted">${esc(t('Agent codings are pre-fills and may require review. Counts use answered papers as the denominator.'))}</p>
      ${maps.length ? `<label class="results-filter map-share-control">${esc(t('Calculate flow shares using'))}<select id="resultsShareBasis"><option value="source">${esc(t('Source category papers'))}</option><option value="target">${esc(t('Destination category papers'))}</option><option value="all">${esc(t('All filtered papers'))}</option></select></label>` : ''}
      ${maps.map((map, index) => dimensionControls(taxonomy.definition, map, index)).join('')}</details>
      ${maps.map((map, index) => cooccurrenceMap(items, taxonomy.definition, map, index)).join('')}
      <details class="results-detail results-questions" data-results-disclosure="questions"><summary>${esc(t('Results by question'))}</summary>
      <div class="results-grid">${cards}</div></details>`;
    target.querySelectorAll('details[data-results-disclosure]').forEach(panel => { panel.open = openPanels.includes(panel.dataset.resultsDisclosure); });
    target.querySelectorAll('[data-results-selection]').forEach(element => {
      const open = () => {
        const selected = selections[Number(element.dataset.resultsSelection)];
        const mapElement = element.closest('[data-map-index]');
        if (mapElement && !element.hasAttribute('data-map-papers')) {
          const index = Number(mapElement.dataset.mapIndex);
          const map = maps[index];
          map.trail ||= [];
          const active = Object.assign({}, ...map.trail.map(step => step.filters));
          const filters = Object.fromEntries(Object.entries(selected.filters).filter(([field, value]) => active[field] !== value));
          if (!Object.keys(filters).length) return;
          const label = Object.entries(filters).map(([id, value]) => {
            const field = taxonomy.definition.fields.find(field => field.id === id);
            return `${field.label}: ${field.values.find(([key]) => key === value)[1]}`;
          }).join(' → ');
          map.trail.push({...selected, filters, label});
          render();
          target.querySelector(`[data-map-index="${index}"] .map-navigation`)?.focus();
          return;
        }
        window.ExplorerUI.openSelection(selected.ids, `${taxonomy.definition.name} · ${actor} · ${selected.label}`);
      };
      element.onclick = open;
      if (element.tagName.toLowerCase() !== 'button') element.onkeydown = event => {
        if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); open(); }
      };
    });
    target.querySelectorAll('[data-map-clear], [data-map-unfilter]').forEach(button => {
      button.onclick = () => {
        const index = Number(button.dataset.mapClear ?? button.dataset.mapUnfilter);
        const field = button.dataset.field;
        maps[index].trail = field ? (maps[index].trail || []).map(step => {
          const filters = Object.fromEntries(Object.entries(step.filters).filter(([id]) => id !== field));
          const label = Object.entries(filters).map(([id, value]) => {
            const definition = taxonomy.definition.fields.find(candidate => candidate.id === id);
            return `${definition.label}: ${definition.values.find(([key]) => key === value)[1]}`;
          }).join(' → ');
          return {...step, filters, label};
        }).filter(step => Object.keys(step.filters).length) : [];
        render();
        target.querySelector(`[data-map-index="${index}"] .map-navigation`)?.focus();
      };
    });
    target.querySelectorAll('select[data-map]').forEach(select => {
      select.onchange = () => { maps[select.dataset.map].fields[select.dataset.dimension] = select.value; maps[select.dataset.map].trail = []; render(); };
    });
    target.querySelectorAll('[data-move-map]').forEach(button => {
      button.onclick = () => {
        const fields = maps[button.dataset.moveMap].fields, index = Number(button.dataset.dimension);
        [fields[index - 1], fields[index]] = [fields[index], fields[index - 1]];
        render();
      };
    });
    target.querySelectorAll('[data-remove-map]').forEach(button => {
      button.onclick = () => { maps[button.dataset.removeMap].trail = []; maps[button.dataset.removeMap].fields.splice(Number(button.dataset.dimension), 1); render(); };
    });
    target.querySelectorAll('[data-add-map]').forEach(button => {
      button.onclick = () => {
        const map = maps[button.dataset.addMap];
        map.fields.push(taxonomy.definition.fields.find(field => field.type !== 'text' && !map.fields.includes(field.id)).id);
        render();
      };
    });
    const basisSelect = target.querySelector('#resultsShareBasis');
    if (basisSelect) {
      basisSelect.value = shareBasis;
      basisSelect.onchange = event => { shareBasis = event.target.value; render(); };
    }
    bindBreakdowns(target);
    target.querySelector('#resultsActor').value = actor;
    target.querySelector('#resultsActor').onchange = event => { actor = event.target.value; maps.forEach(map => { map.trail = []; }); render(); };
  }
  window.addEventListener('keydown', event => { if (event.key === 'Escape' && section === 'results') clearBreakdowns(); });
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'results') render(); });
  return {render};
})();
