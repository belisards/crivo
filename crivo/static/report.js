// Run-scoped drafts. Citation tokens remain stable when references are reordered.
window.ReportUI = (() => {
  const drafts = new Map();
  let run = null, papers = [], generation = 0;
  const text = () => $('#reportBody');
  const status = message => { $('#reportStatus').textContent = translateText(message); };
  const reference = paper => [paper.data.authors, paper.data.year, paper.data.title, paper.data.doi ? `https://doi.org/${paper.data.doi}` : paper.data.url].filter(Boolean).join('. ');
  function cited() {
    return [...new Set([...text().value.matchAll(/\[@([a-zA-Z0-9_-]+)\]/g)].map(match => match[1]))];
  }
  function bibliography() {
    $('#reportCited').hidden = cited().length === 0;
    $('#reportBibliography').innerHTML = cited().map(id => {
      const paper = papers.find(p => p.id === id);
      return `<li>${esc(paper ? reference(paper) : `Missing reference: ${id}`)}</li>`;
    }).join('');
  }
  function changed() {
    const draft = drafts.get(run);
    if (!draft) return;
    draft.body = text().value;
    draft.dirty = draft.body !== draft.saved;
    status(draft.dirty ? 'Unsaved changes — save your draft before closing.' : 'Draft saved');
    bibliography();
  }
  function references() {
    const query = $('#reportSearch').value.toLowerCase().trim();
    const matches = papers.filter(p => reference(p).toLowerCase().includes(query));
    $('#reportReferences').innerHTML = matches.slice(0, 100).map(p => `<button type="button" class="outline report-reference" data-cite="${esc(p.id)}">${esc(p.data.title || 'Untitled paper')}<small>${esc([p.data.authors, p.data.year].filter(Boolean).join(' · '))}</small></button>`).join('') || '<p>No matching papers.</p>';
    if (matches.length > 100) $('#reportReferences').insertAdjacentHTML('beforeend', '<p>Showing 100 papers. Refine your search to see more.</p>');
  }
  async function open() {
    const ticket = ++generation;
    run = current?.id || null;
    text().disabled = true;
    $('#reportSave').disabled = true;
    $('#reportDownload').disabled = true;
    text().value = '';
    $('#reportReferences').replaceChildren();
    $('#reportBibliography').replaceChildren();
    if (!run) { status('Select a project to write a report.'); return; }
    const id = run;
    status('Loading draft…');
    try {
      const [draft, records] = await Promise.all([drafts.get(id) || api(`runs/${id}/report`), api(`runs/${id}/records`)]);
      if (ticket !== generation) return;
      if (!drafts.has(id)) drafts.set(id, {...draft, saved: draft.body, dirty: false});
      papers = records;
      text().value = drafts.get(id).body;
      text().disabled = false;
      $('#reportSave').disabled = false;
      $('#reportDownload').disabled = false;
      $('#reportSearch').value = '';
      references(); changed();
    } catch (error) { if (ticket === generation) status(error.message); }
  }
  function toggleReferences(open) {
    $('#reportReferencePanel').hidden = !open;
    $('#report').classList.toggle('references-open', open);
    $('#reportToggleReferences').setAttribute('aria-expanded', String(open));
    if (open) $('#reportSearch').focus();
    else $('#reportToggleReferences').focus();
  }
  $('#reportToggleReferences').addEventListener('click', () => toggleReferences($('#reportReferencePanel').hidden));
  $('#reportCloseReferences').addEventListener('click', () => toggleReferences(false));
  $('#reportReferencePanel').addEventListener('keydown', event => { if (event.key === 'Escape') toggleReferences(false); });
  text().addEventListener('input', changed);
  $('#reportSearch').addEventListener('input', references);
  $('#reportReferences').addEventListener('click', event => {
    const button = event.target.closest('[data-cite]');
    if (!button || text().disabled) return;
    text().setRangeText(`[@${button.dataset.cite}]`, text().selectionStart, text().selectionEnd, 'end');
    text().focus(); changed();
  });
  $('#reportSave').addEventListener('click', async () => {
    const id = run, draft = drafts.get(id), body = draft.body;
    $('#reportSave').disabled = true;
    status('Saving draft…');
    try {
      const saved = await api(`runs/${id}/report`, {body, expected_previous: draft.revision});
      draft.revision = saved.revision; draft.saved = body; draft.dirty = draft.body !== body;
      if (run === id) changed();
    } catch (error) { if (run === id) status(error.message); }
    finally { if (run === id) $('#reportSave').disabled = false; }
  });
  $('#reportDownload').addEventListener('click', () => {
    const ids = cited();
    const body = text().value.replace(/\[@([a-zA-Z0-9_-]+)\]/g, (_, id) => `[${ids.indexOf(id) + 1}]`);
    const refs = ids.map((id, index) => `${index + 1}. ${papers.find(p => p.id === id) ? reference(papers.find(p => p.id === id)) : `Missing reference: ${id}`}`).join('\n\n');
    const url = URL.createObjectURL(new Blob([body + (refs ? `\n\n## References\n\n${refs}\n` : '')], {type: 'text/markdown;charset=utf-8'}));
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = `notepad-${run}.md`; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'report') open(); });
  window.addEventListener('beforeunload', event => {
    if ([...drafts.values()].some(d => d.dirty)) { event.preventDefault(); event.returnValue = ''; }
  });
  return {open};
})();
