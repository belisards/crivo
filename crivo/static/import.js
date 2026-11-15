// File imports retain their source and query independently of saved search executions.
(() => {
  Object.assign(PT, {
    'Add papers': 'Adicionar artigos', 'Search OpenAlex': 'Buscar no OpenAlex', 'Import file': 'Importar arquivo',
    'Import records': 'Importar registros', 'Add records from a JSON file to the current project.': 'Adicione registros de um arquivo JSON ao projeto atual.',
    '1. Choose a file': '1. Escolha um arquivo', 'JSON file': 'Arquivo JSON',
    'The file must contain an array of records. Each record needs a title.': 'O arquivo deve conter uma lista de registros. Cada registro precisa de um título.',
    'Supported fields and example': 'Campos aceitos e exemplo',
    'Optional fields include abstract, authors (text), year, doi and url. Additional fields are preserved.': 'Campos opcionais incluem abstract, authors (texto), year, doi e url. Campos adicionais são preservados.',
    '2. Describe the source': '2. Descreva a fonte', 'Source name': 'Nome da fonte', 'e.g. Scopus export': 'ex.: exportação Scopus',
    'Executed query': 'Consulta executada', 'Optional; paste the exact query used': 'Opcional; cole a consulta exata utilizada',
    'Import into this project': 'Importar neste projeto', 'Importing…': 'Importando…',
    'View search and imports': 'Ver buscas e importações', 'Review records': 'Revisar registros',
    'Could not read this file. Choose a valid JSON file.': 'Não foi possível ler este arquivo. Escolha um arquivo JSON válido.',
    'The file must contain a JSON array of records.': 'O arquivo deve conter uma lista JSON de registros.',
    'Choose a file before importing.': 'Escolha um arquivo antes de importar.',
    'Import failed. Your file and source details are still available.': 'A importação falhou. O arquivo e os dados da fonte continuam disponíveis.',
    'This import is recorded as a manual import.': 'Esta importação será registrada como importação manual.',
  });
  const section = document.getElementById('import');
  section.innerHTML = `<div class="collection-nav" aria-label="Add papers"><button type="button" class="outline" id="importSearchNav">Search OpenAlex</button><button type="button" class="active" aria-current="page">Import file</button></div>
    <h2>Import records</h2><p class="muted">Add records from a JSON file to the current project.</p>
    <form id="importForm" class="import-workflow">
      <fieldset><legend>1. Choose a file</legend><label>JSON file<input name="file" type="file" accept=".json,application/json" required></label>
      <p class="muted">The file must contain an array of records. Each record needs a title.</p>
      <details><summary>Supported fields and example</summary><p>Optional fields include abstract, authors (text), year, doi and url. Additional fields are preserved.</p><pre data-no-translate>[
  {"title": "Example paper", "authors": "A. Author", "year": 2024, "doi": "10.1234/example"}
]</pre></details><div id="importPreview" aria-live="polite"></div></fieldset>
      <fieldset><legend>2. Describe the source</legend><label>Source name<input name="source" required placeholder="e.g. Scopus export"></label>
      <label>Executed query<textarea name="query" rows="3" placeholder="Optional; paste the exact query used"></textarea></label><p class="muted">This import is recorded as a manual import.</p></fieldset>
      <button id="importSubmit">Import into this project</button><p id="importStatus" role="status" aria-live="polite"></p>
      <div id="importActions" class="import-actions" hidden><button type="button" class="outline" id="importResults">View search and imports</button><button type="button" class="outline" id="importReview">Review records</button></div>
    </form>`;
  const form = document.getElementById('importForm');
  const file = form.elements.file;
  const preview = document.getElementById('importPreview');
  const status = document.getElementById('importStatus');
  const actions = document.getElementById('importActions');
  const submit = document.getElementById('importSubmit');
  let data = null, reading = 0, busy = false;
  document.getElementById('importSearchNav').onclick = () => view('search');
  document.getElementById('importResults').onclick = () => view('search');
  document.getElementById('importReview').onclick = () => view('screen');
  const message = (en, pt) => language === 'pt' ? pt : en;
  file.onchange = async () => {
    const request = ++reading;
    data = null; preview.textContent = ''; status.textContent = ''; actions.hidden = true;
    if (!file.files.length) return;
    try {
      const candidate = JSON.parse(await file.files[0].text());
      if (request !== reading) return;
      if (!Array.isArray(candidate)) throw Error(translateText('The file must contain a JSON array of records.'));
      const invalid = candidate.findIndex(item => !item || typeof item !== 'object' || Array.isArray(item) || typeof item.title !== 'string' || !item.title.trim());
      if (invalid >= 0) throw Error(message(`Record ${invalid + 1} needs a non-empty title.`, `O registro ${invalid + 1} precisa de um título.`));
      data = candidate;
      const heading = document.createElement('strong');
      heading.textContent = message(`${data.length} records ready to import`, `${data.length} registros prontos para importar`);
      preview.append(heading);
      if (data.length) {
        const list = document.createElement('ul');
        data.slice(0, 3).forEach(item => { const li = document.createElement('li'); li.textContent = item.title; li.dataset.noTranslate = ''; list.append(li); });
        preview.append(list);
      }
    } catch (error) {
      if (request !== reading) return;
      preview.textContent = error instanceof SyntaxError ? translateText('Could not read this file. Choose a valid JSON file.') : error.message;
      preview.classList.add('import-error');
      return;
    }
    preview.classList.remove('import-error');
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (busy) return;
    if (!data) { status.textContent = translateText('Choose a file before importing.'); return; }
    try {
      requireRun();
      busy = true; submit.disabled = true; submit.textContent = 'Importing…';
      status.textContent = ''; actions.hidden = true;
      const runId = current.id;
      const result = await api(`runs/${runId}/import`, {source: form.elements.source.value, query: form.elements.query.value, records: data});
      form.reset(); data = null; preview.textContent = '';
      if (current?.id === runId) {
        try { await refresh(); } catch { notice(message('Import saved; refresh the page to see the results.', 'Importação salva; atualize a página para ver os resultados.'), true); }
      }
      status.textContent = message(`Imported ${result.added} new records from ${result.received} source records.`, `${result.added} novos registros importados de ${result.received} registros da fonte.`);
      actions.hidden = false;
    } catch (error) {
      status.textContent = `${translateText('Import failed. Your file and source details are still available.')} ${error.message}`;
    } finally {
      busy = false; submit.disabled = false; submit.textContent = 'Import into this project';
    }
  };
})();
