// Explorer: every record of the run, including hidden and duplicate ones, with filters and sorting.
// Read-only: opening a row hands the record to the review screen.
window.EXPLORER_PT = {
  'Explorer': 'Explorador', 'Explore all records': 'Explorar todos os registros',
  'Every record in this project, including hidden and duplicate ones. Filters never change decisions.': 'Todos os registros deste projeto, inclusive ocultos e duplicados. Filtros nunca alteram decisões.',
  'Search titles, abstracts, authors, DOIs and notes…': 'Buscar em títulos, resumos, autores, DOIs e notas…',
  'Search records': 'Buscar registros', 'Queue': 'Fila', 'Any': 'Qualquer',
  'In the review queue': 'Na fila de revisão', 'Hidden by keyword filters': 'Ocultos por filtros',
  'Unverifiable by filters': 'Não verificáveis pelos filtros', 'Linked duplicates': 'Duplicatas vinculadas',
  'Title/abstract': 'Título/resumo', 'Eligibility': 'Elegibilidade', 'Exclusion reason': 'Motivo de exclusão',
  'Not decided': 'Sem decisão', 'Full text': 'Texto completo', 'Attached': 'Anexado', 'Missing': 'Ausente',
  'AI note': 'Nota da IA', 'Disagrees with decision': 'Discorda da decisão', 'Agrees with decision': 'Concorda com a decisão',
  'Has a note': 'Tem nota', 'No note': 'Sem nota', 'Origin': 'Origem', 'Year from': 'Ano de', 'Year to': 'Ano até',
  'Clear filters': 'Limpar filtros', 'Export CSV': 'Exportar CSV', 'Title': 'Título', 'Year': 'Ano', 'Coding': 'Codificação',
  'Coded': 'Codificado', 'Open': 'Abrir', 'No records match these filters.': 'Nenhum registro corresponde a estes filtros.',
  'In queue': 'Na fila', 'Hidden': 'Oculto', 'Unverifiable': 'Não verificável', 'Duplicate': 'Duplicata',
  'Retain': 'Manter', 'Exclude': 'Excluir', 'Unsure': 'Incerto', 'Sort by': 'Ordenar por',
};
window.EXPLORER_PT_PATTERNS = [
  [/^Showing (\d+) of (\d+) records$/, 'Mostrando $1 de $2 registros'],
];

window.ExplorerUI = (() => {
  const blank = {tag: '', q: '', queue: '', ta: '', elig: '', code: '', text: '', ai: '', origin: '', from: '', to: ''};
  let state = {...blank};
  let sort = {key: 'title', dir: 1};
  let runId = null;
  let resultsSelection = null;
  const el = id => document.getElementById(id);
  const ELIG = {retain: 'Retain', exclude: 'Exclude', uncertain: 'Unsure', context: 'Keep for context'};

  function queueOf(r) {
    if (r.duplicate_of) return 'duplicate';
    if (r.filtered_out) return 'hidden';
    return r.filters.some(f => f.outcome === 'unverifiable') ? 'unverifiable' : 'queue';
  }
  const QUEUE = {queue: 'In queue', hidden: 'Hidden', unverifiable: 'Unverifiable', duplicate: 'Duplicate'};
  function aiOf(r) {
    const s = suggestionOf(r);
    if (!s) return 'none';
    const d = eligibilityOf(r);
    if (!d) return 'open';
    return s.data.decision === d.data.decision ? 'agrees' : 'disagrees';
  }
  function row(r) {
    const e = eligibilityOf(r)?.data;
    return {
      record: r, id: r.id, title: r.data.title || '', year: Number(r.data.year) || null,
      queue: queueOf(r), ta: lastOf(r, 'title_abstract')?.decision || '',
      tags: (e || lastOf(r, 'title_abstract') || {}).tags || [],
      elig: e?.decision || '', code: e?.decision === 'exclude' ? e.exclusion_code || '' : '',
      coded: isCoded(r), text: r.documents.length > 0, ai: aiOf(r),
      aiDecision: suggestionOf(r)?.data.decision || '',
      origin: r.data.origin || r.sources.map(s => s.source).filter((s, i, all) => all.indexOf(s) === i).join(', '),
      haystack: [r.data.title, r.data.abstract, r.data.authors, r.data.doi, r.data.venue,
        ...r.annotations.map(a => [a.data.rationale, a.data.notes].join(' ')),
        ...(r.eligibility || []).map(a => [a.data.rationale, a.data.quote].join(' '))].join(' ').toLowerCase(),
    };
  }
  function matches(x) {
    const s = state;
    if (resultsSelection && !resultsSelection.ids.has(x.id)) return false;
    if (s.q && !s.q.toLowerCase().split(/\s+/).every(word => x.haystack.includes(word))) return false;
    if (s.queue && x.queue !== s.queue) return false;
    if (s.ta && (s.ta === '-' ? x.ta : x.ta !== s.ta)) return false;
    if (s.elig && (s.elig === '-' ? x.elig : x.elig !== s.elig)) return false;
    if (s.tag && !x.tags.includes(s.tag)) return false;
    if (s.code && x.code !== s.code) return false;
    if (s.text && x.text !== (s.text === 'with')) return false;
    if (s.ai && (s.ai === 'any' ? x.ai === 'none' : x.ai !== s.ai)) return false;
    if (s.origin && x.origin !== s.origin) return false;
    if (s.from && (!x.year || x.year < Number(s.from))) return false;
    if (s.to && (!x.year || x.year > Number(s.to))) return false;
    return true;
  }
  function sorted(rows) {
    const {key, dir} = sort;
    const value = x => key === 'text' || key === 'coded' ? Number(x[key]) : x[key] ?? '';
    return rows.sort((a, b) => {
      const [va, vb] = [value(a), value(b)];
      if (va === vb) return a.title.localeCompare(b.title);
      if (va === '' || va === null) return 1;
      if (vb === '' || vb === null) return -1;
      return (typeof va === 'number' ? va - vb : String(va).localeCompare(String(vb))) * dir;
    });
  }
  const select = (name, label, choices) => `<label>${label}<select data-explore="${name}"><option value="">Any</option>${
    choices.map(([v, text]) => `<option value="${esc(v)}" ${state[name] === v ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select></label>`;
  const distinct = (rows, key) => [...new Set(rows.map(x => x[key]).filter(Boolean))].sort();

  function controls(rows) {
    const full = stage() === 'full_text';
    const codes = current.snapshot.method_snapshot.exclusion_codes || {};
    const has = key => rows.some(x => x[key]);
    el('explorerControls').innerHTML = `
      ${resultsSelection ? `<div class="explore-selection"><strong>${esc(translateText('Results selection'))}:</strong> <span data-no-translate>${esc(resultsSelection.label)}</span> <button type="button" id="clearResultsSelection" class="outline">${esc(translateText('Clear selection'))}</button></div>` : ''}
      <label class="explore-search">Search records<input type="search" data-explore="q" value="${esc(state.q)}" placeholder="Search titles, abstracts, authors, DOIs and notes…"></label>
      <details class="library-filters"><summary>Filter papers</summary><div class="filter-grid">${select('queue', 'Queue', [['queue', 'In the review queue'], ['hidden', 'Hidden by keyword filters'], ['unverifiable', 'Unverifiable by filters'], ['duplicate', 'Linked duplicates']])}
      ${has('ta') ? select('ta', 'Title/abstract', [...distinct(rows, 'ta').map(d => [d, d]), ['-', 'Not decided']]) : ''}
      ${full ? select('elig', 'Eligibility', [...Object.entries(ELIG), ['-', 'Not decided']]) : ''}
      ${has('code') ? select('code', 'Exclusion reason', distinct(rows, 'code').map(c => [c, `${c} · ${codes[c] || ''}`])) : ''}
      ${select('tag', 'Article tags', Object.entries(articleTagLabels))}
      ${select('text', 'Full text', [['with', 'Attached'], ['without', 'Missing']])}
      ${rows.some(x => x.ai !== 'none') ? select('ai', 'AI note', [['disagrees', 'Disagrees with decision'], ['agrees', 'Agrees with decision'], ['any', 'Has a note']]) : ''}
      ${distinct(rows, 'origin').length > 1 ? select('origin', 'Origin', distinct(rows, 'origin').map(o => [o, o])) : ''}
      <label class="explore-year">Year from<input type="number" inputmode="numeric" data-explore="from" value="${esc(state.from)}"></label>
      <label class="explore-year">Year to<input type="number" inputmode="numeric" data-explore="to" value="${esc(state.to)}"></label></div></details>`;
    const clearSelection = el('clearResultsSelection');
    if (clearSelection) clearSelection.onclick = () => { resultsSelection = null; render(); };
    el('explorerControls').querySelectorAll('[data-explore]').forEach(input => {
      input[input.tagName === 'SELECT' ? 'onchange' : 'oninput'] = () => { state[input.dataset.explore] = input.value.trim(); table(); };
    });
  }

  let shown = [];
  function table() {
    const full = stage() === 'full_text';
    const all = records.map(row);
    shown = sorted(all.filter(matches));
    el('explorerCount').textContent = `Showing ${shown.length} of ${all.length} records`;
    el('clearExplorer').disabled = !resultsSelection && Object.entries(state).every(([k, v]) => v === blank[k]);
    const columns = [['title', 'Title'], ['year', 'Year'], ['queue', 'Queue'],
      ...(all.some(x => x.ta) ? [['ta', 'Title/abstract']] : []),
      ...(full ? [['elig', 'Eligibility'], ['coded', 'Coding']] : []),
      ['text', 'Full text'], ['tags', 'Article tags'], ...(all.some(x => x.ai !== 'none') ? [['ai', 'AI note']] : [])];
    const head = columns.map(([key, label]) => `<th aria-sort="${sort.key === key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button type="button" class="sort" data-sort="${key}" aria-label="Sort by ${label}">${label}${sort.key === key ? (sort.dir > 0 ? ' ↑' : ' ↓') : ''}</button></th>`).join('');
    const cell = (x, key) => {
      switch (key) {
        case 'title': return `<strong data-no-translate>${esc(x.title)}</strong>${x.origin ? `<small class="muted" data-no-translate>${esc(x.origin)}${x.record.data.doi ? ' · ' + esc(x.record.data.doi) : ''}</small>` : ''}`;
        case 'year': return esc(x.year || '—');
        case 'queue': return `<span class="tag ${x.queue === 'queue' ? '' : x.queue === 'unverifiable' ? 'incerto' : 'excluir'}">${QUEUE[x.queue]}</span>`;
        case 'ta': return x.ta ? `<span class="tag ${esc(x.ta)}" data-no-translate>${esc(x.ta)}</span>` : '—';
        case 'elig': return x.elig ? `<span class="tag ${esc(x.elig)}">${ELIG[x.elig]}</span>${x.code ? ` <span class="tag" data-no-translate>${esc(x.code)}</span>` : ''}` : '—';
        case 'coded': return x.coded ? 'Coded' : '—';
        case 'tags': return x.tags.map(tag => `<span class="tag">${esc(articleTagLabels[tag] || tag)}</span>`).join(' ');
        case 'text': return x.text ? 'Attached' : '—';
        case 'ai': return x.ai === 'none' ? '—' : `<span class="tag ai">${ELIG[x.aiDecision] || esc(x.aiDecision)}</span>${x.ai === 'disagrees' ? ' <span class="tag excluir">≠</span>' : ''}`;
      }
    };
    el('explorerTable').innerHTML = shown.length ? `<table class="table explore-table"><thead><tr>${head}<th></th></tr></thead><tbody>${shown.map(x => `
      <tr data-explore-record="${x.id}">${columns.map(([key, label]) => `<td data-label="${label}" class="col-${key}"><span>${cell(x, key)}</span></td>`).join('')}<td class="col-open"><button type="button" class="outline" data-open-record="${x.id}">Open</button></td></tr>`).join('')}</tbody></table>`
      : '<p class="empty">No records match these filters.</p>';
    el('explorerTable').querySelectorAll('[data-sort]').forEach(button => {
      button.onclick = () => { const key = button.dataset.sort; sort = {key, dir: sort.key === key ? -sort.dir : 1}; table(); };
    });
    el('explorerTable').querySelectorAll('[data-explore-record]').forEach(tr => {
      tr.onclick = event => { if (!event.target.closest('a')) window.openCollectedRecord(tr.dataset.exploreRecord); };
    });
  }

  function csv() {
    const quote = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const lines = [['id', 'title', 'year', 'doi', 'origin', 'queue', 'title_abstract', 'eligibility', 'exclusion_code', 'coded', 'full_text', 'ai_suggestion', 'tags']]
      .concat(shown.map(x => [x.id, x.title, x.year, x.record.data.doi, x.origin, x.queue, x.ta, x.elig, x.code, x.coded, x.text, x.aiDecision, x.tags.join('; ')]));
    const blob = new Blob([lines.map(line => line.map(quote).join(',')).join('\n')], {type: 'text/csv;charset=utf-8'});
    const link = Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob), download: `${current.name.replace(/[^\w.-]+/g, '_')}-explorer.csv`});
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function render() {
    Object.assign(PT, window.EXPLORER_PT);
    if (typeof PATTERNS_PT !== 'undefined' && !PATTERNS_PT.includes(window.EXPLORER_PT_PATTERNS[0])) PATTERNS_PT.unshift(...window.EXPLORER_PT_PATTERNS);
    if (!current || section !== 'explorer') return;
    if (runId !== current.id) { state = {...blank}; resultsSelection = null; runId = current.id; }
    controls(records.map(row));
    table();
  }

  el('clearExplorer').onclick = () => { state = {...blank}; resultsSelection = null; render(); };
  el('exportExplorer').onclick = csv;
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'explorer') render(); });
  function showResults(label, ids) {
    if (!current || !mayLeave()) return;
    state = {...blank};
    runId = current.id;
    resultsSelection = {label, ids: new Set(ids)};
    view('explorer');
  }
  return {render, showResults, openSelection: (ids, label) => showResults(label, ids)};
})();
