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


ARTICLE_TAGS = {
    'literature_review': 'Literature review',
    'systematic_review_meta_analysis': 'Systematic review / meta-analysis',
    'conceptual_theoretical': 'Conceptual / theoretical',
    'methodological': 'Methodological',
    'background_definitions': 'Background / definitions',
}

SCOPING_VIDEO = {
    **SCOPING,
    'id': 'scoping_video',
    'version': '0.16.0',
    'name': 'Video UGC review · taxonomy 0.16',
    'eligibility_decisions': ['retain', 'context', 'exclude', 'uncertain'],
    'article_tags': ARTICLE_TAGS,
    'exclusion_codes': {
        'E01': 'Recommendation mechanism not substantively studied',
        'E02': 'Proposed, simulated or offline system only',
        'E03': 'Recommended object outside video UGC scope',
        'E04': 'Platform or distribution environment outside scope',
        'E05': 'Political exposure outside scope',
        'E06': 'No eligible original empirical analysis',
        'E07': 'Ineligible publication type or status',
        'E08': 'Full-text language outside EN/PT/ES',
    },
}

# Protocol 0.17: any user-generated content (videos, channels/accounts, comments, posts), not only videos.
SCOPING_UGC = {
    **SCOPING_VIDEO,
    'id': 'scoping_ugc',
    'version': '0.17.0',
    'name': 'UGC review · taxonomy 0.17',
    'exclusion_codes': {
        **SCOPING_VIDEO['exclusion_codes'],
        'E03': 'Recommended object outside UGC scope (ads, catalogues, friend suggestions)',
    },
}

# A workflow scaffold informed by an established methodology, not certification
# that a particular review satisfies it. Eligibility remains protocol-specific.
JBI_SCOPING = {
    **SCOPING,
    'id': 'jbi_scoping',
    'version': '1.0.0',
    'name': 'JBI scoping review',
    'description': (
        'Scoping review informed by JBI methodology; use PRISMA-ScR and PRISMA-S for reporting. '
        'Document adaptations; selecting this option does not establish compliance.'
    ),
    'selectable': True,
    'framework': {
        'authority': 'JBI',
        'title': 'JBI methodology for scoping reviews',
        'reference': 'https://doi.org/10.11124/JBIES-20-00167',
        'reporting_guidelines': [
            {'name': 'PRISMA-ScR', 'url': 'https://www.prisma-statement.org/scoping'},
            {'name': 'PRISMA-S', 'url': 'https://www.prisma-statement.org/prisma-search'},
        ],
        'components': [
            {'id': 'question', 'name': 'Review question and PCC', 'configuration': ['question', 'pcc']},
            {'id': 'eligibility', 'name': 'Eligibility criteria', 'configuration': ['criteria']},
            {'id': 'search', 'name': 'Search strategy and sources', 'configuration': ['queries']},
            {'id': 'selection', 'name': 'Evidence selection', 'stages': ['title_abstract', 'full_text']},
            {'id': 'charting', 'name': 'Data charting', 'configuration': ['article_tags']},
            {'id': 'reporting', 'name': 'Presentation and reporting', 'guidelines': ['PRISMA-ScR', 'PRISMA-S']},
        ],
        'compliance': 'Not assessed; report adaptations and completed procedures.',
    },
}


class Registry:
    def __init__(self):
        self.methods = {'scoping': SCOPING, 'scoping_video': SCOPING_VIDEO, 'scoping_ugc': SCOPING_UGC, 'jbi_scoping': JBI_SCOPING}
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
