// Crivo local workspace. Plain browser JavaScript, no build step.
// Globals ($, esc, api, safe, view, notice) are part of the extension surface used by downstream apps.

const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

let runs = [];
let revisionOf = null;
let revisionHead = null;
let methods = [];
let current = null;
let records = [];
let selected = null;
let keywordFilters = [];
let collectionImports = [];
let taxonomies = [];
let searchBusy = false;
let refreshVersion = 0;
let creatingRun = false;
let pendingFilter = null;
let dirty = false;
let saving = false;
let reviewStep = 'eligibility';
let section = 'overview';
let pushNext = false;
let readerFontSize = 18;
let readerView = null;
let mobileScroll = {};
const readerCache = new Map();
function rememberReview() {
  if (!current || !selected) return;
  try { sessionStorage.setItem(`crivo-review-${current.id}`, JSON.stringify({selected, reviewStep, query: $('#filter').value, status: $('#statusFilter').value})); } catch { /* private mode */ }
}
function restoreReview() {
  if (!current) return;
  try {
    const saved = JSON.parse(sessionStorage.getItem(`crivo-review-${current.id}`) || 'null');
    if (!saved) return;
    selected = saved.selected;
    reviewStep = saved.reviewStep === 'coding' ? 'coding' : 'eligibility';
    // Populate the stage-specific status options before restoring the filter.
    render();
    selected = saved.selected;
    setQueueFilters(saved.query || '', saved.status || 'all');
    if (!$('#statusFilter').value) $('#statusFilter').value = 'all';
  } catch { /* invalid or unavailable session storage */ }
}
const eligibilityLabels = {retain: 'Retain for coding', exclude: 'Exclude', uncertain: 'Unsure / revisit', context: 'Keep for context'};
const articleTagLabels = {
  literature_review: 'Literature review', systematic_review_meta_analysis: 'Systematic review / meta-analysis',
  conceptual_theoretical: 'Conceptual / theoretical', methodological: 'Methodological', background_definitions: 'Background / definitions',
};
function availableEligibility() {
  return (current?.snapshot.method_snapshot.eligibility_decisions || ['retain', 'exclude', 'uncertain']).map(d => [d, eligibilityLabels[d]]);
}
function articleTagsForm(data) {
  return `<details class="review-extra"><summary>Article tags</summary><fieldset class="article-tags"><legend>Article tags</legend>${Object.entries(articleTagLabels).map(([value, label]) => `<label><input type="checkbox" name="tags" value="${value}" ${(data.tags || []).includes(value) ? 'checked' : ''}><span>${label}</span></label>`).join('')}</fieldset></details>`;
}

function eligibilityMode() { return stage() === 'full_text' && reviewStep === 'eligibility'; }
function eligibilityOf(record) { return record.eligibility?.at(-1); }
function suggestionOf(record) { return record.suggestions?.filter(s => s.data.kind !== 'change').at(-1); }
// An agent suggestion asks for a re-check while it disagrees with a human decision saved before it.
function toRecheck(record) {
  const [suggestion, decision] = [suggestionOf(record), eligibilityOf(record)];
  return !!(suggestion && decision && suggestion.created > decision.created && suggestion.data.decision !== decision.data.decision);
}
function switchReviewStep(step) {
  if (!mayLeave()) return;
  dirty = false;
  reviewStep = step;
  $('#statusFilter').value = 'all';
  selected = null;
  pushNext = true;
  render();
}


function mayLeave() {
  return !saving && (!dirty || confirm(translateText('Discard this unsaved assessment?')));
}

function toggleFocus(enabled) {
  document.body.classList.toggle('review-focus', enabled);
  $('#focusToggle').setAttribute('aria-pressed', String(enabled));
  $('#focusToggle').textContent = enabled ? 'Exit focus mode' : 'Focus mode';
  syncStickyOffsets();
}

function mobilePane(decide, scroll = false) {
  const switching = scroll && matchMedia('(max-width:760px)').matches && document.body.classList.contains('mobile-assess') !== decide;
  if (switching) mobileScroll[decide ? 'read' : 'decide'] = window.scrollY;
  document.body.classList.toggle('mobile-assess', decide);
  $('#mobileRead').setAttribute('aria-pressed', String(!decide));
  $('#mobileDecide').setAttribute('aria-pressed', String(decide));
  if (switching) window.scrollTo({top: mobileScroll[decide ? 'decide' : 'read'] ?? Math.max(0, $('#paper').offsetTop - 74), behavior: 'instant'});
}

function submitNext() {
  const form = $('#annotationForm');
  if (!form || saving) return;
  mobilePane(true);
  form.requestSubmit(form.querySelector('[name=advance]'));
}

function renderNavigation() {
  const visible = visibleRecords();
  const index = visible.findIndex(r => r.id === selected);
  $('#reviewPosition').textContent = `${index + 1} / ${visible.length}`;
  $('#reviewStage').textContent = stage() === 'full_text' ? '' : stageLabel(stage() || 'title_abstract');
  $('#previousPaper').disabled = saving || index <= 0;
  $('#nextPaper').disabled = saving || index < 0 || index >= visible.length - 1;
  $('#mobilePrevious').disabled = $('#previousPaper').disabled;
  $('#mobileNext').disabled = $('#nextPaper').disabled;
  $('#mobileSave').disabled = saving || !selected;
}

// Save & next jumps to the next paper still awaiting a decision, wrapping around the queue.
function unreviewed(record) { return matchesFilter(record, 'pending'); }
function nextUnreviewed(after = null) {
  const visible = visibleRecords();
  const start = visible.findIndex(r => r.id === after) + 1;
  return [...visible.slice(start), ...visible.slice(0, start)].find(r => r.id !== after && unreviewed(r))?.id;
}

function movePaper(offset) {
  const visible = visibleRecords();
  const next = visible[visible.findIndex(r => r.id === selected) + offset];
  if (next) select(next.id);
}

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

function showView(name) {
  $('.library-tools').open = false;
  $('#workspaceTools').open = false;
  section = name;
  document.body.dataset.view = name;
  document.querySelectorAll('.view').forEach(el => el.classList.toggle('hidden', el.id !== name));
  syncNav();
  if (name === 'protocol') window.ProtocolUI?.render();
  if (name === 'duplicates') renderDuplicates();
  if (name === 'filters') renderFilters();
  window.dispatchEvent(new CustomEvent('crivo:view', {detail: {section: name}}));
}

function navigationGroup(name) {
  if (['explorer', 'search', 'import', 'duplicates', 'filters'].includes(name)) return 'library';
  if (['screen', 'suggestions'].includes(name)) return 'review';
  if (name === 'report') return 'report';
  return name === 'results' ? 'findings' : ['overview', 'protocol'].includes(name) ? 'home' : null;
}
function syncNav() {
  const group = navigationGroup(section);
  $('#sectionNav').hidden = !group;
  document.querySelectorAll('[data-nav-group]').forEach(el => { el.hidden = el.dataset.navGroup !== group; });
  document.querySelectorAll('#sectionNav button[data-view]').forEach(el => {
    el.classList.toggle('active', el.dataset.view === section);
    if (el.dataset.view === section) el.setAttribute('aria-current', 'page'); else el.removeAttribute('aria-current');
  });
  const full = stage() === 'full_text';
  document.querySelectorAll('#appMenu button[data-view]').forEach(el => {
    const step = el.dataset.reviewStep;
    const onScreen = section === 'screen' && step && (!full || step === reviewStep);
    el.classList.toggle('active', step ? onScreen : navigationGroup(el.dataset.view) === group);
    if (el.classList.contains('active')) el.setAttribute('aria-current', 'page'); else el.removeAttribute('aria-current');
  });
}

function view(name) {
  if (name !== 'screen') {
    if (!mayLeave()) return;
    if (dirty) { dirty = false; renderPaper(); }
    toggleFocus(false);
  }
  const entering = name === 'screen' && section !== 'screen';
  if (section === 'screen') rememberReview();
  showView(name);
  pushNext = true;
  if (entering && current) {
    render();
  }
  syncURL();
}

// ---- URLs -------------------------------------------------------------------
// /runs/RUN/SECTION, where the screening section is `screen` (or `eligibility` / `coding`
// for full-text runs) and may end with /RECORD. Other views keep the current URL.

const SECTIONS = ['overview', 'explorer', 'results', 'report', 'suggestions', 'search', 'screen', 'protocol', 'duplicates', 'filters', 'import'];

function routePath() {
  if (section !== 'screen') return `/runs/${current.id}/${section}`;
  const step = stage() === 'full_text' ? reviewStep : 'screen';
  return `/runs/${current.id}/${step}` + (selected ? `/${selected}` : '');
}

function syncURL(push = pushNext) {
  pushNext = false;
  if (!current || !SECTIONS.includes(section)) return;
  if (section === 'screen') rememberReview();
  const path = routePath();
  if (path !== location.pathname) history[push ? 'pushState' : 'replaceState'](null, '', path);
}

function parseRoute(path) {
  const parts = path.split('/').filter(Boolean).map(decodeURIComponent);
  if (parts[0] === 'search') return {section: 'search'};
  if (parts[0] !== 'runs' || !parts[1]) return {section: 'overview'};
  const [, run, name = 'overview', record] = parts;
  if (['eligibility', 'coding'].includes(name)) return {run, section: 'screen', step: name, record};
  return {run, section: SECTIONS.includes(name) ? name : 'screen', record: name === 'screen' ? record : undefined};
}

function resetRunState() {
  window.SearchUI?.reset();
  reviewStep = 'eligibility';
  selected = null;
  pendingFilter = null;
  $('#filterPreview').textContent = '';
  $('#applyFilter').classList.add('hidden');
  $('#dedupeResult').textContent = '';
  $('#applyDedupe').classList.add('hidden');
}

function setQueueFilters(query, status) {
  $('#filter').value = lastQuery = query;
  $('#statusFilter').value = lastStatus = status;
}

// Restores run, section, review step and paper from the address bar.
async function applyRoute(initial = false) {
  if (await window.crivoApplyRoute?.(initial)) return;
  const route = parseRoute(location.pathname);
  if (initial || (route.run && route.run !== current?.id)) {
    if (!initial) resetRunState();
    const requestedSection = section;
    section = 'overview';
    await refresh(route.run);
    restoreReview();
    section = requestedSection;
    if (route.run && current?.id !== route.run) notice('This project was not found. Showing another project instead.', true);
  }
  dirty = false;
  if (!current) {
    showView('overview');
    return;
  }
  if (route.step && route.step !== reviewStep) {
    reviewStep = route.step;
    setQueueFilters($('#filter').value, 'all');
  }
  if (route.section !== 'screen') toggleFocus(false);
  showView(route.section);
  if (route.section === 'screen') {
    let id = route.record || selected;
    const record = records.find(r => r.id === id);
    if (record && !visibleRecords().some(r => r.id === id)) setQueueFilters('', record.filtered_out && !record.duplicate_of ? 'filtered' : 'all');
    if (id && !visibleRecords().some(r => r.id === id)) {
      if (current?.id === route.run) notice('This paper is not in the current queue. Showing the next unreviewed paper.', true);
      id = null;
    }
    selected = id || null;
  }
  render();
}

window.addEventListener('popstate', safe(async () => {
  if (!mayLeave()) {
    if (current) history.pushState(null, '', routePath());
    return;
  }
  dirty = false;
  await applyRoute();
}));

// ---- Record state -----------------------------------------------------------

function stage() {
  return current?.snapshot.active_stage;
}

function stageLabel(name) {
  return {title_abstract: 'Title & abstract', full_text: 'Full text'}[name] || name;
}

// Stage of any run; a run without an explicit stage uses its method's first stage.
function runStage(run) {
  return run?.snapshot.active_stage || run?.snapshot.method_snapshot.stages[0];
}

function projectRuns() {
  return runs.filter(r => r.project_id === current?.project_id).sort((a, b) => b.position - a.position);
}

function latestRunForStage(name) {
  return projectRuns().find(r => runStage(r) === name);
}

// Version picker grouped by stage, newest first, so stage and version read separately.
function renderRunPicker() {
  const list = projectRuns();
  const order = [...new Set([...(current?.snapshot.method_snapshot.stages || []), ...list.map(runStage)])];
  $('#runs').innerHTML = order.filter(s => list.some(r => runStage(r) === s)).map(s =>
    `<optgroup label="${esc(translateText(stageLabel(s)))}">${list.filter(r => runStage(r) === s).map(r =>
      `<option value="${r.id}">${esc(r.snapshot.version)} · #${r.position}</option>`).join('')}</optgroup>`).join('');
  if (current) $('#runs').value = current.id;
  renderStageSwitch();
}

function renderStageSwitch() {
  const box = $('#stageSwitch');
  const stages = current?.snapshot.method_snapshot.stages || [];
  box.classList.toggle('hidden', stages.length < 2);
  if (!current) return;
  box.querySelectorAll('button[data-stage]').forEach(button => {
    const name = button.dataset.stage;
    const active = runStage(current) === name;
    const target = latestRunForStage(name);
    button.classList.toggle('hidden', !stages.includes(name));
    button.classList.toggle('missing', !target);
    button.setAttribute('aria-pressed', String(active));
    button.title = translateText(active ? 'Current review stage' : target ? `Open the latest ${stageLabel(name).toLowerCase()} version` : 'Start this stage as a new version');
  });
}

// Latest judgment in the run's active stage (or overall when the run has none).
function latest(record) {
  if (eligibilityMode()) return eligibilityOf(record);
  if (codingMode() && activeTaxonomy()) return record.codings?.at(-1);
  return record.annotations.filter(a => !stage() || a.data.stage === stage()).at(-1);
}

function sourceLink(data) {
  const doi = String(data.doi || '').trim().replace(/^(https?:\/\/(dx\.)?doi\.org\/|doi:)/i, '');
  if (/^10\.\S+\/\S+$/.test(doi)) return 'https://doi.org/' + doi;
  return /^https?:\/\//i.test(data.url || '') ? data.url : '';
}

// The review queue collapses on wide screens (remembered) and opens as a drawer on phones.
const phoneLayout = () => matchMedia('(max-width:760px)').matches;
function queueHidden() {
  return phoneLayout() ? !document.body.classList.contains('queue-open') : document.body.classList.contains('sidebar-hidden');
}

// On phones the sections and tools fold into a menu under the application bar.
function toggleMenu(open) {
  document.body.classList.toggle('menu-open', open);
  $('#menuToggle').setAttribute('aria-expanded', String(open));
}

function syncSidebarToggle() {
  const hidden = queueHidden();
  $('#sidebarToggle').setAttribute('aria-pressed', String(hidden));
  $('#sidebarToggle').setAttribute('aria-label', hidden ? 'Show sidebar' : 'Hide sidebar');
}

function toggleSidebar(hidden) {
  if (phoneLayout()) {
    document.body.classList.toggle('queue-open', !hidden);
  } else {
    document.body.classList.toggle('sidebar-hidden', hidden);
    try { localStorage.setItem('crivo-sidebar-hidden', hidden ? '1' : ''); } catch { /* private mode */ }
  }
  syncSidebarToggle();
}

// Sticky offsets follow the real heights of the application bar and review toolbar.
function syncStickyOffsets() {
  const height = el => getComputedStyle(el).position === 'sticky' ? el.offsetHeight : 0;
  document.documentElement.style.setProperty('--bar-h', height($('.appbar')) + 'px');
  document.documentElement.style.setProperty('--toolbar-h', height($('.review-toolbar')) + 'px');
}

function size(bytes) {
  return bytes >= 1e6 ? (bytes / 1e6).toFixed(1) + ' MB' : Math.ceil(bytes / 1e3) + ' KB';
}

function options(values, chosen) {
  return values.map(v => `<option value="${esc(v)}" ${v === chosen ? 'selected' : ''}>${esc(v)}</option>`).join('');
}

// Records in the screening queue: not linked as duplicates and not hidden by an active keyword filter.
function activeRecords() {
  return records.filter(r => !r.duplicate_of && !r.filtered_out &&
    (stage() !== 'full_text' || reviewStep !== 'coding' || eligibilityOf(r)?.data.decision === 'retain'));
}

function matchesFilter(record, filter) {
  switch (filter) {
    case 'all': return true;
    case 'pending': return !latest(record) || (eligibilityMode() && latest(record)?.data.decision === 'uncertain');
    case 'with_text': return record.documents.length > 0;
    case 'without_text': return record.documents.length === 0;
    case 'recheck': return toRecheck(record);
    default: return latest(record)?.data.decision === filter;
  }
}

// ---- Rendering --------------------------------------------------------------

async function refresh(runId = current?.id) {
  const requestVersion = ++refreshVersion;
  const workspace = await api('workspace' + (runId ? '/' + encodeURIComponent(runId) : ''));
  if (requestVersion !== refreshVersion) return;
  runs = workspace.runs;
  current = workspace.current;
  records = workspace.records;
  keywordFilters = workspace.filters;
  collectionImports = workspace.imports;
  taxonomies = workspace.taxonomies;
  const projects = [...new Map(runs.map(r => [r.project_id, r.project_name])).entries()];
  $('#projects').innerHTML = projects.map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join('');
  if (current) $('#projects').value = current.project_id;
  renderRunPicker();
  render();
}

function render() {
  window.ResultsUI?.render();
  if (section === 'protocol') window.ProtocolUI?.render();
  renderSearch();
  renderFlow();
  if (!current) return;
  const method = current.snapshot.method_snapshot;
  document.body.classList.toggle('full-review', stage() === 'full_text');
  $('#reviewSteps').classList.toggle('hidden', stage() !== 'full_text');
  $('#eligibilityStep').setAttribute('aria-pressed', String(reviewStep === 'eligibility'));
  $('#codingStep').setAttribute('aria-pressed', String(reviewStep === 'coding'));
  $('#codingCount').textContent = `(${records.filter(r => !r.duplicate_of && !r.filtered_out && eligibilityOf(r)?.data.decision === 'retain').length})`;
  const decisions = eligibilityMode() ? availableEligibility().map(([key]) => key) : method.decisions;
  const priorFilter = $('#statusFilter').value;
  $('#statusFilter').innerHTML =
    '<option value="all">All active records</option><option value="pending">Unreviewed</option>' +
    '<option value="with_text">Full text attached</option><option value="without_text">Full text missing</option>' +
    decisions.map(d => `<option value="${esc(d)}">${esc(eligibilityMode() ? eligibilityLabels[d] : d)}</option>`).join('') +
    (records.some(r => r.filtered_out) ? '<option value="filtered">Hidden by keyword filters</option>' : '') +
    (eligibilityMode() && records.some(suggestionOf) ? `<option value="recheck">To re-check: AI disagrees (${activeRecords().filter(toRecheck).length})</option>` : '');
  if ([...$('#statusFilter').options].some(o => o.value === priorFilter)) $('#statusFilter').value = priorFilter;

  $('#runTitle').setAttribute('data-no-translate', '');
  $('#question').setAttribute('data-no-translate', '');
  $('#runTitle').textContent = current.project_name || current.name;
  $('#versionContext').textContent = `${translateText('Frozen version')}: ${current.snapshot.version} · ${stageLabel(stage())} · ${translateText('Original run name')}: ${current.name}`;
  $('#question').textContent = current.snapshot.question;
  $('#question').title = current.snapshot.question;
  $('#snapshot').textContent = JSON.stringify(current.snapshot, null, 2) + '\n\nSHA-256: ' + current.hash;
  $('#export').href = `/api/runs/${current.id}/export`;

  renderStats();
  const visible = visibleRecords();
  if (!selected || !visible.some(r => r.id === selected)) selected = nextUnreviewed() || visible[0]?.id;
  renderList();
  renderPaper();
  if (section === 'duplicates') renderDuplicates();
  if (section === 'filters') renderFilters();
  window.ExplorerUI?.render();
  window.SuggestionsUI?.render();
  syncNav();
  syncURL();
}

function renderStats() {
  const active = activeRecords();
  const reviewed = active.filter(r => latest(r)).length;
  const tiles = eligibilityMode()
    ? [[active.length, 'Papers for eligibility'],
      [active.filter(r => eligibilityOf(r)?.data.decision === 'retain').length, 'Retained for coding'],
      [active.filter(r => eligibilityOf(r)?.data.decision === 'exclude').length, 'Excluded after full text'],
      ...(current.snapshot.method_snapshot.eligibility_decisions?.includes('context') ? [[active.filter(r => eligibilityOf(r)?.data.decision === 'context').length, 'Kept for context']] : []),
      [active.filter(r => !eligibilityOf(r) || eligibilityOf(r).data.decision === 'uncertain').length, 'Awaiting eligibility decision'],
      ...(active.some(toRecheck) ? [[active.filter(toRecheck).length, 'To re-check']] : [])]
    : stage() === 'full_text'
    ? [
      [active.length, 'Records in this project'],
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

// ---- Workflow ---------------------------------------------------------------
// The run as a sequence of steps, each with a status: done, next (where work waits), open
// (optional, available) or waiting (needs an earlier step). Counts come from the loaded records.

const lastOf = (record, name) => record.annotations.filter(a => a.data.stage === name).at(-1)?.data;
const percent = (part, whole) => whole ? Math.round(100 * part / whole) : 0;
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function pipeline() {
  if (!current) return [];
  const full = stage() === 'full_text';
  const unique = records.filter(r => !r.duplicate_of);
  const active = unique.filter(r => !r.filtered_out);
  const linked = records.length - unique.length;
  const prior = priorDeduplication();
  const hidden = unique.length - active.length;
  const imports = collectionImports.length;
  const filtersOn = keywordFilters.filter(f => f.active).length;
  const has = records.length > 0;
  const snapshot = current.snapshot;
  const steps = [
    {id: 'protocol', view: 'protocol', title: 'Research plan', status: 'done', number: 'v' + snapshot.version,
      detail: `${Object.keys(snapshot.criteria || {}).length} criteria · ${plural(snapshot.queries?.length || 0, 'query', 'queries')} · frozen`,
      about: 'Question, criteria and queries, frozen for this project.'},
    {id: 'collect', view: 'search', title: 'Add papers',
      status: has ? 'done' : 'next', number: records.length, unit: 'records',
      detail: has ? plural(imports, 'import', 'imports') + ' with provenance' : 'Search OpenAlex or import a JSON file',
      about: 'Search a source or import an export. Every source record is kept.'},
    {id: 'dedupe', view: 'duplicates', title: 'Deduplicate', status: linked || prior.length ? 'done' : has ? 'open' : 'waiting',
      number: linked + prior.reduce((sum, p) => sum + p.removed, 0), unit: prior.length ? 'removed' : 'linked',
      detail: !has ? 'After records arrive' : prior.length ? `${prior.reduce((sum, p) => sum + p.removed, 0)} before import · ${linked} linked here · ${unique.length} unique records` : `${unique.length} unique records`,
      about: 'Link exact duplicates. Originals and their decisions stay.'},
    {id: 'filter', view: 'filters', title: 'Keyword filters', status: has ? 'open' : 'waiting', number: hidden, unit: 'hidden',
      detail: filtersOn ? plural(filtersOn, 'active filter', 'active filters') : 'Optional · no filter active',
      about: 'Optionally narrow the queue. Hidden records can return at any time.'},
  ];
  if (full) {
    const decided = active.filter(r => ['retain', 'context', 'exclude'].includes(eligibilityOf(r)?.data.decision)).length;
    const retained = active.filter(r => eligibilityOf(r)?.data.decision === 'retain');
    const coded = retained.filter(isCoded).length;
    const recheck = active.filter(toRecheck).length;
    steps.push(
      {id: 'screen', view: 'screen', reviewStep: 'eligibility', title: 'Full-text eligibility', progress: [decided, active.length], recheck,
        status: !active.length ? 'waiting' : decided < active.length || recheck ? 'next' : 'done',
        number: decided < active.length ? active.length - decided : recheck, unit: decided < active.length ? 'to decide' : 'to re-check',
        detail: `${decided} of ${active.length} decided · ${retained.length} retained` + (recheck ? ` · ${recheck} to re-check` : ''),
        about: 'Read each paper and decide whether it stays for coding.'},
      {id: 'coding', view: 'screen', reviewStep: 'coding', title: 'Detailed coding', progress: [coded, retained.length],
        status: !retained.length ? 'waiting' : coded < retained.length ? 'next' : 'done', number: retained.length - coded, unit: 'to code',
        detail: retained.length ? `${coded} of ${retained.length} retained papers coded` : 'After papers are retained',
        about: 'Extract the evidence from each retained paper.'});
  } else {
    const reviewed = active.filter(r => lastOf(r, stage() || 'title_abstract') || (!stage() && r.annotations.length)).length;
    steps.push({id: 'screen', view: 'screen', reviewStep: 'eligibility', title: stage() === 'title_abstract' || !stage() ? 'Screen titles & abstracts' : 'Screen', progress: [reviewed, active.length],
      status: !active.length ? 'waiting' : reviewed < active.length ? 'next' : 'done', number: active.length - reviewed, unit: 'to screen',
      detail: `${reviewed} of ${active.length} screened`,
      about: 'Decide on each record. Every revision keeps the earlier ones.'});
  }
  const decided = steps.find(s => s.id === 'screen').progress[0];
  steps.push({id: 'report', title: 'Report & export', status: decided ? 'open' : 'waiting', number: decided, unit: 'decided',
    detail: 'JSON export with records, decisions and provenance', about: 'Download the complete audit trail of this project.'});
  steps.forEach((step, i) => { step.index = i + 1; });
  return steps;
}

function openStep(step) {
  if (step.id === 'report') { location.assign(`/api/runs/${current.id}/export`); return; }
  if (step.unit === 'to re-check') {
    if (section === 'screen' && !mayLeave()) return;
    dirty = false;
    reviewStep = 'eligibility';
    selected = null;
    view('screen');
    setQueueFilters('', 'recheck');
    filterQueue();
    return;
  }
  if (step.reviewStep && stage() === 'full_text' && step.reviewStep !== reviewStep) {
    if (section !== 'screen') { if (!mayLeave()) return; reviewStep = step.reviewStep; $('#statusFilter').value = 'all'; selected = null; view('screen'); }
    else switchReviewStep(step.reviewStep);
    syncNav();
    return;
  }
  view(step.view);
}

const STATUS_LABELS = {done: 'Done', next: 'Up next', open: 'Available', waiting: 'Waiting'};

function renderFlow() {
  const steps = pipeline();
  $('#screenNavLabel').textContent = 'Review';
  for (const step of steps) {
    const el = $(`nav [data-flow=${step.id}]`);
    if (!el) continue;
    el.dataset.status = step.status;
    const count = el.querySelector('.step-count');
    if (count) count.textContent = ['screen', 'coding'].includes(step.id) && step.progress[1] ? `${step.progress[0]}/${step.progress[1]}` : step.number || '';
  }
  document.querySelectorAll('nav [data-flow]').forEach(el => {
    el.title = translateText(STATUS_LABELS[el.dataset.status] || '');
  });
  const next = steps.find(s => s.status === 'next');
  if (!current) {
    $('#nextStep').innerHTML = `<div><span class="eyebrow">GET STARTED</span><h2>Set up your first review</h2><p>A project freezes your question, criteria and queries. Then collect records and screen them, step by step.</p></div><button type="button" id="nextAction">＋ Create a project</button>`;
    $('#nextAction').onclick = () => openRun();
    $('#flow').innerHTML = ['Protocol', 'Collect records', 'Deduplicate', 'Keyword filters', 'Screen titles & abstracts', 'Report & export']
      .map((title, i) => `<li class="flow-step" data-status="waiting"><span class="flow-num">${i + 1}</span><h3>${title}</h3></li>`).join('');
    ['#funnel', '#decisionBreakdown', '#reviewerActivity'].forEach(id => { $(id).innerHTML = '<p class="muted">No project yet.</p>'; });
    return;
  }
  $('#nextStep').innerHTML = next
    ? `<div><span class="eyebrow">UP NEXT · STEP ${next.index}</span><h2>${next.id === 'collect' ? 'Add your first papers' : 'Continue your review'}</h2><p class="next-stage">${esc(next.title)}</p><p>${next.id === 'collect' ? 'This project has no records yet. Search OpenAlex or import a file to begin.' : next.unit === 'to re-check' ? `${plural(next.number, 'paper has', 'papers have')} an AI note that disagrees with your decision.` : `${plural(next.number, 'record awaits', 'records await')} a decision.`}</p>${next.progress ? progressBar(...next.progress) : ''}</div><button type="button" id="nextAction">${next.id === 'collect' ? 'Add records' : next.unit === 'to re-check' ? 'Open the re-check queue' : 'Continue reviewing'} →</button>`
    : `<div><span class="eyebrow">ALL STEPS COMPLETE</span><h2>Every record in this stage has a decision</h2><p>Export the project, or revise the protocol as a new project to start the next stage.</p></div><a class="button" href="/api/runs/${current.id}/export">Export this project ↗</a>`;
  if (next) $('#nextAction').onclick = () => openStep(next);
  applyWidths();
  $('#flow').style.setProperty('--steps', steps.length);
  $('#flow').innerHTML = steps.map(step => `
    <li class="flow-step" data-status="${step.status}">
      <span class="flow-num">${step.status === 'done' ? '✓' : step.index}</span>
      <div class="flow-head"><h3>${esc(step.title)}</h3></div>
      <p class="flow-figure"><strong>${esc(step.number)}</strong> <span>${esc(step.unit || '')}</span></p>
      ${step.progress ? progressBar(...step.progress) : ''}
      <p class="flow-detail">${esc(step.detail)}</p>
      <button type="button" class="outline" data-open-step="${step.id}">${step.id === 'report' ? 'Export ↗' : step.status === 'next' ? 'Continue' : 'Open'}</button>
    </li>`).join('');
  document.querySelectorAll('[data-open-step]').forEach(button => {
    button.onclick = () => openStep(steps.find(s => s.id === button.dataset.openStep));
  });
  renderFunnel();
  renderBreakdown();
  renderReviewers();
  applyWidths();
}

// The content security policy forbids inline style attributes, so bar widths go through the CSSOM.
function applyWidths() {
  document.querySelectorAll('[data-width]').forEach(el => { el.style.width = el.dataset.width + '%'; });
}

function progressBar(done, total) {
  return `<div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="${total}" aria-valuenow="${done}" aria-label="${percent(done, total)}%"><span data-width="${percent(done, total)}"></span></div>`;
}

function bars(rows, total) {
  return rows.length ? `<div class="bars">${rows.map(([label, n, kind = '']) => `
    <div class="bar-row"><span class="bar-label">${esc(label)}</span><span class="bar-track"><span class="bar ${esc(kind)}" data-width="${Math.max(percent(n, total), n ? 2 : 0)}"></span></span><strong>${n}</strong></div>`).join('')}</div>` : '<p class="muted">Nothing yet.</p>';
}

// Deduplication documented for imports, done before the records reached this run.
function priorDeduplication() {
  return collectionImports.map(i => i.prior_deduplication && {...i.prior_deduplication, source: i.source, received: i.received}).filter(Boolean);
}

function renderFunnel() {
  const unique = records.filter(r => !r.duplicate_of);
  const active = unique.filter(r => !r.filtered_out);
  const prior = priorDeduplication();
  const before = prior.reduce((sum, p) => sum + p.before, 0);
  const rows = [...(prior.length ? [['Found before import', before], ['Unique before import', prior.reduce((sum, p) => sum + p.after, 0)]] : []), ['Imported', records.length], ...(unique.length < records.length ? [['After deduplication', unique.length]] : []), ['In the review queue', active.length, 'flowbar']];
  if (stage() === 'full_text') {
    const retained = active.filter(r => eligibilityOf(r)?.data.decision === 'retain');
    rows.push(['Eligibility decided', active.filter(r => ['retain', 'context', 'exclude'].includes(eligibilityOf(r)?.data.decision)).length, 'flowbar'],
      ['Retained for coding', retained.length, 'retain'], ['Coded', retained.filter(isCoded).length, 'retain']);
  } else {
    const screened = active.filter(r => lastOf(r, stage() || 'title_abstract'));
    rows.push(['Screened', screened.length, 'flowbar'], ['Advancing', screened.filter(r => ['avancar', 'incerto'].includes(lastOf(r, stage() || 'title_abstract').decision)).length, 'retain']);
  }
  $('#funnel').innerHTML = records.length ? bars(rows, Math.max(records.length, before)) : '<p class="muted">Collect records to see how they flow through the review.</p>';
}

function renderBreakdown() {
  const active = records.filter(r => !r.duplicate_of && !r.filtered_out);
  const codes = current.snapshot.method_snapshot.exclusion_codes || {};
  const tally = values => Object.entries(values.reduce((all, v) => { if (v) all[v] = (all[v] || 0) + 1; return all; }, {})).sort((a, b) => b[1] - a[1]);
  let decisions; let reasons;
  if (stage() === 'full_text') {
    const latestEligibility = active.map(r => eligibilityOf(r)?.data).filter(Boolean);
    decisions = tally(latestEligibility.map(d => d.decision)).map(([d, n]) => [eligibilityLabels[d] || d, n, d]);
    reasons = tally(latestEligibility.filter(d => d.decision === 'exclude').map(d => d.exclusion_code));
  } else {
    const latestDecisions = active.map(r => lastOf(r, stage() || 'title_abstract')).filter(Boolean);
    decisions = tally(latestDecisions.map(d => d.decision)).map(([d, n]) => [d, n, d]);
    reasons = tally(latestDecisions.filter(d => d.decision === 'excluir').map(d => d.exclusion_code));
  }
  const total = decisions.reduce((sum, [, n]) => sum + n, 0);
  $('#decisionBreakdown').innerHTML = bars(decisions, total) +
    (reasons.length ? `<h4>Exclusion reasons</h4>${bars(reasons.map(([code, n]) => [`${code} · ${codes[code] || ''}`, n, 'exclude']), total)}` : '');
}

function renderReviewers() {
  const people = {};
  for (const r of records) {
    for (const item of [...r.annotations, ...(r.eligibility || [])]) {
      const name = item.data.reviewer || 'Unknown';
      const person = people[name] ||= {name, agent: false, count: 0, last: ''};
      person.count += 1;
      person.agent ||= item.data.actor_type === 'agent';
      if (item.created > person.last) person.last = item.created;
    }
  }
  const list = Object.values(people).sort((a, b) => b.count - a.count);
  $('#reviewerActivity').innerHTML = list.length ? `<table class="table"><thead><tr><th>Reviewer</th><th>Decisions</th><th>Last decision</th></tr></thead><tbody>${list.map(p => `
    <tr><td><span data-no-translate>${esc(p.name)}</span>${p.agent ? ' <span class="tag">Agent</span>' : ''}</td><td>${p.count}</td><td>${esc(p.last.slice(0, 10))}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">No decisions yet.</p>';
}

function recordTags(record) {
  const tags = [];
  if (stage() === 'full_text' ? !record.documents.length : record.documents.length) tags.push(`<span class="tag">${record.documents.length ? 'Full text' : 'No full text'}</span>`);
  if (record.filtered_out) tags.push('<span class="tag excluir">Filtered out</span>');
  else if (record.filters.some(f => f.outcome === 'unverifiable')) tags.push('<span class="tag incerto">Unverifiable</span>');
  if (eligibilityMode() && toRecheck(record)) tags.push(`<span class="tag ai">AI: ${esc(eligibilityLabels[suggestionOf(record).data.decision])}</span>`);
  const decision = latest(record)?.data.decision;
  const previous = record.annotations.at(-1)?.data;
  if (stage() && !decision && previous) {
    tags.push(`<span class="tag ${esc(previous.decision)}">${esc(stageLabel(previous.stage))} · ${esc(previous.decision)}</span>`);
  }
  tags.push(`<span class="tag ${esc(decision || '')}">${esc((eligibilityMode() ? eligibilityLabels[decision] : decision) || (stage() ? 'Pending' : 'Unreviewed'))}</span>`);
  return tags.join('');
}

function visibleRecords() {
  const query = $('#filter').value.toLowerCase();
  const filter = $('#statusFilter').value;
  if (filter === 'filtered') return records.filter(r => !r.duplicate_of && r.filtered_out && r.data.title.toLowerCase().includes(query) &&
    (stage() !== 'full_text' || reviewStep !== 'coding' || eligibilityOf(r)?.data.decision === 'retain'));
  return activeRecords().filter(r => r.data.title.toLowerCase().includes(query) && matchesFilter(r, filter));
}

function renderList() {
  renderNavigation();
  const sources = r => r.sources.map(s => s.source).filter((s, i, all) => all.indexOf(s) === i).join(', ');
  const several = collectionImports.length > 1;
  $('#recordList').innerHTML = visibleRecords().map(r => `
    <button class="record ${r.id === selected ? 'selected' : ''}" data-record="${r.id}">
      <strong>${esc(r.data.title)}</strong>
      <small>${esc(r.data.year || 'Year unknown')}${several ? ' · ' + esc(sources(r)) : ''}</small>
      ${recordTags(r)}
    </button>`).join('') || '<div class="empty">No matching records.</div>';
  document.querySelectorAll('[data-record]').forEach(button => {
    button.onclick = () => select(button.dataset.record);
  });
}

function select(id) {
  if (saving) return;
  if (id !== selected && !mayLeave()) return;
  if (id === selected && dirty) return;
  dirty = false;
  selected = id;
  if (phoneLayout()) toggleSidebar(true);
  renderList();
  renderPaper();
  document.querySelector(`[data-record="${id}"]`)?.scrollIntoView({block: 'nearest'});
  if (document.body.classList.contains('review-focus') || phoneLayout()) $('#paper').scrollIntoView({block: 'start'});
  syncURL(true);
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
  const pdfs = record.documents.filter(doc => doc.media_type === 'application/pdf');
  const reader = pdfs.length && stage() === 'full_text'
    ? `<section id="documentReader" aria-label="Full paper reader">
        <label class="reader-document-label ${pdfs.length === 1 ? 'single-document' : ''}">Reading document<select id="readerDocument">${pdfs.map(doc => `<option value="${doc.id}" data-no-translate>${esc(doc.filename)}</option>`).join('')}</select></label>
        <div id="readerBody">${readerMarkup(pdfs[0])}</div>
      </section>` : '';
  return `<h3>Full text</h3>${record.documents.length ? `<details class="document-links"><summary>Attached files (${record.documents.length})</summary>${documents}</details>` : documents}${reader}${earlier.length ? `<p class="muted">Earlier stages: ${esc(earlier.join(' · '))}</p>` : ''}`;
}

function readerMarkup(pdf) {
  return `<div class="reader-controls">
    <div class="reader-tabs"><button type="button" id="textView" class="outline" aria-pressed="true">Readable text</button><button type="button" id="pdfView" class="outline" aria-pressed="false">Original PDF</button></div>
    <div class="text-sizing"><button type="button" id="smallerText" class="outline" aria-label="Smaller text">A−</button><button type="button" id="largerText" class="outline" aria-label="Larger text">A+</button></div>
  </div>
  <div id="readableText" class="readable-text" data-size="${readerFontSize}" aria-live="polite"><p class="muted">Preparing readable text…</p></div>
  <div id="originalPDF" class="pdf-reader hidden"><p><a href="/api/runs/${current.id}/documents/${pdf.id}" target="_blank" rel="noopener">Open PDF in a new tab</a></p><iframe title="Full-text PDF" data-src="/api/runs/${current.id}/documents/${pdf.id}"></iframe></div>`;
}

function bindReader(record) {
  const selector = $('#readerDocument');
  if (!selector) return;
  selector.onchange = () => {
    const pdf = record.documents.find(doc => doc.id === selector.value);
    $('#readerBody').innerHTML = readerMarkup(pdf);
    bindReader(record);
  };
  const pdf = record.documents.find(doc => doc.id === selector.value);
  const target = $('#readableText');
  const original = $('#originalPDF');
  const textButton = $('#textView');
  const pdfButton = $('#pdfView');
  const show = text => {
    target.classList.toggle('hidden', !text);
    original.classList.toggle('hidden', text);
    textButton.setAttribute('aria-pressed', String(text));
    pdfButton.setAttribute('aria-pressed', String(!text));
    $('.text-sizing').classList.toggle('hidden', !text);
    if (!text) { const frame = original.querySelector('iframe'); if (!frame.src) frame.src = frame.dataset.src; }
  };
  textButton.onclick = () => { readerView = 'text'; show(true); };
  pdfButton.onclick = () => { readerView = 'pdf'; show(false); };
  // Desktops open the original PDF, phones the reflowed text, until the reviewer picks a view.
  show((readerView || (phoneLayout() ? 'text' : 'pdf')) === 'text');
  const resize = delta => {
    readerFontSize = Math.max(16, Math.min(26, readerFontSize + delta));
    target.dataset.size = readerFontSize;
  };
  $('#smallerText').onclick = () => resize(-2);
  $('#largerText').onclick = () => resize(2);
  const key = current.id + '/' + pdf.id;
  if (!readerCache.has(key)) {
    const request = api(`runs/${current.id}/documents/${pdf.id}/text`).catch(error => { readerCache.delete(key); throw error; });
    readerCache.set(key, request);
    if (readerCache.size > 8) readerCache.delete(readerCache.keys().next().value);
  }
  readerCache.get(key).then(result => {
    if (!target.isConnected) return;
    if (result.status === 'no_text') {
      target.innerHTML = '<p>No readable text was found. This may be a scanned PDF; use the original PDF.</p>';
      return;
    }
    target.innerHTML = `<p class="reader-note">Extracted text can change reading order. Check quotations, figures and tables in the original PDF.</p>` +
      result.pages.map(page => `<section class="text-page"><h4><span>Page</span> ${Number(page.number)}</h4><div data-no-translate>${page.text.split(/\n\s*\n/).map(block => `<p>${esc(block.replace(/\n/g, ' '))}</p>`).join('')}</div></section>`).join('');
  }).catch(error => {
    if (target.isConnected) target.innerHTML = `<p>${esc(error.message)}</p><p>Use the Original PDF tab or the file link above.</p>`;
  });
}

function filterOutcome(result) {
  if (result.outcome === 'kept') return `kept · mentions ${result.mentions.join(', ')}`;
  if (result.outcome === 'unverifiable') return `unverifiable · no term found, ${result.missing.join(', ')} missing`;
  return result.mentions.length ? `filtered out · mentions ${result.mentions.join(', ')}` : 'filtered out · no term found';
}

function filterSection(record) {
  if (!record.filtered_out && !record.filters.some(f => f.outcome === 'unverifiable')) return '';
  return `<p class="muted filter-results">Keyword filters: ${record.filters.map(f => `<span>${esc(f.name)}: ${esc(filterOutcome(f))}</span>`).join(' · ')}</p>`;
}

function eligibilityForm(record, method, data) {
  const codes = Object.entries(method.exclusion_codes);
  return `<form id="annotationForm" class="eligibility-form">
    <h3>Decision</h3>
    ${suggestionPanel(record)}
    <details><summary>Review criteria</summary><pre>${esc(JSON.stringify(current.snapshot.criteria, null, 2))}</pre></details>
    <input type="hidden" name="decision" value="${esc(data.decision || '')}">
    <div class="eligibility-choices">${availableEligibility().map(([value, label]) => `<button type="button" class="outline" data-eligibility="${value}" aria-pressed="${data.decision === value}"><kbd>${({retain: 'R', exclude: 'E', uncertain: 'U', context: 'C'})[value]}</kbd> <span>${label}</span></button>`).join('')}</div>
    ${articleTagsForm(data)}
    <div id="exclusionFields" class="${data.decision === 'exclude' ? '' : 'hidden'}">
      <label>Exclusion reason<select name="exclusion_code"><option value="">Select if excluding</option>${codes.map(([code,label], i) => `<option value="${esc(code)}" ${code === data.exclusion_code ? 'selected' : ''}>${i + 1} · ${esc(code)} · ${esc(label)}</option>`).join('')}</select></label>
      <label>Supporting quote<textarea name="quote" rows="2">${esc(data.quote || '')}</textarea></label>
      <label>Page / section<input name="location" value="${esc(data.location || '')}"></label>
      <p class="muted">Give a reason and a supporting quote or page / section reference. Missing information is not an exclusion reason.</p>
    </div>
    <label>Reason / notes<textarea name="rationale" rows="3" placeholder="Explain an exclusion or leave a note for coding…">${esc(data.rationale || '')}</textarea></label>
    <details><summary>Reviewer</summary><label>Reviewer<input name="reviewer" required value="${esc(data.actor_type === 'agent' ? 'Local reviewer' : (data.reviewer || 'Local reviewer'))}"></label></details>
    <details class="shortcut-help"><summary>Keyboard shortcuts</summary><p><kbd>R</kbd> Retain · <kbd>E</kbd> Exclude · <kbd>U</kbd> Unsure<br><kbd>1–9</kbd> Exclusion reason · <kbd>J</kbd>/<kbd>K</kbd> Next / previous<br><kbd>Ctrl+Enter</kbd> Save & next · <kbd>F</kbd> Focus mode</p><p class="muted">Letter shortcuts work outside text fields. Click outside the PDF to use review shortcuts.</p></details>
    <div class="save"><span id="draftStatus" class="muted" role="status">Choose a decision, then save</span><div class="review-actions"><button class="outline">Save decision</button><button name="advance" value="next">Save & next</button></div></div>
  </form>`;
}

function suggestionPanel(record) {
  const suggestion = suggestionOf(record);
  if (!suggestion) return '';
  const data = suggestion.data;
  const codes = current.snapshot.method_snapshot.exclusion_codes;
  const human = eligibilityOf(record);
  const state = toRecheck(record) ? 'disagrees' : human && human.data.decision === data.decision ? 'agrees' : human && human.created > suggestion.created ? 'reviewed' : 'open';
  const where = data.page ? `p. ${Number(data.page)}` : data.location || '';
  return `<aside class="ai-note" data-state="${state}" aria-label="AI suggestion">
    <div class="ai-head"><span class="eyebrow">AI NOTE · ${esc(data.reviewer)}</span><span class="tag ai">${{disagrees: 'Disagrees with your decision', agrees: 'Agrees with your decision', reviewed: 'Re-checked', open: 'Suggestion'}[state]}</span></div>
    <p class="ai-decision"><strong>${esc(eligibilityLabels[data.decision])}</strong>${data.exclusion_code ? ` · <span>${esc(data.exclusion_code)} · ${esc(codes[data.exclusion_code] || '')}</span>` : ''}${data.confidence ? ` · <span>${esc(data.confidence)} confidence</span>` : ''}</p>
    <p data-no-translate>${esc(data.rationale)}</p>
    ${data.quote ? `<blockquote data-no-translate>${esc(data.quote)}</blockquote><p class="muted">${esc(where)}</p>` : ''}
  </aside>`;
}

function chooseEligibility(decision) {
  const form = $('#annotationForm');
  if (!eligibilityMode() || !form || saving) return;
  mobilePane(true, true);
  form.elements.decision.value = decision;
  form.dispatchEvent(new Event('input', {bubbles: true}));
}

// Detailed coding follows full-text eligibility, which already settled exclusion and the period.
const CODING_SKIPS = ['period'];
function codingMode() { return stage() === 'full_text' && reviewStep === 'coding'; }
function formFields(method) { return codingMode() ? method.fields.filter(f => !CODING_SKIPS.includes(f)) : method.fields; }

// The article taxonomy replaces the screening sheet in detailed coding once the run has one.
const MISSING_VALUES = {not_reported: 'Not reported', unclear: 'Unclear'};
function activeTaxonomy() { return taxonomies.at(-1); }
function isCoded(record) { return !!(record.codings?.length || lastOf(record, 'full_text')); }

function taxonomyForm(record, taxonomy, data) {
  const answers = data.taxonomy_id ? data.values || {} : {};
  const basis = data.basis || (record.documents.length ? 'full_text' : 'abstract');
  const chip = (type, name, value, label, checked) =>
    `<label class="chip"><input type="${type}" name="${name}" value="${esc(value)}" ${checked ? 'checked' : ''}><span>${esc(label)}</span></label>`;
  const field = f => {
    const answer = answers[f.id] || {};
    const chosen = f.type === 'multi' ? answer.values || [] : [answer.value];
    const input = f.type === 'text'
      ? `<input name="tax_text_${esc(f.id)}" value="${esc(answer.text || '')}" aria-label="${esc(f.label)}">`
      : `<div class="chips">${[...f.values, ...Object.entries(MISSING_VALUES)].map(([value, label]) =>
        chip(f.type === 'multi' ? 'checkbox' : 'radio', `tax_${f.id}`, value, label, chosen.includes(value))).join('')}</div>`;
    const evidence = answer.quote || answer.location;
    return `<fieldset class="tax-field"><legend data-no-translate>${esc(f.label)}</legend>${f.help ? `<small class="muted" data-no-translate>${esc(f.help)}</small>` : ''}${input}
      <details class="tax-evidence" ${evidence ? 'open' : ''}><summary>Evidence</summary>
        <textarea name="tax_quote_${esc(f.id)}" rows="2" placeholder="Quote, in the original wording">${esc(answer.quote || '')}</textarea>
        <input name="tax_location_${esc(f.id)}" value="${esc(answer.location || '')}" placeholder="Page / section"></details></fieldset>`;
  };
  return `
    <form id="annotationForm" data-kind="taxonomy" class="taxonomy-form">
      <h3>Article taxonomy <small class="muted" data-no-translate>v${esc(taxonomy.definition.version)}</small></h3>
      <fieldset class="tax-field"><legend>Coded from</legend><div class="chips">
        ${chip('radio', 'basis', 'full_text', 'Full text', basis === 'full_text')}${chip('radio', 'basis', 'abstract', 'Abstract only', basis === 'abstract')}</div></fieldset>
      ${taxonomy.definition.fields.map(field).join('')}
      <label>Notes<textarea name="summary" rows="2">${esc(data.summary || '')}</textarea></label>
      <details><summary>Reviewer</summary><label>Reviewer<input name="reviewer" required value="${esc(data.actor_type === 'agent' ? 'Local reviewer' : (data.reviewer || 'Local reviewer'))}"></label></details>
      <div class="save"><span id="draftStatus" class="muted" role="status">Saved locally, with history</span><div class="review-actions"><button class="outline">Save coding</button><button name="advance" value="next">Save & next</button></div></div>
    </form>`;
}

function codingPayload(form, record, taxonomy) {
  const values = {};
  for (const f of taxonomy.definition.fields) {
    const checked = [...form.querySelectorAll(`input[name="tax_${CSS.escape(f.id)}"]:checked`)].map(input => input.value);
    const typed = form.elements[`tax_text_${f.id}`]?.value.trim();
    const answer = f.type === 'text' ? (typed ? {text: typed} : null) : !checked.length ? null : f.type === 'multi' ? {values: checked} : {value: checked[0]};
    if (!answer) continue;
    const quote = form.elements[`tax_quote_${f.id}`].value.trim();
    const location = form.elements[`tax_location_${f.id}`].value.trim();
    values[f.id] = {...answer, ...(quote && {quote}), ...(location && {location})};
  }
  if (!Object.keys(values).length) throw Error(translateText('Answer at least one taxonomy field.'));
  return {
    taxonomy_id: taxonomy.id, values, basis: form.elements.basis.value, summary: form.elements.summary.value.trim(),
    reviewer: form.elements.reviewer.value, actor_type: 'human', expected_previous: record.codings?.at(-1)?.id || null,
  };
}

function assessmentForm(record, method, data) {
  const coding = codingMode();
  const decisions = coding ? method.decisions.filter(d => d !== 'excluir') : method.decisions;
  const defaultDecision = decisions.includes(data.decision) ? data.decision : decisions.includes('incerto') ? 'incerto' : decisions[0];
  const exclusionOptions = Object.entries(method.exclusion_codes)
    .map(([code, label]) => `<option value="${esc(code)}" ${code === data.exclusion_code ? 'selected' : ''}>${esc(code)} · ${esc(label)}</option>`)
    .join('');
  return `
    <form id="annotationForm">
      <h3>Your assessment</h3>
      <details><summary>Method guidance & project criteria</summary><p>${esc(method.guidance)}</p><pre>${esc(JSON.stringify(current.snapshot.criteria, null, 2))}</pre></details>
      ${articleTagsForm(data)}
      <div class="checks">${formFields(method).map(f => `<label>${esc(f)}<select name="check_${esc(f)}">${options(['uncertain', 'meets', 'fails'], data.checks?.[f] || 'uncertain')}</select></label>`).join('')}</div>
      <div class="formgrid">
        <label>Decision<select name="decision">${options(decisions, defaultDecision)}</select></label>
        <input type="hidden" name="stage" value="${esc(stage() || method.stages[0])}">
        ${coding ? '' : `<label class="assessment-exclusion">Exclusion reason<select name="exclusion_code"><option value="">Select if excluding</option>${exclusionOptions}</select></label>`}
      </div>
      <label>Rationale<textarea name="rationale" required rows="2">${esc(data.rationale || '')}</textarea></label>
      <label class="${coding ? '' : 'assessment-exclusion'}">Evidence quote<textarea name="quote" rows="2" placeholder="${coding ? 'Optional; preserve the original wording' : 'Required for exclusion; preserve the original wording'}">${esc(data.quote || '')}</textarea></label>
      <label class="${coding ? '' : 'assessment-exclusion'}">Page / section<input name="location" value="${esc(data.location || '')}"></label>
      <details><summary>Reviewer & notes</summary><label>Reviewer<input name="reviewer" required value="${esc(data.actor_type === 'agent' ? 'Local reviewer' : (data.reviewer || 'Local reviewer'))}"></label><label>Notes<textarea name="notes" rows="2">${esc(data.notes || '')}</textarea></label></details>
      <div class="save"><span id="draftStatus" class="muted" role="status">Saved locally, with history</span><div class="review-actions"><button class="outline">Save assessment</button><button name="advance" value="next">Save & next</button></div></div>
    </form>`;
}

function renderPaper() {
  mobileScroll = {};
  mobilePane(false);
  const record = records.find(r => r.id === selected);
  if (!record) {
    $('#paper').innerHTML = stage() === 'full_text' && reviewStep === 'coding' ? '<div class="empty">No retained papers match this queue. Complete full-text eligibility first.</div>' : '<div class="empty">No matching records.</div>';
    return;
  }
  const method = current.snapshot.method_snapshot;
  const isEligibility = eligibilityMode();
  const previous = isEligibility ? eligibilityOf(record) : record.annotations.at(-1);
  const data = latest(record)?.data || {};
  const link = sourceLink(record.data);
  $('#paper').innerHTML = `
    <div class="paper-layout"><section class="reading-pane" aria-label="Paper content">
    <h2 class="paper-title"><span data-no-translate>${esc(record.data.title)}</span>${link ? ` <a class="source-link" href="${esc(link)}" target="_blank" rel="noopener" aria-label="Open the paper source">↗</a>` : ''}</h2>
    <details class="paper-details" ${stage() === 'full_text' ? '' : 'open'}><summary>Paper details</summary><div class="metadata">${esc(record.data.authors || 'Authors not supplied')}<br>${record.data.doi && link ? `<a href="${esc(link)}" target="_blank" rel="noopener" data-no-translate>${esc(record.data.doi)}</a>` : esc(record.data.doi || 'No DOI supplied')}</div></details>
    <details class="abstract-section" ${stage() === 'full_text' && record.documents.some(d => d.media_type === 'application/pdf') ? '' : 'open'}><summary>Abstract</summary>
    <div class="abstract">${esc(record.data.abstract || 'Abstract unavailable. Missing information should be marked uncertain.')}</div></details>
    ${fullTextSection(record)}
    ${filterSection(record)}
    </section><section class="assessment-pane" aria-label="Assessment"><p class="mobile-paper-title" data-no-translate>${esc(record.data.title)}</p>
    ${isEligibility ? eligibilityForm(record, method, data) : codingMode() && activeTaxonomy() ? taxonomyForm(record, activeTaxonomy(), data) : assessmentForm(record, method, data)}
    <details class="audit-panel"><summary>History & provenance</summary>
    ${record.codings?.length ? `<details><summary>Coding history (${record.codings.length})</summary>${record.codings.slice().reverse().map(c => `<p><strong>${esc(c.data.reviewer)}</strong> (${esc(c.data.actor_type)}) · ${esc(c.created)}</p><pre>${esc(JSON.stringify(c.data.values, null, 2))}</pre>`).join('')}</details>` : ''}
    <details><summary>Eligibility history (${record.eligibility?.length || 0})</summary>${(record.eligibility || []).slice().reverse().map(a => `<p><strong>${esc(eligibilityLabels[a.data.decision])}</strong> · ${esc(a.data.reviewer)} · ${esc(a.created)}</p><pre>${esc(JSON.stringify(a.data, null, 2))}</pre>`).join('') || '<p>No decisions yet.</p>'}</details>
    <details><summary>Decision history (${record.annotations.length})</summary>${record.annotations.slice().reverse().map(a => `
      <p><strong>${esc(a.data.decision)}</strong> · ${esc(a.data.reviewer)} (${esc(a.data.actor_type)}) · ${esc(a.created)}</p>
      <pre>${esc(JSON.stringify(a.data, null, 2))}</pre>`).join('') || '<p>No decisions yet.</p>'}</details>
    <details><summary>Source provenance (${record.sources.length})</summary><pre>${esc(JSON.stringify(record.sources, null, 2))}</pre></details></details></section></div>`;

  bindReader(record);
  const syncExclusion = () => document.querySelectorAll('.assessment-exclusion').forEach(el => {
    el.hidden = $('#annotationForm').elements.decision?.value !== 'excluir';
  });
  syncExclusion();
  $('#annotationForm').oninput = () => {
    dirty = true;
    syncExclusion();
    $('#draftStatus').textContent = 'Unsaved assessment';
    if (isEligibility) {
      const decision = $('#annotationForm').elements.decision.value;
      $('#exclusionFields').classList.toggle('hidden', decision !== 'exclude');
      document.querySelectorAll('[data-eligibility]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.eligibility === decision)));
    }
  };
  document.querySelectorAll('[data-eligibility]').forEach(b => { b.onclick = () => chooseEligibility(b.dataset.eligibility); });
  // Not reported / unclear exclude the field's other values, and the reverse.
  $('#annotationForm').onchange = event => {
    const box = event.target;
    if (box.type !== 'checkbox' || !box.name.startsWith('tax_') || !box.checked) return;
    const missing = box.value in MISSING_VALUES;
    box.form.querySelectorAll(`input[name="${CSS.escape(box.name)}"]:checked`).forEach(other => {
      if (other !== box && (missing || other.value in MISSING_VALUES)) other.checked = false;
    });
  };
  $('#annotationForm').onsubmit = safe(async event => {
    event.preventDefault();
    if (saving) return;
    const advance = event.submitter?.name === 'advance';
    const queue = visibleRecords();
    const next = nextUnreviewed(selected) || queue[queue.findIndex(r => r.id === selected) + 1]?.id;
    const annotation = Object.fromEntries(new FormData(event.target));
    if (isEligibility) {
      if (!annotation.decision) throw Error(translateText('Choose a decision before saving.'));
      if (annotation.decision === 'exclude' && !annotation.rationale.trim()) throw Error(translateText('Explain why this paper should be excluded.'));
      if (!annotation.rationale.trim()) annotation.rationale = translateText(annotation.decision === 'retain' ? 'Retained for detailed coding after full-text review.' : annotation.decision === 'context' ? 'Kept as supporting context, separate from empirical coding.' : 'Full-text eligibility remains uncertain; revisit this paper.');
      if (annotation.decision !== 'exclude') { annotation.exclusion_code = ''; annotation.quote = ''; annotation.location = ''; }
    } else {
      annotation.checks = {};
      annotation.expected_eligibility = eligibilityOf(record)?.id || null;
    }
    for (const field of isEligibility ? [] : formFields(method)) {
      annotation.checks[field] = annotation['check_' + field];
      delete annotation['check_' + field];
    }
    // The server rejects the save if someone else decided in the meantime.
    annotation.expected_previous = previous?.id || null;
    annotation.actor_type = 'human';
    annotation.tags = [...event.target.querySelectorAll('input[name=tags]:checked')].map(input => input.value);
    const [endpoint, body] = event.target.dataset.kind === 'taxonomy'
      ? ['code', {record_id: record.id, coding: codingPayload(event.target, record, activeTaxonomy())}]
      : [isEligibility ? 'eligibility' : 'annotate', isEligibility ? {record_id: record.id, review: annotation} : {record_id: record.id, annotation}];
    saving = true;
    const controls = [...event.target.elements].map(el => [el, el.disabled]);
    controls.forEach(([el]) => { el.disabled = true; });
    renderNavigation();
    try {
      await api(`runs/${current.id}/${endpoint}`, body);
      dirty = false;
      if (advance && next) { selected = next; pushNext = true; }
      await refresh();
      if (advance && (document.body.classList.contains('review-focus') || phoneLayout())) $('#paper').scrollIntoView({block: 'start'});
      notice('Assessment saved. Previous decisions remain in the history.');
    } finally {
      saving = false;
      controls.forEach(([el, disabled]) => { el.disabled = disabled; });
      renderNavigation();
    }
  });
}

function renderDuplicates() {
  const title = id => records.find(r => r.id === id)?.data.title;
  const prior = priorDeduplication();
  $('#priorDedupe').innerHTML = prior.length ? `<div class="panel prior-dedupe"><h3>Deduplicated before import</h3>${prior.map(p => `
    <p><strong>${p.before} → ${p.after}</strong> · <span>${p.removed} duplicates removed</span> · <span data-no-translate>${esc(p.source)}</span> (${p.received} imported)</p>
    ${p.method ? `<p class="muted" data-no-translate>${esc(p.method)}</p>` : ''}`).join('')}</div>` : '';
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
  window.SearchUI?.render();
}

function showSearchParameters() {
  window.SearchUI?.selection();
}

window.openSearchStrategy = name => {
  view('search');
  if (section !== 'search') return;
  if (name) $('#searchQuery').value = name;
  showSearchParameters();
};

window.openCollectedRecord = id => {
  const original = records.find(r => r.id === id);
  const record = original?.duplicate_of ? records.find(r => r.id === original.duplicate_of) : original;
  if (!record || !mayLeave()) return;
  dirty = false;
  reviewStep = 'eligibility';
  setQueueFilters('', record.filtered_out ? 'filtered' : 'all');
  showView('screen');
  selected = record.id;
  pushNext = true;
  render();
  if (phoneLayout()) toggleSidebar(true);
};

// ---- Runs, import, deduplication and search ---------------------------------

function openRun(config = template, parent = null) {
  if (!mayLeave()) return;
  if (dirty) { dirty = false; renderPaper(); }
  revisionOf = parent;
  revisionHead = parent ? runs.filter(r => r.project_id === parent.project_id).sort((a,b) => b.position-a.position)[0].id : null;
  $('#runForm [name=name]').value = parent ? `${parent.project_name} · ${config.version} · ${stageLabel(config.active_stage || parent.snapshot.method_snapshot.stages[0])}` : '';
  $('#revisionContext').classList.toggle('hidden', !parent);
  $('#revisionContext').textContent = parent ? `${translateText('New version of')}: ${parent.project_name}. ${translateText('Earlier versions and decisions remain unchanged. New versions start with an empty review queue.')}` : '';
  $('#runForm [name=name]').closest('label').firstChild.textContent = parent ? 'Version label' : 'Project name';
  $('#methodSelect').value = config.method || 'scoping';
  window.ProtocolUI.open(config);
  $('#runDialog').showModal();
}

function requireRun() {
  if (!current) throw Error('Create a project first.');
}

$('#newRun').onclick = () => openRun();
$('#forkRun').onclick = () => {
  if (!current) return;
  const config = structuredClone(current.snapshot);
  delete config.method_snapshot;
  config.version += '-revision';
  openRun(config, current);
};
$('#closeDialog').onclick = () => { if (!creatingRun && window.ProtocolUI.mayClose()) $('#runDialog').close(); };
$('#runDialog').addEventListener('cancel', event => { if (creatingRun || !window.ProtocolUI.mayClose()) event.preventDefault(); });

$('#runForm').onsubmit = safe(async event => {
  event.preventDefault();
  if (creatingRun) return;
  creatingRun = true;
  $('#createRunButton').disabled = true;
  try {
    if (!window.ProtocolUI.confirmed()) return;
    const config = window.ProtocolUI.read();
    config.method = $('#methodSelect').value;
    current = await api('runs', {name: new FormData(event.target).get('name'), config, ...(revisionOf ? {project_id: revisionOf.project_id, parent_run_id: revisionOf.id, expected_previous: revisionHead} : {})});
    resetRunState();
    setQueueFilters('', 'all');
    $('#runDialog').close();
    section = 'overview';
    window.SearchUI.reset();
    pushNext = true;
    await refresh();
    view('overview');
    notice('Project created with a frozen parameter snapshot.');
  } catch (error) {
    $('#protocolError').textContent = translateText(error.message);
    throw error;
  } finally {
    creatingRun = false;
    $('#createRunButton').disabled = false;
  }
});

$('#projects').onchange = safe(async event => {
  if (!mayLeave()) { event.target.value = current.project_id; return; }
  dirty = false;
  rememberReview();
  const next = runs.filter(r => r.project_id === event.target.value).sort((a,b) => b.position-a.position)[0];
  resetRunState();
  setQueueFilters('', 'all');
  showView('overview');
  pushNext = true;
  await refresh(next.id);
  restoreReview();
  render();
});
async function switchRun(runId, keepSection = false) {
  if (!mayLeave()) { $('#runs').value = current.id; return; }
  dirty = false;
  rememberReview();
  current = runs.find(r => r.id === runId);
  resetRunState();
  // A stage switch keeps the reader where they are; a version pick opens the overview.
  showView(keepSection && ['screen', 'overview', 'explorer', 'results'].includes(section) ? section : 'overview');
  pushNext = true;
  await refresh();
  restoreReview();
  render();
}
$('#runs').onchange = safe(event => switchRun(event.target.value));
$('#stageSwitch').onclick = safe(async event => {
  const button = event.target.closest('button[data-stage]');
  if (!button || !current) return;
  const name = button.dataset.stage;
  if (runStage(current) === name) return;
  const target = latestRunForStage(name);
  if (target) return switchRun(target.id, true);
  // No version exists for this stage yet: open the version dialog with the stage preset.
  const config = structuredClone(current.snapshot);
  delete config.method_snapshot;
  config.active_stage = name;
  config.version += name === 'full_text' ? '-full-text' : '-screening';
  openRun(config, current);
});
// Labels set from script (optgroup labels, titles) follow the language toggle.
document.addEventListener('click', event => {
  if (event.target.closest('[data-language]')) setTimeout(renderRunPicker);
});

document.querySelectorAll('#appMenu button[data-view], #sectionNav button[data-view]').forEach(button => {
  button.onclick = () => {
    if (!current) { view(button.dataset.view || 'screen'); return; }
    const step = button.dataset.reviewStep;
    if (step) openStep(pipeline().find(s => s.reviewStep === step) || {view: 'screen'});
    else view(button.dataset.view);
  };
});
let lastQuery = '';
let lastStatus = 'all';
function filterQueue() {
  if (!visibleRecords().some(r => r.id === selected)) {
    if (!mayLeave()) {
      $('#filter').value = lastQuery;
      $('#statusFilter').value = lastStatus;
      return;
    }
    dirty = false;
    selected = visibleRecords()[0]?.id;
    renderPaper();
  }
  lastQuery = $('#filter').value;
  lastStatus = $('#statusFilter').value;
  renderList();
  syncURL();
}
$('#filter').oninput = filterQueue;
$('#statusFilter').onchange = filterQueue;
$('#eligibilityStep').onclick = () => switchReviewStep('eligibility');
$('#codingStep').onclick = () => switchReviewStep('coding');
$('#sidebarToggle').onclick = () => toggleSidebar(!queueHidden());
$('#queueClose').onclick = () => toggleSidebar(true);
$('#queueExplorer').onclick = () => view('explorer');
try { document.body.classList.toggle('sidebar-hidden', localStorage.getItem('crivo-sidebar-hidden') !== ''); } catch { /* private mode */ }
syncSidebarToggle();
matchMedia('(max-width:760px)').addEventListener('change', syncSidebarToggle);
document.addEventListener('click', event => {
  if (!event.target.closest('.library-tools')) $('.library-tools').open = false;
  if (!event.target.closest('#workspaceTools') || event.target.closest('#newRun, #export')) $('#workspaceTools').open = false;
  if (document.body.classList.contains('queue-open') && !event.target.closest('.queue, #sidebarToggle, #mobileQueue')) toggleSidebar(true);
  if (document.body.classList.contains('menu-open') && (!event.target.closest('.appbar') || event.target.closest('nav button, .appbar-tools button, #export'))) toggleMenu(false);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && $('.library-tools').open) {
    $('.library-tools').open = false;
    $('.library-tools summary').focus();
  }
  if (event.key === 'Escape' && $('#workspaceTools').open) {
    $('#workspaceTools').open = false;
    $('#workspaceTools summary').focus();
  }
});
$('#menuToggle').onclick = () => toggleMenu(!document.body.classList.contains('menu-open'));
$('#mobileQueue').onclick = () => toggleSidebar(false);
new ResizeObserver(syncStickyOffsets).observe($('.appbar'));
new ResizeObserver(syncStickyOffsets).observe($('.review-toolbar'));
window.addEventListener('resize', syncStickyOffsets);
$('#focusToggle').onclick = () => toggleFocus(!document.body.classList.contains('review-focus'));
$('#mobileRead').onclick = () => mobilePane(false, true);
$('#mobileDecide').onclick = () => mobilePane(true, true);
$('#mobilePrevious').onclick = () => movePaper(-1);
$('#mobileNext').onclick = () => movePaper(1);
$('#mobileSave').onclick = submitNext;
$('#previousPaper').onclick = () => movePaper(-1);
$('#nextPaper').onclick = () => movePaper(1);
window.addEventListener('beforeunload', event => {
  if (dirty || saving || creatingRun || ($('#runDialog').open && window.ProtocolUI?.isDirty())) {
    event.preventDefault(); event.returnValue = '';
  }
});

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
document.querySelectorAll('[data-collection-view]').forEach(button => {
  button.onclick = () => view(button.dataset.collectionView);
});
$('#searchForm').onsubmit = safe(async event => {
  event.preventDefault();
  requireRun();
  if (searchBusy) return;
  const runId = current.id;
  const queryName = $('#searchQuery').value;
  const query = current.snapshot.queries.find(q => q.name === queryName);
  if (query?.source !== 'openalex') throw Error('Choose an OpenAlex strategy to run a search.');
  searchBusy = true;
  const button = $('#executeSearch');
  button.disabled = true;
  $('#searchStatus').textContent = 'Searching OpenAlex…';
  try {
    const result = await api(`runs/${runId}/search`, {provider: 'openalex', query_name: queryName});
    if (current?.id === runId) {
      await refresh(runId);
      $('#searchStatus').textContent = `${result.received} records retrieved. Complete search saved with provenance.`;
      notice('OpenAlex search completed.');
    }
  } catch (error) {
    if (current?.id === runId) $('#searchStatus').textContent = error.message;
    throw error;
  } finally {
    searchBusy = false;
    renderSearch();
  }
});

// j / k move through the visible queue while screening, unless the user is typing.
document.addEventListener('keydown', event => {
  if ($('#screen').classList.contains('hidden') || saving) return;
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.target.closest('dialog')) {
    event.preventDefault();
    submitNext();
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, textarea, select, dialog, [contenteditable]')) return;
  const key = event.key.toLowerCase();
  if (key === 'f') { event.preventDefault(); toggleFocus(!document.body.classList.contains('review-focus')); return; }
  if (eligibilityMode()) {
    const decision = {r: 'retain', e: 'exclude', u: 'uncertain', c: 'context'}[key];
    if (decision === 'context' && !availableEligibility().some(([value]) => value === 'context')) return;
    if (decision) { event.preventDefault(); chooseEligibility(decision); return; }
    const form = $('#annotationForm');
    if (/^[1-9]$/.test(key) && form?.elements.decision.value === 'exclude') {
      const code = Object.keys(current.snapshot.method_snapshot.exclusion_codes)[Number(key) - 1];
      if (code) { event.preventDefault(); form.elements.exclusion_code.value = code; form.dispatchEvent(new Event('input', {bubbles: true})); }
      return;
    }
  }
  if (event.key === 'Escape') {
    if (document.body.classList.contains('queue-open')) toggleSidebar(true);
    else if (document.body.classList.contains('menu-open')) toggleMenu(false);
    else toggleFocus(false);
  }
  if (!['j', 'k'].includes(event.key) || $('#screen').classList.contains('hidden')) return;
  const ids = visibleRecords().map(r => r.id);
  const next = ids[ids.indexOf(selected) + (event.key === 'j' ? 1 : -1)];
  if (next) select(next);
});

(async () => {
  // Let downstream scripts register route extensions before resolving the initial URL.
  if (document.readyState === 'loading') {
    await new Promise(resolve => document.addEventListener('DOMContentLoaded', resolve, {once: true}));
  }
  try {
    window.ProtocolUI.mount();
    // Methods and route data are independent; avoid an extra network round trip.
    await Promise.all([
      api('methods').then(data => {
        methods = data;
        $('#methodSelect').innerHTML = methods.map(m => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('');
      }),
      applyRoute(true),
    ]);
    applyLanguage();
    $('#startup').hidden = true;
    delete document.body.dataset.loading;
  } catch (error) {
    document.body.dataset.loading = 'error';
    $('#startupTitle').textContent = 'Unable to open your workspace';
    $('#startupMessage').textContent = error.message;
    return;
  }
  // Downstream apps wait for this before changing the initial view.
  window.crivoReady = true;
  document.dispatchEvent(new Event('crivo:ready'));
})();
