"""PDF coding report: compiles retained records with their taxonomy coding and evidence."""

import os
from datetime import UTC, datetime
from pathlib import Path

from .errors import CrivoError
from .taxonomy import MISSING

try:
    from fpdf import FPDF
    from fpdf.fonts import FontFace
except ImportError:
    FPDF = FontFace = None

# DejaVu Sans covers Latin, Cyrillic and Greek. fpdf2 does not bundle it: install the
# system package (Debian: fonts-dejavu-core fonts-dejavu-extra) or set CRIVO_FONT_DIR.
FONT_DIRS = [os.environ.get('CRIVO_FONT_DIR', ''), '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts/dejavu']
FONT_FILES = {'': 'DejaVuSans.ttf', 'B': 'DejaVuSans-Bold.ttf', 'I': 'DejaVuSans-Oblique.ttf', 'BI': 'DejaVuSans-BoldOblique.ttf'}


def _add_fonts(pdf):
    """Register DejaVu Sans from the first directory that holds all four styles."""
    for folder in filter(None, FONT_DIRS):
        if all((Path(folder) / name).is_file() for name in FONT_FILES.values()):
            for style, name in FONT_FILES.items():
                pdf.add_font('DejaVu', style, str(Path(folder) / name))
            return
    raise CrivoError('PDF report needs the DejaVu Sans fonts (Debian: fonts-dejavu-core fonts-dejavu-extra)')


MARGIN = 12
INK, MUTED, SOFT, RULE, BAND = (30, 30, 30), (95, 95, 95), (130, 130, 130), (205, 205, 205), (236, 242, 236)
ABSTRACT_LIMIT = 1400
AUTHORS_LIMIT = 180


class CodingReport(FPDF if FPDF else object):
    """Compact A4 report: running header, page numbers and tight margins."""

    def __init__(self, project_name, taxonomy_name, taxonomy_version):
        if FPDF is None:
            raise CrivoError('fpdf2 is not installed. Install it with: pip install "crivo[pdf]"')
        super().__init__(orientation='P', unit='mm', format='A4')
        _add_fonts(self)
        self.set_margins(MARGIN, MARGIN, MARGIN)
        self.set_auto_page_break(auto=True, margin=MARGIN)
        self.project_name = project_name
        self.taxonomy_label = f'{taxonomy_name} v{taxonomy_version}'

    @property
    def width(self):
        return self.w - self.l_margin - self.r_margin

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font('DejaVu', '', 6.5)
        self.set_text_color(*SOFT)
        self.cell(self.width / 2, 4, _clip(self.project_name, 90))
        self.cell(self.width / 2, 4, _clip(self.taxonomy_label, 90), align='R', new_x='LMARGIN', new_y='NEXT')
        self.set_draw_color(*RULE)
        self.line(self.l_margin, self.y, self.w - self.r_margin, self.y)
        self.ln(2.5)

    def footer(self):
        self.set_y(-8)
        self.set_font('DejaVu', '', 6.5)
        self.set_text_color(*SOFT)
        self.cell(0, 4, str(self.page_no()), align='C')

    def text_block(self, text, size=7.5, style='', color=INK, height=None):
        self.set_font('DejaVu', style, size)
        self.set_text_color(*color)
        self.multi_cell(0, height or size * 0.45, text, new_x='LMARGIN', new_y='NEXT')

    def label(self, text):
        self.set_font('DejaVu', 'B', 7)
        self.set_text_color(*MUTED)
        self.cell(0, 4.2, text.upper(), new_x='LMARGIN', new_y='NEXT')


def _clip(text, limit):
    text = ' '.join(str(text or '').split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _eligibility_of(record):
    """Return the latest eligibility decision dict, or None."""
    elig = record.get('eligibility', [])
    return elig[-1] if elig else None


def _is_retained(record):
    if record.get('duplicate_of') or record.get('filtered_out'):
        return False
    elig = _eligibility_of(record)
    return elig is not None and elig['data']['decision'] == 'retain'


def _field_display(field, answer, missing_labels):
    """Return a human-readable string for a coding answer."""
    if field['type'] == 'text':
        return answer.get('text', '')
    labels = {vid: vlabel for vid, vlabel in field.get('values', [])}
    labels.update(missing_labels)
    if field['type'] == 'single':
        return labels.get(answer.get('value'), answer.get('value', ''))
    return ', '.join(labels.get(v, v) for v in answer.get('values', []))


def _evidence(answer):
    """Quote, location and note of one answer as a single short paragraph."""
    parts = []
    quote = ' '.join((answer.get('quote') or '').split())
    if quote:
        parts.append(f'“{quote}”')
    if (answer.get('location') or '').strip():
        parts.append(f'({answer["location"].strip()})')
    if (answer.get('note') or '').strip():
        parts.append(f'Note: {answer["note"].strip()}')
    return ' '.join(parts)


def _render_toc(pdf, outline):
    pdf.set_x(pdf.l_margin)
    pdf.label('Contents')
    pdf.set_font('DejaVu', '', 7.5)
    for section in outline:
        pdf.set_text_color(*INK)
        pdf.cell(pdf.width - 12, 4.2, _clip(section.name, 120), link=pdf.add_link(page=section.page_number))
        pdf.set_text_color(*MUTED)
        pdf.cell(12, 4.2, str(section.page_number), align='R', new_x='LMARGIN', new_y='NEXT')


def _cover(pdf, project_name, question, definition, stats):
    pdf.add_page()
    pdf.set_font('DejaVu', 'B', 16)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 7.5, project_name, new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('DejaVu', '', 9)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 5, f'Coding report · {definition["name"]} v{definition["version"]}', new_x='LMARGIN', new_y='NEXT')
    if question:
        pdf.ln(1.5)
        pdf.text_block(question, size=8.5, style='I', color=MUTED)
    pdf.ln(3)
    # One band of key figures instead of a full cover page.
    pdf.set_fill_color(*BAND)
    cell = pdf.width / len(stats)
    top = pdf.y
    for value, caption in stats:
        x = pdf.x
        pdf.set_font('DejaVu', 'B', 12)
        pdf.set_text_color(*INK)
        pdf.cell(cell, 7, str(value), align='C', fill=True)
        pdf.set_xy(x, top + 7)
        pdf.set_font('DejaVu', '', 6.5)
        pdf.set_text_color(*MUTED)
        pdf.cell(cell, 4.5, caption, align='C', fill=True)
        pdf.set_xy(x + cell, top)
    pdf.set_xy(pdf.l_margin, top + 14.5)


def _next_page(pdf):
    if not getattr(pdf, 'fresh_page', False):
        pdf.add_page()
    pdf.fresh_page = False


def _article(pdf, number, record, coding, fields, missing_labels):
    data = record['data']
    values = coding['data'].get('values', {})
    _next_page(pdf)
    pdf.start_section(_clip(data.get('title') or 'Untitled', 200))

    pdf.set_font('DejaVu', 'B', 10.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5, f'{number}. {data.get("title") or "Untitled"}', new_x='LMARGIN', new_y='NEXT')
    meta = ' · '.join(filter(None, [_clip(data.get('authors'), AUTHORS_LIMIT), str(data.get('year') or ''), data.get('doi') or data.get('url') or '']))
    if meta:
        pdf.text_block(meta, size=7, color=MUTED)
    cdata = coding['data']
    facts = [
        'Basis: ' + ('full text' if cdata.get('basis') == 'full_text' else 'abstract'),
        f'Coder: {cdata.get("reviewer") or "—"} ({cdata.get("actor_type", "human")})',
        f'Coded: {(coding.get("created") or "")[:10]}',
    ]
    pdf.text_block('   '.join(facts), size=6.5, color=SOFT)
    pdf.ln(1.5)

    abstract = data.get('abstract') or ''
    if abstract:
        pdf.label('Abstract')
        pdf.text_block(_clip(abstract, ABSTRACT_LIMIT), size=7, color=(55, 55, 55), height=3.1)
        pdf.ln(1.5)

    rows = [(f['label'], _field_display(f, values[f['id']], missing_labels), _evidence(values[f['id']]))
            for f in fields if values.get(f['id'])]
    if rows:
        pdf.label('Coding')
        pdf.set_font('DejaVu', '', 7)
        pdf.set_draw_color(*RULE)
        heading = FontFace(emphasis='BOLD', color=MUTED, fill_color=BAND, size_pt=6.5)
        field_face = FontFace(emphasis='BOLD', color=(70, 70, 70), size_pt=6.8)
        evidence_face = FontFace(emphasis='ITALICS', color=(90, 90, 90), size_pt=6.5)
        widths = (34, 58, pdf.width - 92)
        with pdf.table(col_widths=widths, width=pdf.width, line_height=3, padding=(0.8, 1.2),
                       headings_style=heading, borders_layout='HORIZONTAL_LINES', text_align='LEFT',
                       cell_fill_color=(248, 250, 247), cell_fill_mode='ROWS') as table:
            table.row(['Field', 'Answer', 'Evidence'])
            for label, answer, evidence in rows:
                row = table.row()
                row.cell(label, style=field_face)
                row.cell(answer or '—')
                row.cell(evidence, style=evidence_face)
        pdf.ln(1.5)

    summary = (cdata.get('summary') or '').strip()
    if summary:
        pdf.label('Coder summary')
        pdf.text_block(summary, size=6.8, color=(55, 55, 55), height=3)


def _uncoded(pdf, items):
    _next_page(pdf)
    pdf.start_section(f'Retained, not yet coded ({len(items)})')
    pdf.set_font('DejaVu', 'B', 10.5)
    pdf.set_text_color(*INK)
    pdf.cell(0, 6, f'Retained papers not yet coded with this taxonomy ({len(items)})', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(1)
    pdf.set_font('DejaVu', '', 7)
    pdf.set_draw_color(*RULE)
    heading = FontFace(emphasis='BOLD', color=MUTED, fill_color=BAND, size_pt=6.5)
    with pdf.table(col_widths=(8, 120, 12, pdf.width - 140), width=pdf.width, line_height=3, padding=(0.8, 1.2),
                   headings_style=heading, borders_layout='HORIZONTAL_LINES', text_align='LEFT',
                       cell_fill_color=(248, 250, 247), cell_fill_mode='ROWS') as table:
        table.row(['#', 'Title', 'Year', 'DOI / URL'])
        for index, (record, _) in enumerate(items, 1):
            data = record['data']
            table.row([str(index), _clip(data.get('title') or 'Untitled', 220), str(data.get('year') or ''),
                       _clip(data.get('doi') or data.get('url') or '', 60)])


def generate(store, rid):
    """Build the coding report PDF and return bytes.

    One page per coded paper (cover facts, abstract, a coding table that joins each
    answer with its evidence, and the coder summary); uncoded retained papers share
    one table at the end. Raises CrivoError when preconditions are not met.
    """
    if FPDF is None:
        raise CrivoError('fpdf2 is not installed. Install it with: pip install "crivo[pdf]"')

    run = store.run(rid)
    records = store.records(rid)
    taxonomies = store.taxonomies(rid)
    if not taxonomies:
        raise CrivoError('Add an article taxonomy before generating the report')

    taxonomy = taxonomies[-1]  # latest version
    definition = taxonomy['definition']
    fields = definition['fields']
    missing_labels = dict(MISSING)

    retained = [r for r in records if _is_retained(r)]
    if not retained:
        raise CrivoError('No retained records to include in the report')

    coded, uncoded = [], []
    for r in retained:
        coding = r['codings'][-1] if r.get('codings') else None
        if coding and coding['data'].get('taxonomy_id') == taxonomy['id']:
            coded.append((r, coding))
        else:
            uncoded.append((r, None))

    pdf = CodingReport(run['name'], definition['name'], definition['version'])
    human = sum(1 for _, c in coded if c['data'].get('actor_type', 'human') == 'human')
    _cover(pdf, run['name'], run['snapshot'].get('question', ''), definition, [
        (len(retained), 'retained papers'), (len(coded), 'coded with this version'),
        (human, 'human codings'), (len(coded) - human, 'agent codings'),
        (datetime.now(UTC).strftime('%Y-%m-%d'), 'generated'),
    ])
    pdf.ln(2)
    pdf.insert_toc_placeholder(_render_toc, pages=1, allow_extra_pages=True)
    pdf.fresh_page = True  # the placeholder already opened the next page

    for number, (record, coding) in enumerate(coded, 1):
        _article(pdf, number, record, coding, fields, missing_labels)
    if uncoded:
        _uncoded(pdf, uncoded)
    return bytes(pdf.output())
