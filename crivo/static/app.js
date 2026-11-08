// Crivo local workspace. Plain browser JavaScript, no build step.
// Globals ($, esc, api, safe, view, notice) are part of the extension surface used by downstream apps.

const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

let runs = [];
let methods = [];
let current = null;
let records = [];
let selected = null;
let keywordFilters = [];
let pendingFilter = null;

const template = {
  version: '1.0.0',
  method: 'scoping',
  question: 'What evidence exists about the phenomenon of interest?',
  pcc: {population: 'Define units of analysis', concept: 'Define the concept', context: 'Define the context'},
  criteria: {
    period: 'Specify exact start and end dates',
    publication: 'Define eligible publication types',
    context: 'Specify settings',
    mechanism: 'Specify mechanism of interest',
    phenomenon: 'Specify eligible outcomes or phenomena',
    evidence: 'Quantitative, qualitative and mixed empirical studies; relevant reviews as context',
  },
  queries: [{
    name: 'baseline-en', source: 'openalex', language: 'en', query: '("concept") AND ("context")',
    parameters: {per_page: 100, max_pages: 10, max_results: 1000},
  }],
};

// ---- Infrastructure ---------------------------------------------------------

function notice(message, error = false) {
  $('#notice').textContent = message;
  $('#notice').className = error ? 'error' : '';
}

async function api(path, body) {
  const options = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const res = await fetch('/api/' + path, options);
  let data;
  try {
    data = await res.json();
  } catch {
    throw Error(`The server returned an unexpected response (HTTP ${res.status}).`);
  }
  if (!res.ok) throw Error(data.error || res.statusText);
  return data;
}

function safe(fn) {
  return async event => {
    try {
      await fn(event);
    } catch (err) {
      notice(err.message, true);
    }
  };
}

function view(name) {
  document.querySelectorAll('.view').forEach(el => el.classList.toggle('hidden', el.id !== name));
  document.querySelectorAll('nav button').forEach(el => el.classList.toggle('active', el.dataset.view === name));
}

// ---- Record state -----------------------------------------------------------

function stage() {
  return current?.snapshot.active_stage;
}

function stageLabel(name) {
  return {title_abstract: 'T/A', full_text: 'Full text'}[name] || name;
}

// Latest judgment in the run's active stage (or overall when the run has none).
function latest(record) {
  return record.annotations.filter(a => !stage() || a.data.stage === stage()).at(-1);
}

function size(bytes) {
  return bytes >= 1e6 ? (bytes / 1e6).toFixed(1) + ' MB' : Math.ceil(bytes / 1e3) + ' KB';
}

function options(values, chosen) {
  return values.map(v => `<option value="${esc(v)}" ${v === chosen ? 'selected' : ''}>${esc(v)}</option>`).join('');
}

// Records in the screening queue: not linked as duplicates and not hidden by an active keyword filter.
function activeRecords() {
  return records.filter(r => !r.duplicate_of && !r.filtered_out);
}

function matchesFilter(record, filter) {
  switch (filter) {
    case 'all': return true;
    case 'pending': return !latest(record);
    case 'with_text': return record.documents.length > 0;
    case 'without_text': return record.documents.length === 0;
    default: return latest(record)?.data.decision === filter;
  }
}

// ---- Rendering --------------------------------------------------------------

async function refresh() {
  runs = await api('runs');
  $('#runs').innerHTML = runs.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join('');
  current = runs.find(r => r.id === current?.id) || runs[0] || null;
  if (current) {
    $('#runs').value = current.id;
    [records, keywordFilters] = await Promise.all([api(`runs/${current.id}/records`), api(`runs/${current.id}/filters`)]);
  } else {
    records = [];
  }
  render();
}

function render() {
  renderSearch();
  if (!current) return;
  const method = current.snapshot.method_snapshot;
  const priorFilter = $('#statusFilter').value;
  $('#statusFilter').innerHTML =
    '<option value="all">All active records</option><option value="pending">Unreviewed</option>' +
    '<option value="with_text">Full text attached</option><option value="without_text">Full text missing</option>' +
    method.decisions.map(d => `<option value="${esc(d)}">${esc(d)}</option>`).join('') +
    (records.some(r => r.filtered_out) ? '<option value="filtered">Hidden by keyword filters</option>' : '');
  if ([...$('#statusFilter').options].some(o => o.value === priorFilter)) $('#statusFilter').value = priorFilter;

  $('#runTitle').setAttribute('data-no-translate', '');
  $('#question').setAttribute('data-no-translate', '');
  $('#runTitle').textContent = current.name;
  $('#question').textContent = current.snapshot.question;
  $('#runVersion').textContent = 'PROTOCOL ' + current.snapshot.version;
  $('#methodBadge').textContent = method.name;
  $('#snapshot').textContent = JSON.stringify(current.snapshot, null, 2) + '\n\nSHA-256: ' + current.hash;
  $('#export').href = `/api/runs/${current.id}/export`;

  renderStats();
  const active = activeRecords();
  if (!selected || !active.some(r => r.id === selected)) selected = active[0]?.id;
  renderList();
  renderPaper();
  renderDuplicates();
  renderFilters();
}

function renderStats() {
  const active = activeRecords();
  const reviewed = active.filter(r => latest(r)).length;
  const tiles = stage() === 'full_text'
    ? [
      [active.length, 'Records in this run'],
      [active.filter(r => r.annotations.some(a => a.data.stage === 'title_abstract')).length, 'Title/abstract screened'],
      [reviewed, 'Full text reviewed'],
      [active.length - reviewed, 'Awaiting full-text review'],
    ]
    : [
      [records.length, 'Imported records'],
      [active.length, 'Unique records'],
      [reviewed, 'Reviewed records'],
      [active.length - reviewed, 'Awaiting review'],
    ];
  $('#stats').innerHTML = tiles.map(([n, label]) => `<div class="stat"><strong>${n}</strong><span>${label}</span></div>`).join('');
}

function recordTags(record) {
  const tags = [];
  if (record.documents.length) tags.push('<span class="tag">Full text</span>');
  if (record.filtered_out) tags.push('<span class="tag excluir">Filtered out</span>');
  else if (record.filters.some(f => f.outcome === 'unverifiable')) tags.push('<span class="tag incerto">Unverifiable</span>');
  const decision = latest(record)?.data.decision;
  const previous = record.annotations.at(-1)?.data;
  if (stage() && !decision && previous) {
    tags.push(`<span class="tag ${esc(previous.decision)}">${esc(stageLabel(previous.stage))} · ${esc(previous.decision)}</span>`);
  }
  tags.push(`<span class="tag ${esc(decision || '')}">${esc(decision || (stage() ? 'Pending' : 'Unreviewed'))}</span>`);
  return tags.join('');
}

function visibleRecords() {
  const query = $('#filter').value.toLowerCase();
  const filter = $('#statusFilter').value;
  if (filter === 'filtered') return records.filter(r => !r.duplicate_of && r.filtered_out && r.data.title.toLowerCase().includes(query));
  return activeRecords().filter(r => r.data.title.toLowerCase().includes(query) && matchesFilter(r, filter));
}

function renderList() {
  const sources = r => r.sources.map(s => s.source).filter((s, i, all) => all.indexOf(s) === i).join(', ');
  $('#recordList').innerHTML = visibleRecords().map(r => `
    <button class="record ${r.id === selected ? 'selected' : ''}" data-record="${r.id}">
      <strong>${esc(r.data.title)}</strong>
      <small>${esc(r.data.year || 'Year unknown')} · ${esc(sources(r))}</small>
      ${recordTags(r)}
    </button>`).join('') || '<div class="empty">No matching records.</div>';
  document.querySelectorAll('[data-record]').forEach(button => {
    button.onclick = () => select(button.dataset.record);
  });
}

function select(id) {
  selected = id;
  renderList();
  renderPaper();
  document.querySelector(`[data-record="${id}"]`)?.scrollIntoView({block: 'nearest'});
}

function fullTextSection(record) {
  const documents = record.documents.length
    ? `<ul class="documents">${record.documents.map(doc => `
        <li>
          <a href="/api/runs/${current.id}/documents/${doc.id}" target="_blank" rel="noopener">${esc(doc.filename)}</a>
          <small>${esc(doc.media_type)} · ${size(doc.size)} · ${esc(doc.source)}${doc.note ? ' · ' + esc(doc.note) : ''}</small>
        </li>`).join('')}</ul>`
    : '<p class="muted">No full text attached. Missing full text is a retrieval gap, not a reason to exclude.</p>';
  const earlier = record.annotations
    .filter(a => stage() && a.data.stage !== stage())
    .map(a => `${stageLabel(a.data.stage)} → ${a.data.decision}`)
    .filter((v, i, all) => all.lastIndexOf(v) === i);
  return `<h3>Full text</h3>${documents}${earlier.length ? `<p class="muted">Earlier stages: ${esc(earlier.join(' · '))}</p>` : ''}`;
}

function filterOutcome(result) {
  if (result.outcome === 'kept') return `kept · mentions ${result.mentions.join(', ')}`;
  if (result.outcome === 'unverifiable') return `unverifiable · no term found, ${result.missing.join(', ')} missing`;
  return result.mentions.length ? `filtered out · mentions ${result.mentions.join(', ')}` : 'filtered out · no term found';
}

function filterSection(record) {
  if (!record.filters.length) return '';
  return `<p class="muted filter-results">Keyword filters: ${record.filters.map(f => `<span>${esc(f.name)}: ${esc(filterOutcome(f))}</span>`).join(' · ')}</p>`;
}

function assessmentForm(record, method, data) {
  const defaultDecision = data.decision || (method.decisions.includes('incerto') ? 'incerto' : method.decisions[0]);
  const exclusionOptions = Object.entries(method.exclusion_codes)
    .map(([code, label]) => `<option value="${esc(code)}" ${code === data.exclusion_code ? 'selected' : ''}>${esc(code)} · ${esc(label)}</option>`)
    .join('');
  return `
    <form id="annotationForm">
      <div class="section-title"><h3>Your assessment</h3><span class="tag">${latest(record) ? 'Revision' : 'New decision'}</span></div>
      <details><summary>Method guidance & run criteria</summary><p>${esc(method.guidance)}</p><pre>${esc(JSON.stringify(current.snapshot.criteria, null, 2))}</pre></details>
      <div class="checks">${method.fields.map(f => `<label>${esc(f)}<select name="check_${esc(f)}">${options(['uncertain', 'meets', 'fails'], data.checks?.[f] || 'uncertain')}</select></label>`).join('')}</div>
      <div class="formgrid">
        <label>Decision<select name="decision">${options(method.decisions, defaultDecision)}</select></label>
        <label>Stage<select name="stage">${options(method.stages, data.stage || stage() || method.stages[0])}</select></label>
        <label>Reviewer<input name="reviewer" required value="${esc(data.reviewer || 'Local reviewer')}"></label>
        <label>Exclusion reason<select name="exclusion_code"><option value="">Select if excluding</option>${exclusionOptions}</select></label>
      </div>
      <label>Rationale<textarea name="rationale" required rows="2">${esc(data.rationale || '')}</textarea></label>
      <label>Evidence quote<textarea name="quote" rows="2" placeholder="Required for exclusion; preserve the original wording">${esc(data.quote || '')}</textarea></label>
      <label>Page / section<input name="location" value="${esc(data.location || '')}"></label>
      <label>Notes<textarea name="notes" rows="2">${esc(data.notes || '')}</textarea></label>
      <div class="save"><span class="muted">Saved locally, with history</span><button>Save assessment</button></div>
    </form>`;
}

function renderPaper() {
  const record = records.find(r => r.id === selected);
  if (!record) {
    $('#paper').innerHTML = '<div class="empty">Import records to start screening.</div>';
    return;
  }
  const method = current.snapshot.method_snapshot;
  const previous = record.annotations.at(-1);
  const data = latest(record)?.data || {};
  $('#paper').innerHTML = `
    <div class="eyebrow">RECORD / ${record.id.slice(0, 8)} · ${esc(record.data.year || 'UNDATED')}</div>
    <h2>${esc(record.data.title)}</h2>
    <div class="metadata">${esc(record.data.authors || 'Authors not supplied')}<br>${esc(record.data.doi || 'No DOI supplied')}</div>
    <h3>Abstract</h3>
    <div class="abstract">${esc(record.data.abstract || 'Abstract unavailable. Missing information should be marked uncertain.')}</div>
    ${fullTextSection(record)}
    ${filterSection(record)}
    ${assessmentForm(record, method, data)}
    <details><summary>Decision history (${record.annotations.length})</summary>${record.annotations.slice().reverse().map(a => `
      <p><strong>${esc(a.data.decision)}</strong> · ${esc(a.data.reviewer)} (${esc(a.data.actor_type)}) · ${esc(a.created)}</p>
      <pre>${esc(JSON.stringify(a.data, null, 2))}</pre>`).join('') || '<p>No decisions yet.</p>'}</details>
    <details><summary>Source provenance (${record.sources.length})</summary><pre>${esc(JSON.stringify(record.sources, null, 2))}</pre></details>`;

  $('#annotationForm').onsubmit = safe(async event => {
    event.preventDefault();
    const annotation = Object.fromEntries(new FormData(event.target));
    annotation.checks = {};
    for (const field of method.fields) {
      annotation.checks[field] = annotation['check_' + field];
      delete annotation['check_' + field];
    }
    // The server rejects the save if someone else decided in the meantime.
    annotation.expected_previous = previous?.id || null;
    annotation.actor_type = 'human';
    await api(`runs/${current.id}/annotate`, {record_id: record.id, annotation});
    await refresh();
    notice('Assessment saved. Previous decisions remain in the history.');
  });
}

function renderDuplicates() {
  const title = id => records.find(r => r.id === id)?.data.title;
  $('#duplicateList').innerHTML = records.filter(r => r.duplicate_of).map(r => `
    <div class="duplicate">
      <button data-restore="${r.id}" class="outline">Restore</button>
      <strong>${esc(r.data.title)}</strong><br>
      <small>${esc(r.duplicate_reason)} → ${esc(title(r.duplicate_of))}</small>
    </div>`).join('') || '<p class="muted">No linked duplicates.</p>';
  document.querySelectorAll('[data-restore]').forEach(button => {
    button.onclick = safe(async () => {
      await api(`runs/${current.id}/restore`, {record_id: button.dataset.restore});
      await refresh();
      notice('Duplicate link removed.');
    });
  });
}

function renderFilters() {
  const hidden = records.filter(r => !r.duplicate_of && r.filtered_out).length;
  const unverifiable = activeRecords().filter(r => r.filters.some(f => f.outcome === 'unverifiable')).length;
  $('#queueSummary').textContent = hidden || unverifiable ? `${hidden} hidden by keyword filters · ${unverifiable} unverifiable` : '';
  $('#filterList').innerHTML = keywordFilters.map(f => `
    <div class="duplicate">
      <button class="outline" data-toggle-filter="${f.id}" data-active="${f.active}">${f.active ? 'Switch off' : 'Switch on'}</button>
      <strong data-no-translate>${esc(f.definition.name)}</strong> <span class="tag ${f.active ? 'avancar' : ''}">${f.active ? 'Active' : 'Off'}</span><br>
      <small>${f.definition.mode === 'keep' ? 'Keep records mentioning' : 'Hide records mentioning'}: <span data-no-translate>${esc(f.definition.terms.join(', '))}</span> · ${esc(f.definition.fields.join(', '))}</small>
    </div>`).join('') || '<p class="muted">No keyword filters yet.</p>';
  document.querySelectorAll('[data-toggle-filter]').forEach(button => {
    button.onclick = safe(async () => {
      const active = button.dataset.active !== 'true';
      await api(`runs/${current.id}/filters/toggle`, {filter_id: button.dataset.toggleFilter, active});
      await refresh();
      notice(active ? 'Filter switched on.' : 'Filter switched off. Its records are back in the queue.');
    });
  });
}

function filterDefinition(form) {
  const data = new FormData(form);
  const split = (text, separator) => text.split(separator).map(t => t.trim()).filter(Boolean);
  return {name: data.get('name'), terms: split(data.get('terms'), '\n'), fields: split(data.get('fields'), ','), mode: data.get('mode')};
}

function renderSearch() {
  const queries = current?.snapshot.queries.filter(q => q.source === 'openalex') || [];
  $('#searchQuery').innerHTML = queries.map(q => `<option value="${esc(q.name)}">${esc(q.name)}</option>`).join('');
  $('#executeSearch').disabled = !queries.length;
  showSearchParameters();
}

function showSearchParameters() {
  const query = current?.snapshot.queries.find(q => q.name === $('#searchQuery').value);
  $('#searchParameters').textContent = query
    ? JSON.stringify(query, null, 2)
    : 'Add an OpenAlex query by creating a new run or revising this run.';
}

// ---- Runs, import, deduplication and search ---------------------------------

function openRun(config = template) {
  $('#config').value = JSON.stringify(config, null, 2);
  $('#methodSelect').value = config.method || 'scoping';
  $('#runDialog').showModal();
}

function requireRun() {
  if (!current) throw Error('Create a run first.');
}

$('#newRun').onclick = () => openRun();
$('#forkRun').onclick = () => {
  if (!current) return;
  const config = structuredClone(current.snapshot);
  delete config.method_snapshot;
  config.version += '-revision';
  openRun(config);
};
$('#closeDialog').onclick = () => $('#runDialog').close();

$('#runForm').onsubmit = safe(async event => {
  event.preventDefault();
  const config = JSON.parse($('#config').value);
  config.method = $('#methodSelect').value;
  current = await api('runs', {name: new FormData(event.target).get('name'), config});
  selected = null;
  $('#runDialog').close();
  await refresh();
  view('import');
  notice('Run created with a frozen parameter snapshot.');
});

$('#runs').onchange = safe(async event => {
  current = runs.find(r => r.id === event.target.value);
  selected = null;
  pendingFilter = null;
  $('#filterPreview').textContent = '';
  $('#applyFilter').classList.add('hidden');
  $('#dedupeResult').textContent = '';
  $('#applyDedupe').classList.add('hidden');
  await refresh();
});

document.querySelectorAll('nav button').forEach(button => {
  button.onclick = () => view(button.dataset.view);
});
$('#filter').oninput = renderList;
$('#statusFilter').onchange = renderList;

$('#importForm').onsubmit = safe(async event => {
  event.preventDefault();
  requireRun();
  const form = new FormData(event.target);
  const data = JSON.parse(await form.get('file').text());
  const result = await api(`runs/${current.id}/import`, {source: form.get('source'), query: form.get('query'), records: data});
  await refresh();
  view('screen');
  notice(`Imported ${result.added} new records; ${result.received} source records preserved.`);
});

$('#scan').onclick = safe(async () => {
  requireRun();
  const result = await api(`runs/${current.id}/dedupe`);
  const title = id => records.find(r => r.id === id)?.data.title || id;
  $('#dedupeResult').innerHTML = `<h3>${result.matches.length} exact matches · ${result.candidates.length} candidates</h3>` +
    [...result.matches, ...result.candidates].map(m => `
      <div class="duplicate"><span class="tag">${esc(m.reason)}</span><p>${esc(title(m.record))}<br>↳ ${esc(title(m.canonical))}</p></div>`).join('');
  $('#applyDedupe').classList.toggle('hidden', !result.matches.length);
});

$('#applyDedupe').onclick = safe(async () => {
  const result = await api(`runs/${current.id}/dedupe`, {});
  await refresh();
  $('#applyDedupe').classList.add('hidden');
  $('#dedupeResult').textContent = '';
  notice(`${result.matches.length} duplicate links applied. Originals preserved.`);
});

$('#filterForm').onsubmit = safe(async event => {
  event.preventDefault();
  requireRun();
  const preview = await api(`runs/${current.id}/filters/preview`, {filter: filterDefinition(event.target)});
  pendingFilter = preview.definition;
  const list = (outcome, label) => {
    const items = preview.records.filter(r => r.outcome === outcome);
    return items.length ? `<details><summary>${label} (${items.length})</summary><ul>${items.map(r => `<li>${esc(r.title)} <small class="muted">${esc(filterOutcome(r))}</small></li>`).join('')}</ul></details>` : '';
  };
  const {kept, filtered_out: out, unverifiable} = preview.counts;
  $('#filterPreview').innerHTML = `<h3>${kept} kept · ${out} hidden · ${unverifiable} unverifiable</h3>` +
    list('filtered_out', 'Would be hidden') + list('unverifiable', 'Unverifiable, stays in the queue') + list('kept', 'Kept');
  $('#applyFilter').classList.remove('hidden');
});

$('#applyFilter').onclick = safe(async () => {
  if (!pendingFilter) return;
  await api(`runs/${current.id}/filters`, {filter: pendingFilter});
  pendingFilter = null;
  $('#applyFilter').classList.add('hidden');
  $('#filterPreview').textContent = '';
  await refresh();
  notice('Keyword filter applied. Hidden records are kept and can be shown again at any time.');
});

$('#searchQuery').onchange = showSearchParameters;
$('#searchForm').onsubmit = safe(async event => {
  event.preventDefault();
  requireRun();
  const button = $('#executeSearch');
  button.disabled = true;
  $('#searchStatus').textContent = 'Searching OpenAlex…';
  try {
    const result = await api(`runs/${current.id}/search`, {provider: 'openalex', query_name: $('#searchQuery').value});
    await refresh();
    $('#searchStatus').textContent = `${result.received} records retrieved. Complete search saved with provenance.`;
    notice('OpenAlex search completed.');
  } catch (error) {
    $('#searchStatus').textContent = error.message;
    throw error;
  } finally {
    button.disabled = false;
  }
});

// j / k move through the visible queue while screening, unless the user is typing.
document.addEventListener('keydown', event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, textarea, select, dialog')) return;
  if (!['j', 'k'].includes(event.key) || $('#screen').classList.contains('hidden')) return;
  const ids = visibleRecords().map(r => r.id);
  const next = ids[ids.indexOf(selected) + (event.key === 'j' ? 1 : -1)];
  if (next) select(next);
});

(async () => {
  try {
    fetch('/health').then(r => r.json()).then(h => { $('#version').textContent = 'v' + h.version; }).catch(() => {});
    methods = await api('methods');
    $('#methodSelect').innerHTML = methods.map(m => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('');
    await refresh();
  } catch (error) {
    notice(error.message, true);
  }
})();
