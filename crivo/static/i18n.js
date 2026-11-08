// Interface translations. Research content (titles, abstracts, notes) is never translated.
// Downstream apps may define EXTRA_PT before this script to add or override Portuguese strings.

const PT = {
  'Keyword filters': 'Filtros por palavra-chave',
  '⧩ Keyword filters': '⧩ Filtros por palavra-chave',
  'Narrow the queue to records that mention, or do not mention, chosen terms. Filters hide records without deleting them, can be switched off at any time and are kept in the audit log. A record with missing text that mentions no term stays in the queue as unverifiable.': 'Restrinja a fila a registros que mencionam, ou não, os termos escolhidos. Os filtros ocultam registros sem apagá-los, podem ser desligados a qualquer momento e ficam no registro de auditoria. Um registro com texto ausente que não menciona nenhum termo continua na fila como não verificável.',
  'Filter name': 'Nome do filtro',
  'e.g. Video platforms': 'Ex.: plataformas de vídeo',
  'Terms, one per line. End a term with * to match word beginnings (YouTube* also finds YouTubers).': 'Termos, um por linha. Termine um termo com * para buscar inícios de palavra (YouTube* também encontra YouTubers).',
  'Search in (record fields)': 'Buscar em (campos do registro)',
  'Records that mention a term': 'Registros que mencionam um termo',
  'Keep only these': 'Manter só esses',
  'Hide these': 'Ocultar esses',
  'Preview': 'Pré-visualizar',
  'Apply filter': 'Aplicar filtro',
  'Filters in this run': 'Filtros nesta rodada',
  'No keyword filters yet.': 'Ainda não há filtros por palavra-chave.',
  'Switch off': 'Desligar',
  'Switch on': 'Ligar',
  'Active': 'Ativo',
  'Off': 'Desligado',
  'Keep records mentioning': 'Manter registros que mencionam',
  'Hide records mentioning': 'Ocultar registros que mencionam',
  'Hidden by keyword filters': 'Ocultos por filtros',
  'Filtered out': 'Filtrado',
  'Unverifiable': 'Não verificável',
  'Filter switched on.': 'Filtro ligado.',
  'Filter switched off. Its records are back in the queue.': 'Filtro desligado. Os registros voltaram para a fila.',
  'Keyword filter applied. Hidden records are kept and can be shown again at any time.': 'Filtro aplicado. Os registros ocultos são preservados e podem voltar a qualquer momento.',
  'Unverifiable, stays in the queue': 'Não verificáveis, continuam na fila',
  'Would be hidden': 'Seriam ocultados',
  'Kept': 'Mantidos',
  'Qualitative, quantitative and mixed empirical evidence are eligible. Missing information is uncertainty, not exclusion. Avançar is not final inclusion. An unretrieved full text is a retrieval gap, not an exclusion. Context reviews are counted separately. Preserve original and adjudicated judgments.': 'Evidências empíricas qualitativas, quantitativas e mistas são elegíveis. Informações ausentes indicam incerteza, não exclusão. Avançar não é inclusão definitiva. Texto completo não obtido é pendência de recuperação, não exclusão. Revisões de contexto são contadas separadamente. Preserve as decisões originais e adjudicadas.',
  'Pending': 'Pendente',
  'Records in this run': 'Registros nesta rodada',
  'Title/abstract screened': 'Triados por título/resumo',
  'Full text reviewed': 'Texto completo avaliado',
  'Awaiting full-text review': 'Aguardando leitura completa',
  'Full text': 'Texto completo',
  'Full text attached': 'Com texto completo',
  'Full text missing': 'Sem texto completo',
  'No full text attached. Missing full text is a retrieval gap, not a reason to exclude.': 'Nenhum texto completo anexado. A falta do texto é uma pendência de recuperação, não um motivo de exclusão.',
  'Full-text language': 'Idioma do texto completo',
  'Search OpenAlex': 'Buscar no OpenAlex',
  '⌕ Search OpenAlex': '⌕ Buscar no OpenAlex',
  'Execute a named query from this run’s frozen protocol. Results, raw responses and search provenance are saved locally.': 'Execute uma consulta nomeada do protocolo congelado desta rodada. Resultados, respostas originais e proveniência são salvos localmente.',
  'For pagination, set OPENALEX_API_KEY in the environment before starting Crivo. Never put an API key in the protocol.': 'Para paginação, defina OPENALEX_API_KEY no ambiente antes de iniciar o Crivo. Nunca coloque a chave no protocolo.',
  'Named query': 'Consulta nomeada',
  'Run search & import': 'Buscar e importar',
  'Searching OpenAlex…': 'Buscando no OpenAlex…',
  'OpenAlex search completed.': 'Busca no OpenAlex concluída.',
  'THE LITERATURE WORKSPACE': 'O ESPAÇO DA REVISÃO',
  '● Local workspace': '● Espaço local',
  '● Private workspace': '● Espaço privado',
  'ACTIVE RUN': 'RODADA ATIVA',
  '＋ Create a run': '＋ Criar uma rodada',
  '▤ Screen & annotate': '▤ Triar e anotar',
  '≡ Protocol & queries': '≡ Protocolo e consultas',
  '⊞ Deduplication': '⊞ Deduplicação',
  '↓ Import records': '↓ Importar registros',
  'Your evidence. Your workflow.': 'Suas evidências. Seu fluxo.',
  'Named runs, preserved decisions,': 'Rodadas nomeadas, decisões preservadas,',
  'traceable sources.': 'fontes rastreáveis.',
  'Export this run ↗': 'Exportar esta rodada ↗',
  'RESEARCH /': 'PESQUISA /',
  'WORKSPACE': 'ESPAÇO DE TRABALHO',
  'Start a review': 'Comece uma revisão',
  'Create a named run to begin.': 'Crie uma rodada nomeada para começar.',
  'Scoping review': 'Revisão de escopo',
  'Scoping review · Belisario workflow': 'Revisão de escopo · Método Belisario',
  'Example evidence mapping': 'Exemplo de mapeamento de evidências',
  'Screen & annotate': 'Triar e anotar',
  'Every decision keeps its history': 'Cada decisão preserva seu histórico',
  'Find a title…': 'Buscar um título…',
  'Find a title': 'Buscar um título',
  'Filter records': 'Filtrar registros',
  'All active records': 'Todos os registros ativos',
  'Unreviewed': 'Sem avaliação',
  'Import records to start screening.': 'Importe registros para começar a triagem.',
  'Protocol & queries': 'Protocolo e consultas',
  'Revise as a new run': 'Revisar em uma nova rodada',
  'This snapshot is frozen. Revise the version and create a new named run to change criteria or queries.': 'Este retrato está congelado. Altere a versão e crie uma nova rodada para mudar critérios ou consultas.',
  'Deduplication': 'Deduplicação',
  'Preview matches': 'Conferir correspondências',
  'Exact DOI or exact title + year without conflicting DOIs can be linked. Similar titles require review. Original records and annotations are always preserved.': 'DOIs idênticos ou títulos e anos idênticos sem conflito de DOI podem ser vinculados. Títulos semelhantes exigem revisão. Os registros e as anotações originais são sempre preservados.',
  'Apply exact matches': 'Vincular correspondências exatas',
  'Linked duplicates': 'Duplicatas vinculadas',
  'Import records': 'Importar registros',
  'Import a JSON array. Required: title. Optional: abstract, authors (text), year, DOI, URL and any additional metadata. Original input is preserved.': 'Importe uma lista JSON. Obrigatório: title. Opcionais: abstract, authors (texto), year, doi, url e metadados adicionais. A entrada original é preservada.',
  'Source name': 'Nome da fonte',
  'e.g. OpenAlex export': 'Ex.: exportação do OpenAlex',
  'Executed query': 'Consulta executada',
  'Record the exact query used': 'Registre a consulta exata utilizada',
  'JSON file': 'Arquivo JSON',
  'Import into this run': 'Importar nesta rodada',
  'Create a named run': 'Criar uma rodada nomeada',
  'Close': 'Fechar',
  'Run name': 'Nome da rodada',
  'e.g. Pilot · November 2026': 'Ex.: piloto · novembro de 2026',
  'Review method': 'Método de revisão',
  'Versioned parameters (JSON)': 'Parâmetros versionados (JSON)',
  'Each run freezes criteria, queries and the selected method. Records are imported separately.': 'Cada rodada congela critérios, consultas e o método selecionado. Os registros são importados separadamente.',
  'Create run': 'Criar rodada',
  'Imported records': 'Registros importados',
  'Unique records': 'Registros únicos',
  'Reviewed records': 'Registros avaliados',
  'Awaiting review': 'Aguardando avaliação',
  'No linked duplicates.': 'Nenhuma duplicata vinculada.',
  'Restore': 'Restaurar',
  'Duplicate link removed.': 'Vínculo de duplicata removido.',
  'No matching records.': 'Nenhum registro encontrado.',
  'Year unknown': 'Ano desconhecido',
  'Authors not supplied': 'Autores não informados',
  'No DOI supplied': 'DOI não informado',
  'Abstract': 'Resumo',
  'Abstract unavailable. Missing information should be marked uncertain.': 'Resumo indisponível. Informações ausentes devem ser marcadas como incertas.',
  'Your assessment': 'Sua avaliação',
  'Revision': 'Revisão',
  'New decision': 'Nova decisão',
  'Method guidance & run criteria': 'Orientações do método e critérios da rodada',
  'Decision': 'Decisão',
  'Stage': 'Etapa',
  'Reviewer': 'Responsável',
  'Exclusion reason': 'Motivo de exclusão',
  'Select if excluding': 'Selecione ao excluir',
  'Rationale': 'Justificativa',
  'Evidence quote': 'Trecho de evidência',
  'Required for exclusion; preserve the original wording': 'Obrigatório para excluir; preserve o texto original',
  'Page / section': 'Página / seção',
  'Notes': 'Notas',
  'Saved locally, with history': 'Salvo no espaço, com histórico',
  'Save assessment': 'Salvar avaliação',
  'No decisions yet.': 'Ainda não há decisões.',
  'Assessment saved. Previous decisions remain in the history.': 'Avaliação salva. As decisões anteriores permanecem no histórico.',
  'Run created with a frozen parameter snapshot.': 'Rodada criada com um retrato congelado dos parâmetros.',
  'Create a run first.': 'Crie uma rodada primeiro.',
  'period': 'período',
  'publication': 'publicação',
  'context': 'contexto',
  'mechanism': 'mecanismo',
  'phenomenon': 'fenômeno',
  'evidence': 'evidência',
  'meets': 'atende',
  'fails': 'não atende',
  'uncertain': 'incerto',
  'avancar': 'Avançar',
  'incerto': 'Incerto',
  'contexto': 'Contexto',
  'excluir': 'Excluir',
  'title_abstract': 'título e resumo',
  'full_text': 'texto completo',
  'Period': 'Período',
  'Publication type/status': 'Tipo/status editorial',
  'Platform/context': 'Plataforma/contexto',
  'Mechanism': 'Mecanismo',
  'Phenomenon outside scope': 'Fenômeno fora do escopo',
  'No original empirical analysis': 'Sem análise empírica original',
  'Synthetic simulation only': 'Simulação exclusivamente sintética',
  'exact_doi': 'DOI idêntico',
  'exact_title_year': 'título e ano idênticos',
  'candidate': 'candidato',
  'Qualitative, quantitative and mixed empirical evidence are eligible. Missing information is uncertainty, not exclusion. Avançar is not final inclusion. Context reviews are counted separately. Preserve original and adjudicated judgments.': 'Evidências empíricas qualitativas, quantitativas e mistas são elegíveis. Informações ausentes indicam incerteza, não exclusão. Avançar não é inclusão definitiva. Revisões de contexto são contadas separadamente. Preserve as decisões originais e adjudicadas.',
};
if (typeof EXTRA_PT !== 'undefined') Object.assign(PT, EXTRA_PT);

// English labels for method vocabulary stored in Portuguese or as identifiers.
const EN = {
  'avancar': 'Advance',
  'incerto': 'Uncertain',
  'contexto': 'Context',
  'excluir': 'Exclude',
  'title_abstract': 'Title & abstract',
  'full_text': 'Full text',
  'meets': 'Meets',
  'fails': 'Fails',
  'uncertain': 'Uncertain',
  'period': 'Period',
  'publication': 'Publication',
  'context': 'Context',
  'mechanism': 'Mechanism',
  'phenomenon': 'Phenomenon',
  'evidence': 'Evidence',
};

const PATTERNS_PT = [
  [/^Decision history \((\d+)\)$/, 'Histórico de decisões ($1)'],
  [/^Source provenance \((\d+)\)$/, 'Proveniência das fontes ($1)'],
  [/^(\d+) exact matches · (\d+) candidates$/, '$1 correspondências exatas · $2 candidatos'],
  [/^(\d+) duplicate links applied. Originals preserved.$/, '$1 vínculos de duplicatas aplicados. Originais preservados.'],
  [/^Imported (\d+) new records; (\d+) source records preserved.$/, '$1 novos registros importados; $2 registros de fonte preservados.'],
  [/^PROTOCOL /, 'PROTOCOLO '],
  [/^(\d+) kept · (\d+) hidden · (\d+) unverifiable$/, '$1 mantidos · $2 ocultados · $3 não verificáveis'],
  [/^(\d+) hidden by keyword filters · (\d+) unverifiable$/, '$1 ocultos por filtros · $2 não verificáveis'],
  [/^Keyword filters:$/, 'Filtros:'],
  [/^(.+): kept · mentions (.+)$/, '$1: mantido · menciona $2'],
  [/^(.+): filtered out · mentions (.+)$/, '$1: filtrado · menciona $2'],
  [/^(.+): filtered out · no term found$/, '$1: filtrado · nenhum termo encontrado'],
  [/^(.+): unverifiable · no term found, (.+) missing$/, '$1: não verificável · nenhum termo encontrado, falta $2'],
  [/^Earlier stages: /, 'Etapas anteriores: '],
  [/^RECORD \/ /, 'REGISTRO / '],
];
const SKIP = 'script,style,textarea,pre,.abstract,.metadata,.record strong,[data-no-translate],[data-language]';

let language = 'en';
try {
  language = localStorage.getItem('crivo-language') || (navigator.language.startsWith('pt') ? 'pt' : 'en');
} catch {
  language = navigator.language.startsWith('pt') ? 'pt' : 'en';
}
const originals = new WeakMap();
const attributes = new WeakMap();

function translateText(text) {
  const normalized = text.replace(/\s+/g, ' ').trim();
  const map = language === 'pt' ? PT : EN;
  if (map[normalized]) return text.replace(text.trim(), map[normalized]);
  if (language !== 'pt') return text;
  for (const [pattern, replacement] of PATTERNS_PT) {
    if (pattern.test(normalized)) return normalized.replace(pattern, replacement);
  }
  // Exclusion options read "E04 · Mechanism": translate the label part.
  if (normalized.startsWith('E')) {
    for (const [key, value] of Object.entries(PT)) {
      if (normalized.includes(' · ' + key)) return normalized.replace(key, value);
    }
  }
  return text;
}

function applyLanguage() {
  observer.disconnect();
  document.documentElement.lang = language === 'pt' ? 'pt-BR' : 'en';
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    if (node.parentElement.closest(SKIP)) continue;
    let saved = originals.get(node);
    if (!saved || node.textContent !== saved.last) saved = {original: node.textContent};
    const translated = translateText(saved.original);
    node.textContent = translated;
    saved.last = translated;
    originals.set(node, saved);
  }
  document.querySelectorAll('[placeholder],[aria-label]').forEach(el => {
    const saved = attributes.get(el) || {};
    for (const attr of ['placeholder', 'aria-label']) {
      if (!el.hasAttribute(attr)) continue;
      saved[attr] ??= el.getAttribute(attr);
      el.setAttribute(attr, translateText(saved[attr]));
    }
    attributes.set(el, saved);
  });
  document.querySelectorAll('[data-language]').forEach(button => {
    button.textContent = language === 'pt' ? 'English' : 'Português';
    button.onclick = () => {
      language = language === 'pt' ? 'en' : 'pt';
      try { localStorage.setItem('crivo-language', language); } catch { /* private mode */ }
      applyLanguage();
    };
  });
  observer.observe(document.body, {subtree: true, childList: true, characterData: true});
}

const observer = new MutationObserver(applyLanguage);
applyLanguage();
