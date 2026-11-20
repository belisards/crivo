// Collection UI uses the frozen protocol and persisted provenance; selecting never searches.
window.SEARCH_PT = {
  'Search & results': 'Busca e resultados', 'Search strategy': 'Estratégia de busca',
  'Research planning': 'Planejamento da pesquisa',
  'Follow each search strategy from the research question to the papers it retrieved.': 'Acompanhe cada estratégia desde a pergunta de pesquisa até os artigos recuperados.',
  '← Search strategies & results': '← Estratégias de busca e resultados',
  'Research plan': 'Plano de pesquisa', 'Research question': 'Pergunta de pesquisa',
  'Review scope': 'Escopo da revisão', 'View protocol': 'Ver protocolo',
  'Search strategies': 'Estratégias de busca', 'Search terms': 'Termos de busca',
  'Source': 'Fonte', 'Language': 'Idioma', 'Not specified': 'Não especificado',
  'Search limits': 'Limites da busca', 'Maximum records': 'Máximo de registros',
  'Maximum pages': 'Máximo de páginas', 'Records per page': 'Registros por página',
  'Source filters': 'Filtros da fonte', 'Sort order': 'Ordenação',
  'Exact strategy configuration': 'Configuração exata da estratégia',
  'Search executions': 'Execuções da busca', 'Results': 'Resultados',
  'No executions for this strategy yet.': 'Nenhuma execução desta estratégia ainda.',
  'Select a saved search strategy to see its terms and results.': 'Selecione uma estratégia de busca salva para ver seus termos e resultados.',
  'This source uses file import. Run the strategy at the source, then import its results.': 'Esta fonte usa importação de arquivos. Execute a estratégia na fonte e importe os resultados.',
  'Import results': 'Importar resultados', 'Other imports': 'Outras importações',
  'These imports are not linked to a named search strategy.': 'Estas importações não estão vinculadas a uma estratégia de busca nomeada.',
  'retrieved': 'recuperados', 'added': 'adicionados', 'View results': 'Ver resultados',
  'No records were returned by this execution.': 'Esta execução não retornou registros.',
  'Select an execution to inspect its records.': 'Selecione uma execução para inspecionar seus registros.',
  'Manual import': 'Importação manual', 'Complete search': 'Busca completa',
  'Imported record': 'Registro importado', 'Linked duplicate': 'Duplicata vinculada',
  'Hidden by filter': 'Oculto por filtro', 'Review paper': 'Revisar artigo',
  'A connector runs this strategy through the database API. Crivo checks the result count first and asks before importing.': 'Um conector executa esta estratégia pela API da base. O Crivo confere primeiro o total de resultados e pede confirmação antes de importar.',
  'Untitled record': 'Registro sem título', 'Recorded query': 'Consulta registrada', 'No query recorded.': 'Nenhuma consulta registrada.',
  'Previous page': 'Página anterior', 'Next page': 'Próxima página', 'Showing': 'Exibindo', 'of': 'de',
  'No search strategies have been saved.': 'Nenhuma estratégia de busca foi salva.', 'Edit research plan': 'Editar plano de pesquisa',
  'Review the saved terms and limits before running this search.': 'Revise os termos e limites salvos antes de executar esta busca.',
};
window.SearchUI = (() => {
  let runId = null;
  let selectedQuery = '';
  let selectedImport = null;
  let knownImports = new Set();
  let resultsPage = 0;
  const pageSize = 25;
  let providers = ['openalex'];
  let providersLoaded = false;
  const el = id => document.getElementById(id);
  const protectedText = value => `<span data-no-translate>${esc(String(value ?? ''))}</span>`;
  const queries = () => current?.snapshot.queries || [];
  const imports = () => typeof collectionImports === 'undefined' ? [] : collectionImports;
  const dateLabel = value => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString(language === 'pt' ? 'pt-BR' : 'en-US', {dateStyle: 'medium', timeStyle: 'short'});
  };
  const selected = () => queries().find(q => q.name === el('searchQuery').value);
  // A strategy runs here when a connector with the same id as its source is installed; others use file import.
  const runnable = query => Boolean(query) && providers.includes(query.source);
  const matches = (item, query) => query && item.search?.query_name === query.name && item.search?.provider === query.source;
  function reset() { runId = null; selectedQuery = ''; selectedImport = null; knownImports = new Set(); resultsPage = 0; }
  function context() {
    const snapshot = current?.snapshot;
    el('searchContext').innerHTML = `<div class="collection-context-head"><h3>Research plan</h3><button type="button" class="outline" data-search-protocol>View protocol</button></div>` + (snapshot ?
      `<p class="eyebrow">Research question</p><p class="collection-question" data-no-translate>${esc(snapshot.question)}</p>
       <details><summary>Review scope</summary><dl class="collection-scope">${[...Object.entries(snapshot.pcc || {}), ...Object.entries(snapshot.criteria || {})].map(([key, value]) => `<dt data-no-translate>${esc(key)}</dt><dd data-no-translate>${esc(typeof value === 'string' ? value : JSON.stringify(value))}</dd>`).join('')}</dl></details>` : '');
    el('searchContext').querySelector('[data-search-protocol]').onclick = () => view('protocol');
  }
  function selection() {
    const query = selected();
    if (selectedQuery !== (query?.name || '')) { selectedImport = null; resultsPage = 0; el('searchStatus').textContent = ''; }
    selectedQuery = query?.name || '';
    const button = el('executeSearch');
    button.hidden = !runnable(query);
    button.disabled = searchBusy || !runnable(query);
    if (!query) {
      el('searchParameters').innerHTML = '<p class="muted">No search strategies have been saved.</p><button type="button" class="outline" data-search-protocol>Edit research plan</button>';
      el('searchParameters').querySelector('[data-search-protocol]').onclick = () => view('protocol');
    } else {
      const options = query.parameters || {};
      el('searchParameters').innerHTML = `<div class="collection-strategy-meta"><span><b>Source</b> ${protectedText(query.source)}</span><span><b>Language</b> ${query.language ? protectedText(query.language) : '<span>Not specified</span>'}</span></div>
        <h3>Search terms</h3><p class="collection-terms" data-no-translate>${esc(query.query)}</p>
        ${runnable(query) && query.source !== 'openalex' ? `<p>A connector runs this strategy through the database API. Crivo checks the result count first and asks before importing.</p>${options.max_results ? `<dl class="collection-limits"><dt>Maximum records</dt><dd>${esc(options.max_results)}</dd></dl>` : ''}` : query.source === 'openalex' ? `<details><summary>Search limits</summary><dl class="collection-limits"><dt>Maximum records</dt><dd>${esc(options.max_results ?? 1000)}</dd><dt>Maximum pages</dt><dd>${esc(options.max_pages ?? 10)}</dd><dt>Records per page</dt><dd>${esc(options.per_page ?? 100)}</dd>${options.filter ? `<dt>Source filters</dt><dd data-no-translate>${esc(options.filter)}</dd>` : ''}${options.sort ? `<dt>Sort order</dt><dd data-no-translate>${esc(options.sort)}</dd>` : ''}</dl></details>` : '<p>This source uses file import. Run the strategy at the source, then import its results.</p><button type="button" class="outline" data-search-import>Import results</button>'}
        <details><summary>Exact strategy configuration</summary><pre>${esc(JSON.stringify(query, null, 2))}</pre></details>`;
      el('searchParameters').querySelector('[data-search-import]')?.addEventListener('click', () => view('import'));
    }
    history();
  }
  function history() {
    const runs = imports().filter(item => matches(item, selected())).slice().reverse();
    const fresh = runs.find(item => !knownImports.has(item.id));
    if (fresh) selectedImport = fresh.id;
    knownImports = new Set(imports().map(item => item.id));
    const manual = imports().filter(item => !item.search?.query_name);
    if (!imports().some(item => item.id === selectedImport && (matches(item, selected()) || !item.search?.query_name))) selectedImport = runs[0]?.id || null;
    const row = item => `<button type="button" class="collection-execution ${item.id === selectedImport ? 'active' : ''}" data-import-id="${esc(item.id)}" aria-pressed="${item.id === selectedImport}"><span data-no-translate>${esc(dateLabel(item.created))} · ${esc(item.source)}</span><span><b>${esc(item.received)}</b> <span>retrieved</span> · <b>${item.added == null ? '—' : esc(item.added)}</b> <span>added</span></span><span>View results</span></button>`;
    el('searchHistory').innerHTML = `<h3>Search executions</h3>${runs.length ? runs.map(row).join('') : '<p class="muted">No executions for this strategy yet.</p>'}` + (manual.length ? `<details ${manual.some(item => item.id === selectedImport) ? 'open' : ''}><summary>Other imports</summary><p class="muted">These imports are not linked to a named search strategy.</p>${manual.map(row).join('')}</details>` : '');
    el('searchHistory').querySelectorAll('[data-import-id]').forEach(button => button.onclick = () => { if (selectedImport !== button.dataset.importId) resultsPage = 0; selectedImport = button.dataset.importId; history(); });
    results();
  }
  function results() {
    const item = imports().find(entry => entry.id === selectedImport);
    if (!item) { el('searchResults').innerHTML = '<h3>Results</h3><p class="muted">Select an execution to inspect its records.</p>'; return; }
    const ids = new Set(item.record_ids);
    const found = records.filter(record => ids.has(record.id));
    const pages = Math.max(1, Math.ceil(found.length / pageSize));
    resultsPage = Math.min(resultsPage, pages - 1);
    const visible = found.slice(resultsPage * pageSize, (resultsPage + 1) * pageSize);
    el('searchResults').innerHTML = `<div class="collection-context-head"><h3>Results <span class="tag">${found.length}</span></h3><span class="tag">${item.search?.complete ? 'Complete search' : item.search ? 'Imported record' : 'Manual import'}</span></div><p class="muted" data-no-translate>${esc(dateLabel(item.created))} · ${esc(item.source)}</p><details><summary>Recorded query</summary>${item.query ? `<p class="collection-terms" data-no-translate>${esc(item.query)}</p>` : '<p class="muted">No query recorded.</p>'}</details>` + (found.length ? `<ul class="collection-results">${visible.map(record => `<li><div><strong data-no-translate>${esc(record.data.title || 'Untitled record')}</strong><p class="muted" data-no-translate>${esc(record.data.year || '')}${record.data.doi ? ' · ' + esc(record.data.doi) : ''}</p><div class="collection-flags"><span class="tag">Imported record</span>${record.duplicate_of ? '<span class="tag">Linked duplicate</span>' : ''}${record.filtered_out ? '<span class="tag">Hidden by filter</span>' : ''}</div></div><button type="button" class="outline" data-collected-record="${esc(record.id)}">Review paper</button></li>`).join('')}</ul>${pages > 1 ? `<div class="collection-pagination"><button type="button" class="outline" data-results-page="previous" ${resultsPage === 0 ? 'disabled' : ''}>Previous page</button><span aria-live="polite"><span>Showing</span> ${resultsPage * pageSize + 1}–${Math.min((resultsPage + 1) * pageSize, found.length)} <span>of</span> ${found.length}</span><button type="button" class="outline" data-results-page="next" ${resultsPage === pages - 1 ? 'disabled' : ''}>Next page</button></div>` : ''}` : '<p class="muted">No records were returned by this execution.</p>');
    el('searchResults').querySelectorAll('[data-results-page]').forEach(button => button.onclick = () => { resultsPage += button.dataset.resultsPage === 'next' ? 1 : -1; results(); el('searchResults').querySelector('[data-results-page]')?.focus(); });
    el('searchResults').querySelectorAll('[data-collected-record]').forEach(button => button.onclick = () => window.openCollectedRecord(button.dataset.collectedRecord));
  }
  function render() {
    Object.assign(PT, window.SEARCH_PT);
    if (runId !== current?.id) { reset(); runId = current?.id; }
    const list = queries();
    if (!list.some(query => query.name === selectedQuery)) selectedQuery = list[0]?.name || '';
    el('searchQuery').innerHTML = list.map(query => `<option value="${esc(query.name)}" data-no-translate>${esc(query.name)}</option>`).join('');
    el('searchQuery').value = selectedQuery;
    context();
    selection();
    if (!providersLoaded) {
      providersLoaded = true;
      api('providers').then(list => { providers = list; selection(); }).catch(() => { providersLoaded = false; });
    }
  }
  return {render, selection, reset, runnable};
})();
