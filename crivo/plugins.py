"""Explicit, trusted Python extensions. Core never downloads plugins."""

from importlib.metadata import entry_points

from .errors import CrivoError

SCOPING = {
    'id': 'scoping',
    'version': '1.1.0',
    'name': 'Scoping review · Belisario workflow',
    'description': (
        'PCC framing; uncertainty advances to retrieval; relevant reviews remain separate context evidence. '
        'Adapted workflow, not a claim of JBI/PRISMA compliance.'
    ),
    'stages': ['title_abstract', 'full_text'],
    'decisions': ['avancar', 'incerto', 'contexto', 'excluir'],
    'exclusion_codes': {
        'E01': 'Period',
        'E02': 'Publication type/status',
        'E03': 'Platform/context',
        'E04': 'Mechanism',
        'E06': 'Phenomenon outside scope',
        'E07': 'No original empirical analysis',
        'E08': 'Synthetic simulation only',
        'E09': 'Full-text language',
    },
    'fields': ['period', 'publication', 'context', 'mechanism', 'phenomenon', 'evidence'],
    'guidance': (
        'Qualitative, quantitative and mixed empirical evidence are eligible. Missing information is uncertainty, not exclusion. '
        'Avançar is not final inclusion. An unretrieved full text is a retrieval gap, not an exclusion. '
        'Context reviews are counted separately. Preserve original and adjudicated judgments.'
    ),
}


class Registry:
    def __init__(self):
        self.methods = {'scoping': SCOPING}
        from .openalex import OpenAlex

        self.search = {'openalex': OpenAlex()}

    def load(self):
        for ep in entry_points(group='crivo.plugins'):
            ep.load()(self)
        return self

    def method(self, name):
        if name not in self.methods:
            raise CrivoError(f'Unknown method: {name}')
        return self.methods[name]
