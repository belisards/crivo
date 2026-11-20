/* Structured editing is a projection of the complete protocol, never a replacement. */
window.PROTOCOL_PT = {
  'AI assistance': 'Assistência de IA', 'Copilot': 'Copiloto', 'Peer review (coming later)': 'Revisão independente (em breve)',
  'Humans and AI work on the same annotation history; each contribution keeps its author.': 'Pessoas e IA trabalham no mesmo histórico de anotações; cada contribuição mantém sua autoria.',
  'Search filter': 'Filtro de busca', 'Sort order': 'Ordenação', 'Maximum records': 'Máximo de registros', 'Maximum pages': 'Máximo de páginas', 'Records per page': 'Registros por página', 'Collection options': 'Opções de coleta', 'Strategy names must be unique and nonempty.': 'Os nomes das estratégias devem ser únicos e não vazios.',
  'Title and abstract': 'Título e resumo', 'Full text': 'Texto completo',
  'Protocol version': 'Versão do protocolo', 'Research question': 'Pergunta de pesquisa',
  'Scope (PCC)': 'Escopo (PCC)', 'Population': 'População', 'Concept': 'Conceito', 'Context': 'Contexto',
  'Review stage': 'Etapa da revisão', 'Method default': 'Padrão do método',
  'Eligibility criteria': 'Critérios de elegibilidade', 'Criterion name': 'Nome do critério',
  'Criterion value': 'Valor do critério', 'Add criterion': 'Adicionar critério', 'Remove criterion': 'Remover critério',
  'Search strategies': 'Estratégias de busca', 'Strategy name': 'Nome da estratégia',
  'Source': 'Fonte', 'Language': 'Idioma', 'Exact search terms': 'Termos exatos da busca',
  'Parameters (JSON)': 'Parâmetros (JSON)', 'Add strategy': 'Adicionar estratégia', 'Remove strategy': 'Remover estratégia',
  'Use this strategy': 'Usar esta estratégia', 'No search strategies defined.': 'Nenhuma estratégia de busca definida.',
  'No criteria defined.': 'Nenhum critério definido.', 'Not specified': 'Não informado',
  'Fix the advanced JSON before editing the form.': 'Corrija o JSON avançado antes de editar o formulário.',
  'Enter valid JSON.': 'Insira um JSON válido.', 'Enter a JSON object.': 'Insira um objeto JSON.',
  'Criterion names must be unique and nonempty.': 'Os nomes dos critérios devem ser únicos e não vazios.',
  'Discard this protocol draft?': 'Descartar este rascunho de protocolo?',
  'Search terms are kept exactly as entered. Check the syntax required by your source.': 'Os termos são preservados exatamente como digitados. Confira a sintaxe exigida pela fonte.',
  'Nested values use JSON to preserve their structure.': 'Valores aninhados usam JSON para preservar sua estrutura.',
  'Review this strategy before collecting records.': 'Confira esta estratégia antes de coletar registros.',
  'Overview': 'Visão geral', 'Scope': 'Escopo', 'Criteria': 'Critérios', 'Strategies': 'Estratégias',
  'Shape your review': 'Defina sua revisão', 'Describe the question and scope, then refine your criteria and searches.': 'Descreva a pergunta e o escopo e refine os critérios e as buscas.',
  'Edit strategy': 'Editar estratégia', 'Add a search strategy': 'Adicionar estratégia de busca'
};
window.ProtocolUI = (() => {
  let draft = {}, mounted = false, baseline = '', lastJSON = '', setupStep = 0;
  const $p = selector => document.querySelector(selector);
  const clone = value => structuredClone(value);
  const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const tr = value => typeof translateText === 'function' ? translateText(value) : value;
  const pretty = value => typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  const field = (label, value, key, multiline = false) => `<label><span>${esc(label)}</span>${multiline ? `<textarea rows="3" data-field="${esc(key)}" data-no-translate>${esc(value ?? '')}</textarea>` : `<input data-field="${esc(key)}" value="${esc(value ?? '')}" data-no-translate>`}</label>`;
  const languageCodes = ["aa","ab","ae","af","ak","am","an","ar","as","av","ay","az","ba","be","bg","bi","bm","bn","bo","br","bs","ca","ce","ch","co","cr","cs","cu","cv","cy","da","de","dv","dz","ee","el","en","eo","es","et","eu","fa","ff","fi","fj","fo","fr","fy","ga","gd","gl","gn","gu","gv","ha","he","hi","ho","hr","ht","hu","hy","hz","ia","id","ie","ig","ii","ik","io","is","it","iu","ja","jv","ka","kg","ki","kj","kk","kl","km","kn","ko","kr","ks","ku","kv","kw","ky","la","lb","lg","li","ln","lo","lt","lu","lv","mg","mh","mi","mk","ml","mn","mr","ms","mt","my","na","nb","nd","ne","ng","nl","nn","no","nr","nv","ny","oc","oj","om","or","os","pa","pi","pl","ps","pt","qu","rm","rn","ro","ru","rw","sa","sc","sd","se","sg","si","sk","sl","sm","sn","so","sq","sr","ss","st","su","sv","sw","ta","te","tg","th","ti","tk","tl","tn","to","tr","ts","tt","tw","ty","ug","uk","ur","uz","ve","vi","vo","wa","wo","xh","yi","yo","za","zh","zu"];
  const languageNames = new Intl.DisplayNames([document.documentElement.lang || 'en'], {type: 'language'});
  function languageField(value) {
    const code = value || '';
    const legacy = code && !languageCodes.includes(code) ? `<option value="${esc(code)}" selected>${esc(code)}</option>` : '';
    return `<label><span>Language</span><select data-field="language" data-no-translate><option value="">—</option>${legacy}${languageCodes.map(item => `<option value="${item}" ${item === code ? 'selected' : ''}>${esc(languageNames.of(item))} (${item})</option>`).join('')}</select></label>`;
  }
  function error(message = '') {
    $p('#protocolError').textContent = tr(message);
    $p('#config').setCustomValidity(tr(message));
    $p('#protocolEditorFields').disabled = !!message;
  }
  function publish() {
    lastJSON = JSON.stringify(draft, null, 2);
    $p('#config').value = lastJSON;
    error();
  }
  function parseAdvanced() {
    try {
      const value = JSON.parse($p('#config').value);
      if (!object(value)) throw Error('Enter a JSON object.');
      draft = value;
      lastJSON = $p('#config').value;
      error();
      return true;
    } catch {
      error('Fix the advanced JSON before editing the form.');
      return false;
    }
  }
  function setJSON(input, apply, emptyRemoves = false) {
    try {
      if (emptyRemoves && !input.value.trim()) apply(undefined);
      else apply(JSON.parse(input.value));
      input.setCustomValidity('');
      publish();
    } catch {
      input.setCustomValidity(tr('Enter valid JSON.'));
    }
  }
  function validFields() {
    const invalid = $p('#protocolEditorFields').querySelector(':invalid');
    if (invalid) { for (let el = invalid.parentElement; el; el = el.parentElement) if (el.tagName === 'DETAILS') el.open = true; invalid.reportValidity(); return false; }
    return true;
  }
  function edit() {
    const methodId = $p('#methodSelect').value;
    const frozen = typeof revisionOf !== 'undefined' && revisionOf?.snapshot.method_snapshot;
    const method = frozen?.id === methodId ? frozen : methods.find(m => m.id === methodId);
    const stages = method?.stages || [];
    const stageOptions = [...new Set([...stages, ...(draft.active_stage ? [draft.active_stage] : [])])];
    const pcc = object(draft.pcc) ? draft.pcc : {};
    $p('#protocolEditorFields').innerHTML = `<section data-setup-step="0"><details><summary>Review settings</summary><div class="protocol-form-grid">${field('Protocol version', draft.version, 'version')}
      <label><span>Review stage</span><select data-field="active_stage"><option value="">Method default</option>${stageOptions.map(s => `<option value="${esc(s)}" ${s === draft.active_stage ? 'selected' : ''}>${esc(({title_abstract: 'Title and abstract', full_text: 'Full text'})[s] || s)}</option>`).join('')}</select></label></div>
      <label><span>AI assistance</span><select data-field="ai_assistance"><option value="copilot">Copilot</option><option value="peer_review" disabled>Peer review (coming later)</option></select></label>
      <p class="muted">Humans and AI work on the same annotation history; each contribution keeps its author.</p>
      </details>${field('Research question', draft.question, 'question', true)}
      <section><h3>Scope (PCC)</h3><div class="protocol-form-grid">${['population', 'concept', 'context'].map(key => field(key[0].toUpperCase() + key.slice(1), pretty(pcc[key]) ?? '', `pcc.${key}`, true)).join('')}</div></section>
      </section><section data-setup-step="1"><h3>Eligibility criteria</h3><p class="muted">Nested values use JSON to preserve their structure.</p><div id="protocolCriteria"></div><button type="button" id="addCriterion" class="outline">Add criterion</button></section>
      <section data-setup-step="2"><h3>Search strategies</h3><p class="muted">Search terms are kept exactly as entered. Check the syntax required by your source.</p><div id="protocolQueries"></div><button type="button" id="addStrategy" class="outline">Add strategy</button></section>`;
    $p('#protocolEditorFields').querySelectorAll('[data-field]').forEach(input => input.addEventListener('input', () => {
      const key = input.dataset.field;
      if (key.startsWith('pcc.')) {
        if (!object(draft.pcc)) draft.pcc = {};
        draft.pcc[key.slice(4)] = input.value;
      } else if (key === 'active_stage' && !input.value) delete draft.active_stage;
      else draft[key] = input.value;
      publish();
    }));
    renderCriteria(); renderQueries(); showSetupStep(setupStep);
    $p('#addCriterion').onclick = () => {
      if (!validFields()) return;
      if (!object(draft.criteria)) draft.criteria = {};
      let key = 'criterion', n = 1;
      while (Object.hasOwn(draft.criteria, key)) key = `criterion_${++n}`;
      draft.criteria[key] = ''; publish(); renderCriteria();
    };
    $p('#addStrategy').onclick = () => {
      if (!validFields()) return;
      if (!Array.isArray(draft.queries)) draft.queries = [];
      let name = 'strategy', n = 1;
      while (draft.queries.some(q => q.name === name)) name = `strategy_${++n}`;
      draft.queries.push({name, source: 'openalex', language: 'en', query: ''}); publish(); renderQueries();
      const added = $p('#protocolQueries').lastElementChild;
      added.open = true; added.scrollIntoView({behavior: 'smooth', block: 'nearest'}); added.querySelector('[data-field=name]').focus();
    };
  }
  function renderCriteria() {
    const entries = Object.entries(object(draft.criteria) ? draft.criteria : {});
    $p('#protocolCriteria').innerHTML = entries.map(([key, value], i) => `<div class="protocol-criterion" data-criterion="${i}">${field('Criterion name', key, 'key')}${field('Criterion value', pretty(value), 'value', true)}<button type="button" class="outline remove-criterion">Remove criterion</button></div>`).join('');
    $p('#protocolCriteria').querySelectorAll('[data-criterion]').forEach((row, i) => {
      let key = entries[i][0];
      const structured = typeof entries[i][1] !== 'string';
      const name = row.querySelector('[data-field=key]');
      name.oninput = () => {
        const next = name.value;
        if (!next.trim() || (next !== key && Object.hasOwn(draft.criteria, next))) { name.setCustomValidity(tr('Criterion names must be unique and nonempty.')); return; }
        name.setCustomValidity('');
        draft.criteria = Object.fromEntries(Object.entries(draft.criteria).map(([k, v]) => [k === key ? next : k, v]));
        key = next; publish();
      };
      const value = row.querySelector('[data-field=value]');
      value.oninput = () => structured ? setJSON(value, parsed => { draft.criteria[key] = parsed; }) : (draft.criteria[key] = value.value, publish());
      row.querySelector('button').onclick = () => { if (!validFields()) return; delete draft.criteria[key]; publish(); renderCriteria(); };
    });
  }
  function optionsMarkup(query) {
    if (query.parameters !== undefined && !object(query.parameters)) return '';
    const parameters = query.parameters || {};
    const fields = [['filter', 'Search filter'], ['sort', 'Sort order'], ['max_results', 'Maximum records'], ['max_pages', 'Maximum pages'], ['per_page', 'Records per page']];
    return `<details class="collection-options ${query.source === 'openalex' ? '' : 'hidden'}"><summary>Collection options</summary><div class="protocol-form-grid">${fields.map(([key, label]) => `<label><span>${label}</span><input data-parameter="${key}" data-no-translate ${key.startsWith('max_') || key === 'per_page' ? 'type="number" min="1" step="1"' : ''} value="${esc(parameters[key] ?? '')}"></label>`).join('')}</div></details>`;
  }
  function renderQueries() {
    const queries = Array.isArray(draft.queries) ? draft.queries : [];
    $p('#protocolQueries').innerHTML = queries.map((query, i) => `<details class="protocol-query" data-query="${i}"><summary><span class="protocol-query-heading"><strong data-query-title>${esc(query.name || tr('Edit strategy'))}</strong><small data-query-meta>${esc([query.source, query.language].filter(Boolean).join(' · '))}</small></span><span class="protocol-query-action">Edit strategy</span></summary><div class="protocol-query-content"><div class="protocol-form-grid">${field('Strategy name', query.name, 'name')}${field('Source', query.source, 'source')}${languageField(query.language)}</div>${field('Exact search terms', query.query, 'query', true)}${optionsMarkup(query)}<details><summary>Parameters (JSON)</summary>${field('Parameters (JSON)', query.parameters === undefined ? '' : JSON.stringify(query.parameters, null, 2), 'parameters', true)}</details><button type="button" class="outline remove-strategy">Remove strategy</button></div></details>`).join('');
    $p('#protocolQueries').querySelectorAll('[data-query]').forEach((row, i) => {
      row.querySelectorAll('[data-field]').forEach(input => input.oninput = () => {
        const key = input.dataset.field;
        if (key === 'parameters') setJSON(input, value => {
          if (value === undefined) delete queries[i].parameters; else queries[i].parameters = value;
          row.querySelectorAll('[data-parameter]').forEach(control => { control.value = object(value) ? value[control.dataset.parameter] ?? '' : ''; control.disabled = value !== undefined && !object(value); });
        }, true);
        else {
          if (key === 'name') {
            const duplicate = !input.value.trim() || queries.some((q, n) => n !== i && q.name === input.value);
            input.setCustomValidity(duplicate ? tr('Strategy names must be unique and nonempty.') : '');
            if (duplicate) return;
          }
          queries[i][key] = input.value;
          if (key === 'name') row.querySelector('[data-query-title]').textContent = input.value;
          if (key === 'source' || key === 'language') row.querySelector('[data-query-meta]').textContent = [queries[i].source, queries[i].language].filter(Boolean).join(' · ');
          publish();
        }
      });
      row.querySelector('[data-field=source]').addEventListener('input', event => { row.querySelector('.collection-options')?.classList.toggle('hidden', event.target.value !== 'openalex'); });
      row.querySelectorAll('[data-parameter]').forEach(input => input.oninput = () => {
        const advanced = row.querySelector('[data-field=parameters]');
        if (!advanced.checkValidity()) {
          input.value = queries[i].parameters?.[input.dataset.parameter] ?? '';
          advanced.reportValidity(); return;
        }
        if (!input.checkValidity()) return;
        const key = input.dataset.parameter;
        if (!object(queries[i].parameters)) queries[i].parameters = {};
        if (!input.value) delete queries[i].parameters[key];
        else queries[i].parameters[key] = input.type === 'number' ? Number(input.value) : input.value;
        row.querySelector('[data-field=parameters]').value = JSON.stringify(queries[i].parameters, null, 2);
        publish();
      });
      row.querySelector('button').onclick = () => { if (!validFields()) return; queries.splice(i, 1); publish(); renderQueries(); };
    });
  }
  function fingerprint() { return JSON.stringify([...$p('#runForm').querySelectorAll('input,textarea,select')].map(input => input.value)); }
  function mount() {
    if (mounted) return;
    mounted = true;
    if (typeof PT !== 'undefined') Object.assign(PT, window.PROTOCOL_PT);
    let root = $p('#protocolEditor');
    if (!root) { root = document.createElement('div'); root.id = 'protocolEditor'; $p('#config').closest('label').before(root); }
    root.innerHTML = '<p id="protocolError" class="error" role="alert"></p><fieldset id="protocolEditorFields"></fieldset>';
    $p('#config').addEventListener('input', () => { if (parseAdvanced()) { if (draft.method) $p('#methodSelect').value = draft.method; edit(); } });
    $p('#methodSelect').addEventListener('change', () => { if (!validFields()) { $p('#methodSelect').value = draft.method || 'scoping'; return; } if (parseAdvanced()) { draft.method = $p('#methodSelect').value; publish(); edit(); } });
  }
  function open(config) { mount(); setupStep = 0; draft = clone(config); publish(); edit(); baseline = fingerprint(); }
  function summaryValue(value) {
    if (Array.isArray(value)) return value.map(summaryValue).join('; ');
    if (object(value)) return Object.entries(value).map(([key, item]) => `${key}: ${summaryValue(item)}`).join('\n');
    return String(value ?? '');
  }
  function showSetupStep(step) {
    setupStep = step;
    document.querySelectorAll('[data-setup-step]').forEach(el => { el.hidden = Number(el.dataset.setupStep) !== step; });
    document.querySelectorAll('#setupProgress li').forEach((el, index) => {
      if (index === step) el.setAttribute('aria-current', 'step'); else el.removeAttribute('aria-current');
    });
    $p('#setupBack').hidden = step === 0;
    $p('#setupNext').classList.toggle('hidden', step === 3);
    $p('#createRunButton').classList.toggle('hidden', step !== 3);
    $p('#setupConfirmation').classList.toggle('hidden', step !== 3);
    $p('#advancedConfig').hidden = step !== 3;
    if (step === 3) {
      $p('#setupConfirmation').innerHTML = `<h3>${tr('Confirm your research plan')}</h3><p>${tr('Creating this project freezes its criteria and search strategies. Later changes create a new project and preserve earlier decisions.')}</p><dl><dt>${tr('Project name')}</dt><dd data-no-translate>${esc($p('#runForm [name=name]').value)}</dd><dt>${tr('Protocol version')}</dt><dd data-no-translate>${esc(draft.version)}</dd><dt>${tr('Review stage')}</dt><dd>${esc(tr(draft.active_stage === 'full_text' ? 'Full text' : draft.active_stage === 'title_abstract' ? 'Title and abstract' : 'Method default'))}</dd><dt>${tr('Research question')}</dt><dd data-no-translate>${esc(draft.question)}</dd><dt>${tr('Eligibility criteria')}</dt><dd data-no-translate>${esc(summaryValue(draft.criteria))}</dd><dt>${tr('Search strategies')}</dt><dd data-no-translate>${esc((draft.queries || []).map(q => q.name + ': ' + q.query).join('\n'))}</dd></dl>`;
    }
  }
  function validateSetup(all = false) {
    const inputs = [...$p('#runForm').querySelectorAll('input,textarea,select')];
    const invalid = inputs.find(input => (all || !input.closest('[data-setup-step]')?.hidden) && !input.checkValidity());
    if (!invalid) return true;
    const panel = invalid.closest('[data-setup-step]');
    showSetupStep(panel ? Number(panel.dataset.setupStep) : 3);
    for (let el = invalid.parentElement; el; el = el.parentElement) if (el.tagName === 'DETAILS') el.open = true;
    invalid.reportValidity();
    return false;
  }
  function advanceSetup() {
    if (!validateSetup()) return;
    if (setupStep < 3) { showSetupStep(setupStep + 1); $p('#runDialog').scrollTop = 0; }
  }
  $p('#setupNext').onclick = advanceSetup;
  $p('#setupBack').onclick = () => showSetupStep(Math.max(0, setupStep - 1));
  function confirmed() {
    if (setupStep !== 3) { advanceSetup(); return false; }
    return validateSetup(true);
  }
  function read() {
    if ($p('#config').value !== lastJSON && parseAdvanced()) edit();
    if (!validFields() || !$p('#runForm').checkValidity()) throw Error(tr($p('#config').validationMessage || 'Enter valid JSON.'));
    return clone(draft);
  }
  function render() {
    const root = $p('#protocolSummary');
    if (!root || typeof current === 'undefined' || !current) return;
    const config = current.snapshot;
    const pairs = values => Object.entries(object(values) ? values : {}).map(([key, value]) => `<div class="protocol-fact"><dt data-no-translate>${esc(key)}</dt><dd data-no-translate>${esc(pretty(value))}</dd></div>`).join('');
    root.innerHTML = `<div class="protocol-question"><span class="eyebrow">Research question</span><h3 data-no-translate>${esc(config.question || '')}</h3><p><span>Protocol version</span> <strong data-no-translate>${esc(config.version || '')}</strong></p></div><div class="protocol-summary-grid"><section class="panel"><h3>Scope (PCC)</h3><dl>${pairs(config.pcc) || '<p>Not specified</p>'}</dl></section><section class="panel"><h3>Eligibility criteria</h3><dl>${pairs(config.criteria) || '<p>No criteria defined.</p>'}</dl></section></div><h3>Search strategies</h3><div class="protocol-strategies">${(config.queries || []).map((query, i) => `<article class="panel strategy-card"><h4 data-no-translate>${esc(query.name)}</h4><p data-no-translate>${esc(query.source)}${query.language ? ` · ${esc(query.language)}` : ''}</p><pre class="strategy-terms" data-no-translate>${esc(query.query)}</pre>${query.parameters === undefined ? '' : `<details><summary>Parameters (JSON)</summary><pre data-no-translate>${esc(JSON.stringify(query.parameters, null, 2))}</pre></details>`}<button type="button" class="outline" data-open-strategy="${i}">Use this strategy</button></article>`).join('') || '<p>No search strategies defined.</p>'}</div>`;
    const framework = config.method_snapshot?.framework;
    if (framework) {
      const components = (framework.components || []).map(c => `<li>${esc(c.name)}</li>`).join('');
      const guidelines = (framework.reporting_guidelines || []).map(g => `<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.name)}</a>`).join(' · ');
      root.insertAdjacentHTML('afterbegin', `<section class="panel"><h3>Review methodology</h3><p><a href="${esc(framework.reference)}" target="_blank" rel="noopener">${esc(framework.title)}</a></p><ul>${components}</ul><p>Reporting guidelines: ${guidelines}</p><p>${esc(framework.compliance)}</p></section>`);
    }
    root.insertAdjacentHTML('afterbegin', '<p><strong>AI assistance:</strong> Copilot</p>');
    root.querySelectorAll('[data-open-strategy]').forEach(button => button.onclick = () => window.openSearchStrategy?.(config.queries[Number(button.dataset.openStrategy)].name));
  }
  return {mount, open, read, render, confirmed, isDirty: () => mounted && fingerprint() !== baseline, mayClose: () => !mounted || fingerprint() === baseline || confirm(tr('Discard this protocol draft?'))};
})();
