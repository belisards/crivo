// Suggestions: agent-proposed category changes, one card at a time. Swipe right (or →) to accept,
// left (or ←) to reject, down (or ↓) to skip. Accepting saves a new judgment in the reviewer's name.
window.SUGGESTIONS_PT = {
  'Suggestions': 'Sugestões', 'Accept': 'Aceitar', 'Reject': 'Rejeitar', 'Skip': 'Pular',
  'No suggestions waiting.': 'Nenhuma sugestão pendente.',
  'An AI agent can queue category fixes here. Each one waits for your decision.': 'Um agente de IA pode enfileirar correções de categoria aqui. Cada uma aguarda sua decisão.',
  'This record changed after the suggestion. It can only be rejected.': 'Este registro mudou depois da sugestão. Ela só pode ser rejeitada.',
  'Note (optional)': 'Nota (opcional)', 'Reviewer': 'Revisor', 'Open record': 'Abrir registro',
  'Recently resolved': 'Resolvidas recentemente', 'Accepted': 'Aceita', 'Rejected': 'Rejeitada',
  'Decision': 'Decisão', 'Exclusion reason': 'Motivo de exclusão', 'Eligibility': 'Elegibilidade',
  'Title/abstract': 'Título/resumo', 'Full-text coding': 'Codificação do texto completo', 'none': 'nenhum',
  'Confidence': 'Confiança', 'Evidence': 'Evidência', 'Keys: → accept · ← reject · ↓ skip': 'Teclas: → aceitar · ← rejeitar · ↓ pular',
};
window.SUGGESTIONS_PT_PATTERNS = [
  [/^(\d+) of (\d+) waiting$/, '$1 de $2 pendentes'],
  [/^(\d+) accepted · (\d+) rejected$/, '$1 aceitas · $2 rejeitadas'],
];

window.SuggestionsUI = (() => {
  const el = id => document.getElementById(id);
  const ELIG = {retain: 'Retain', context: 'Context', exclude: 'Exclude', uncertain: 'Unsure'};
  const STAGES = {title_abstract: 'Title/abstract', full_text: 'Full-text coding'};
  let skipped = [];
  let busy = false;
  let runId = null;

  function changes() {
    return records.flatMap(r => r.suggestions.filter(s => s.data.kind === 'change').map(s => ({...s, record: r})));
  }
  function latestId(s) {
    const history = s.data.target === 'annotation' ? s.record.annotations : s.record.eligibility;
    return (s.data.target === 'annotation' ? history.filter(a => a.data.stage === s.data.stage) : history).at(-1)?.id ?? null;
  }
  const stale = s => latestId(s) !== s.data.based_on;
  function queue() {
    const open = changes().filter(s => !s.resolution);
    return [...open.filter(s => !skipped.includes(s.id)), ...skipped.map(id => open.find(s => s.id === id)).filter(Boolean)];
  }
  function count() {
    const n = changes().filter(s => !s.resolution).length;
    const badge = el('suggestionCount');
    if (badge) badge.textContent = n || '';
  }

  function value(key, v, target) {
    if (v === null || v === undefined || v === '') return '<em>none</em>';
    if (key === 'tags') return v.length ? v.map(tag => `<span class="tag">${esc(current.snapshot.method_snapshot.article_tags?.[tag] || tag)}</span>`).join(' ') : '<em>none</em>';
    if (key === 'decision') return `<span class="tag ${esc(v)}" ${target === 'eligibility' ? '' : 'data-no-translate'}>${esc(target === 'eligibility' ? ELIG[v] || v : v)}</span>`;
    if (key === 'exclusion_code') {
      const label = current.snapshot.method_snapshot.exclusion_codes?.[v];
      return `<span class="tag" data-no-translate>${esc(v)}${label ? ' · ' + esc(label) : ''}</span>`;
    }
    return `<span class="tag ${{meets: 'avancar', fails: 'excluir', uncertain: 'incerto'}[v] || ''}" data-no-translate>${esc(v)}</span>`;
  }
  function rows(s) {
    const {changes: proposed, current: before, target} = s.data;
    const line = (label, key, from, to) => `<li><span class="swipe-field">${label}</span>${value(key, from, target)}<span class="swipe-arrow" aria-label="to">→</span>${value(key, to, target)}</li>`;
    const list = [];
    if ('decision' in proposed) list.push(line('Decision', 'decision', before.decision, proposed.decision));
    if ('exclusion_code' in proposed) list.push(line('Exclusion reason', 'exclusion_code', before.exclusion_code, proposed.exclusion_code));
    if ('tags' in proposed) list.push(line('Article tags', 'tags', before.tags, proposed.tags));
    for (const [field, to] of Object.entries(proposed.checks || {})) list.push(line(`<span data-no-translate>${esc(field)}</span>`, 'check', before.checks?.[field], to));
    return list.join('');
  }

  function card(s) {
    const d = s.data, r = s.record.data;
    const where = d.target === 'eligibility' ? 'Eligibility' : STAGES[d.stage] || d.stage;
    const outdated = stale(s);
    return `<article class="swipe-card" id="swipeCard" data-id="${s.id}" tabindex="0" aria-label="${esc(r.title)}">
      <div class="swipe-stamp accept">Accept</div><div class="swipe-stamp reject">Reject</div>
      <div class="swipe-meta"><span class="tag ai" data-no-translate>${esc(d.reviewer)}</span><span class="tag">${where}</span>${d.confidence ? `<span class="muted">Confidence: <span data-no-translate>${esc(d.confidence)}</span></span>` : ''}</div>
      <h3 data-no-translate>${esc(r.title)}</h3>
      <p class="muted" data-no-translate>${esc([r.authors, r.year].filter(Boolean).join(' · '))}</p>
      <ul class="swipe-changes">${rows(s)}</ul>
      <p class="swipe-rationale" data-no-translate>${esc(d.rationale)}</p>
      ${d.quote ? `<blockquote data-no-translate>${esc(d.quote)}</blockquote>` : ''}${d.location ? `<p class="muted" data-no-translate>${esc(d.location)}</p>` : ''}
      ${outdated ? '<p class="swipe-stale">This record changed after the suggestion. It can only be rejected.</p>' : ''}
      <button type="button" class="link-button" data-open-record="${s.record.id}">Open record</button>
    </article>`;
  }

  function resolvedList() {
    const done = changes().filter(s => s.resolution).sort((a, b) => b.resolution.created.localeCompare(a.resolution.created));
    if (!done.length) return '';
    const accepted = done.filter(s => s.resolution.action === 'accept').length;
    return `<details class="swipe-history"><summary>Recently resolved</summary><p class="muted">${accepted} accepted · ${done.length - accepted} rejected</p><ul>${done.slice(0, 30).map(s =>
      `<li><span class="tag ${s.resolution.action === 'accept' ? 'avancar' : 'excluir'}">${s.resolution.action === 'accept' ? 'Accepted' : 'Rejected'}</span> <span data-no-translate>${esc(s.record.data.title)}</span> <small class="muted" data-no-translate>${esc(s.resolution.reviewer)}</small></li>`).join('')}</ul></details>`;
  }

  function render() {
    Object.assign(PT, window.SUGGESTIONS_PT);
    if (typeof PATTERNS_PT !== 'undefined' && !PATTERNS_PT.includes(window.SUGGESTIONS_PT_PATTERNS[0])) PATTERNS_PT.unshift(...window.SUGGESTIONS_PT_PATTERNS);
    count();
    if (!current || section !== 'suggestions') return;
    if (runId !== current.id) { skipped = []; runId = current.id; }
    const items = queue();
    const total = changes().filter(s => !s.resolution).length;
    el('suggestionPosition').textContent = items.length ? `1 of ${total} waiting` : '';
    el('swipeDeck').innerHTML = items.length
      ? `${items[1] ? '<div class="swipe-card swipe-under" aria-hidden="true"></div>' : ''}${card(items[0])}`
      : '<div class="empty"><strong>No suggestions waiting.</strong><p>An AI agent can queue category fixes here. Each one waits for your decision.</p></div>';
    el('swipeActions').classList.toggle('hidden', !items.length);
    el('swipeHistory').innerHTML = resolvedList();
    if (items.length) {
      el('swipeAccept').disabled = busy || stale(items[0]);
      el('swipeReject').disabled = el('swipeSkip').disabled = busy;
      bindDrag(el('swipeCard'), items[0]);
    }
    el('swipeDeck').querySelectorAll('[data-open-record]').forEach(b => { b.onclick = () => window.openCollectedRecord(b.dataset.openRecord); });
  }

  function reviewer() {
    const name = el('swipeReviewer').value.trim() || 'Local reviewer';
    try { localStorage.setItem('crivo-reviewer', name); } catch { /* private mode */ }
    return name;
  }

  async function act(action) {
    const s = queue()[0];
    if (!s || busy) return;
    if (action === 'skip') {
      skipped = [...skipped.filter(id => id !== s.id), s.id];
      return fly('down', render);
    }
    if (action === 'accept' && stale(s)) return;
    busy = true;
    try {
      await api(`runs/${current.id}/resolve`, {suggestion_id: s.id, resolution: {action, reviewer: reviewer(), note: el('swipeNote').value.trim()}});
      el('swipeNote').value = '';
      skipped = skipped.filter(id => id !== s.id);
      await new Promise(done => fly(action === 'accept' ? 'right' : 'left', done));
      notice('');
    } catch (err) {
      notice(err.message, true);
    } finally {
      busy = false;
      await refresh();
    }
  }

  function fly(direction, then) {
    const node = el('swipeCard');
    if (!node || matchMedia('(prefers-reduced-motion: reduce)').matches) return then();
    node.classList.add('fly-' + direction);
    setTimeout(then, 220);
  }

  function bindDrag(node, s) {
    let start = null, dx = 0, dy = 0;
    node.onpointerdown = event => {
      if (event.target.closest('button, a') || busy) return;
      start = [event.clientX, event.clientY];
      node.setPointerCapture(event.pointerId);
      node.classList.add('dragging');
    };
    node.onpointermove = event => {
      if (!start) return;
      [dx, dy] = [event.clientX - start[0], event.clientY - start[1]];
      node.style.transform = `translate(${dx}px, ${Math.max(dy, 0) * 0.4}px) rotate(${dx / 18}deg)`;
      const lean = dx > 40 && !stale(s) ? 'accept' : dx < -40 ? 'reject' : '';
      node.dataset.lean = lean;
    };
    const end = () => {
      if (!start) return;
      start = null;
      node.classList.remove('dragging');
      const decision = dx > 110 && !stale(s) ? 'accept' : dx < -110 ? 'reject' : dy > 140 ? 'skip' : '';
      [dx, dy] = [0, 0];
      if (decision) return act(decision);
      node.style.transform = '';
      node.dataset.lean = '';
    };
    node.onpointerup = end;
    node.onpointercancel = end;
  }

  try { el('swipeReviewer').value = localStorage.getItem('crivo-reviewer') || 'Local reviewer'; } catch { el('swipeReviewer').value = 'Local reviewer'; }
  el('swipeAccept').onclick = () => act('accept');
  el('swipeReject').onclick = () => act('reject');
  el('swipeSkip').onclick = () => act('skip');
  document.addEventListener('keydown', event => {
    if (section !== 'suggestions' || event.target.closest('input, textarea, select') || event.altKey || event.ctrlKey || event.metaKey) return;
    const action = {ArrowRight: 'accept', ArrowLeft: 'reject', ArrowDown: 'skip'}[event.key];
    if (!action) return;
    event.preventDefault();
    act(action);
  });
  window.addEventListener('crivo:view', event => { if (event.detail.section === 'suggestions') render(); });
  return {render};
})();
