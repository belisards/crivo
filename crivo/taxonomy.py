"""Article-level taxonomies: versioned field definitions and validation of a coding against one."""

from .errors import CrivoError

FIELD_TYPES = ('single', 'multi', 'text')
# Every choice field also accepts these, so missing information is never forced into a category.
MISSING = {'not_reported': 'Not reported', 'unclear': 'Unclear'}
BASES = ('full_text', 'abstract')


def text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise CrivoError(f'{name} must be non-empty text')
    return value.strip()


def validate_definition(definition):
    if not isinstance(definition, dict):
        raise CrivoError('taxonomy must be an object')
    text(definition.get('version'), 'taxonomy.version')
    text(definition.get('name'), 'taxonomy.name')
    fields = definition.get('fields')
    if not isinstance(fields, list) or not fields:
        raise CrivoError('taxonomy.fields must be a non-empty list')
    ids = set()
    for field in fields:
        if not isinstance(field, dict):
            raise CrivoError('Each taxonomy field must be an object')
        fid = text(field.get('id'), 'field.id')
        if fid in ids:
            raise CrivoError(f'Duplicate taxonomy field: {fid}')
        ids.add(fid)
        text(field.get('label'), f'{fid}.label')
        if field.get('type') not in FIELD_TYPES:
            raise CrivoError(f'{fid}.type must be one of {", ".join(FIELD_TYPES)}')
        if 'help' in field and not isinstance(field['help'], str):
            raise CrivoError(f'{fid}.help must be text')
        if field['type'] == 'text':
            continue
        # An ordered list of [id, label] pairs: stored JSON sorts object keys, which would lose the order.
        values = field.get('values')
        if not isinstance(values, list) or not values:
            raise CrivoError(f'{fid}.values must be a list of [id, label] pairs')
        for pair in values:
            if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) and x.strip() for x in pair)):
                raise CrivoError(f'{fid}: each value must be an [id, label] pair')
            if pair[0] in MISSING:
                raise CrivoError(f'{fid}: {pair[0]} is always available; do not define it')
        if len({pair[0] for pair in values}) != len(values):
            raise CrivoError(f'{fid}: duplicate value IDs')
    return definition


def validate_coding(data, definition):
    """Check answers against the taxonomy. Unanswered fields are allowed; answered ones must be valid."""
    if data.get('basis') not in BASES:
        raise CrivoError('basis must be full_text or abstract')
    answers = data.get('values')
    if not isinstance(answers, dict) or not answers:
        raise CrivoError('Answer at least one taxonomy field')
    fields = {f['id']: f for f in definition['fields']}
    for fid, answer in answers.items():
        field = fields.get(fid)
        if not field:
            raise CrivoError(f'Unknown taxonomy field: {fid}')
        if not isinstance(answer, dict):
            raise CrivoError(f'{fid} must be an object')
        for key in ('quote', 'location', 'note'):
            if key in answer and not isinstance(answer[key], str):
                raise CrivoError(f'{fid}.{key} must be text')
        allowed = {**dict(field.get('values', [])), **MISSING}
        if field['type'] == 'text':
            text(answer.get('text'), f'{fid}.text')
        elif field['type'] == 'single':
            if answer.get('value') not in allowed:
                raise CrivoError(f'{fid}: choose one of the listed values')
        else:
            chosen = answer.get('values')
            if not isinstance(chosen, list) or not chosen or len(set(chosen)) != len(chosen):
                raise CrivoError(f'{fid}: choose one or more distinct values')
            if any(value not in allowed for value in chosen):
                raise CrivoError(f'{fid}: unknown value')
            if len(chosen) > 1 and set(chosen) & set(MISSING):
                raise CrivoError(f'{fid}: not reported / unclear cannot be combined with other values')
    if 'summary' in data and not isinstance(data['summary'], str):
        raise CrivoError('summary must be text')
