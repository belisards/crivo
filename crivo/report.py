"""PDF coding report: compiles retained records with their taxonomy coding and evidence."""

import os
from datetime import UTC, datetime
from pathlib import Path

from .errors import CrivoError
from .taxonomy import MISSING

try:
    from fpdf import FPDF
except ImportError:
    FPDF = None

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


class CodingReport(FPDF if FPDF else object):
    """A4 PDF with header/footer, DejaVu Sans font, and project metadata."""

    def __init__(self, project_name, taxonomy_name, taxonomy_version):
        if FPDF is None:
            raise CrivoError('fpdf2 is not installed. Install it with: pip install "crivo[pdf]"')
        super().__init__(orientation='P', unit='mm', format='A4')
        _add_fonts(self)
        self.set_auto_page_break(auto=True, margin=20)
        self.project_name = project_name
        self.taxonomy_label = f'{taxonomy_name} v{taxonomy_version}'

    def header(self):
        if self.page_no() == 1:
            return  # Cover page has its own layout.
        self.set_font('DejaVu', 'I', 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, f'{self.project_name}  —  {self.taxonomy_label}', align='L')
        self.ln(8)

    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-15)
        self.set_font('DejaVu', 'I', 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, str(self.page_no()), align='C')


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
    # multi
    return ', '.join(labels.get(v, v) for v in answer.get('values', []))


def _render_toc(pdf, outline):
    pdf.set_x(pdf.l_margin)
    pdf.set_font('DejaVu', 'B', 14)
    pdf.set_text_color(30, 30, 30)
    pdf.cell(0, 10, 'Table of Contents', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(2)
    pdf.set_font('DejaVu', '', 9)
    width = pdf.w - pdf.l_margin - pdf.r_margin
    for section in outline:
        title = section.name[:90] + ('...' if len(section.name) > 90 else '')
        pdf.cell(width - 14, 5, title, link=pdf.add_link(page=section.page_number))
        pdf.cell(14, 5, str(section.page_number), align='R', new_x='LMARGIN', new_y='NEXT')


def generate(store, rid):
    """Build the coding report PDF and return bytes.

    Raises CrivoError when preconditions are not met (no taxonomy, no retained records,
    fpdf2 missing).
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

    # Separate coded (with this taxonomy version) from uncoded.
    coded_records = []
    uncoded_records = []
    for r in retained:
        coding = r['codings'][-1] if r.get('codings') else None
        if coding and coding['data'].get('taxonomy_id') == taxonomy['id']:
            coded_records.append((r, coding))
        else:
            uncoded_records.append((r, None))

    project_name = run['name']
    question = run['snapshot'].get('question', '')
    now = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')

    pdf = CodingReport(project_name, definition['name'], definition['version'])

    # --- Cover page ---
    pdf.add_page()
    pdf.ln(50)
    pdf.set_font('DejaVu', 'B', 22)
    pdf.set_text_color(30, 30, 30)
    pdf.multi_cell(0, 12, project_name, align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(4)
    pdf.set_font('DejaVu', '', 11)
    pdf.set_text_color(80, 80, 80)
    pdf.multi_cell(0, 7, 'Coding Report', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(10)
    if question:
        pdf.set_font('DejaVu', 'I', 10)
        pdf.set_text_color(60, 60, 60)
        pdf.multi_cell(0, 6, question, align='C', new_x='LMARGIN', new_y='NEXT')
        pdf.ln(8)
    pdf.set_font('DejaVu', '', 9)
    pdf.set_text_color(100, 100, 100)
    lines = [
        f'Taxonomy: {definition["name"]} v{definition["version"]}',
        f'Retained records: {len(retained)}',
        f'Coded with this version: {len(coded_records)}',
        f'Generated: {now}',
    ]
    for line in lines:
        pdf.cell(0, 6, line, align='C', new_x='LMARGIN', new_y='NEXT')

    all_items = coded_records + uncoded_records
    # --- Table of contents: fpdf2 fills it after the record pages exist ---
    pdf.add_page()
    pdf.insert_toc_placeholder(_render_toc, pages=1, allow_extra_pages=True)


    for record, coding in all_items:
        data = record['data']
        title = data.get('title', 'Untitled')

        pdf.add_page()
        pdf.start_section(title[:200])

        # --- Record header ---
        pdf.set_font('DejaVu', 'B', 12)
        pdf.set_text_color(30, 30, 30)
        pdf.multi_cell(0, 7, title, new_x='LMARGIN', new_y='NEXT')
        pdf.ln(1)

        # Authors, year, DOI/URL
        meta_parts = []
        if data.get('authors'):
            meta_parts.append(data['authors'])
        if data.get('year'):
            meta_parts.append(str(data['year']))
        pdf.set_font('DejaVu', '', 8)
        pdf.set_text_color(80, 80, 80)
        if meta_parts:
            pdf.multi_cell(0, 5, ' — '.join(meta_parts), new_x='LMARGIN', new_y='NEXT')
        doi_url = data.get('doi') or data.get('url')
        if doi_url:
            pdf.set_text_color(50, 80, 140)
            pdf.multi_cell(0, 5, doi_url, new_x='LMARGIN', new_y='NEXT')
        pdf.ln(3)

        # --- Abstract ---
        abstract = data.get('abstract', '')
        if abstract:
            pdf.set_font('DejaVu', 'B', 9)
            pdf.set_text_color(30, 30, 30)
            pdf.cell(0, 6, 'Abstract', new_x='LMARGIN', new_y='NEXT')
            pdf.set_font('DejaVu', '', 8)
            pdf.set_text_color(50, 50, 50)
            pdf.multi_cell(0, 4.5, abstract, new_x='LMARGIN', new_y='NEXT')
            pdf.ln(4)

        if coding is None:
            pdf.set_font('DejaVu', 'I', 9)
            pdf.set_text_color(120, 120, 120)
            pdf.cell(0, 6, 'Not yet coded with this taxonomy version.', new_x='LMARGIN', new_y='NEXT')
            continue

        coding_data = coding['data']

        # --- Coding table ---
        pdf.set_font('DejaVu', 'B', 9)
        pdf.set_text_color(30, 30, 30)
        basis_label = 'Full text' if coding_data.get('basis') == 'full_text' else 'Abstract'
        pdf.cell(0, 6, f'Coding  (basis: {basis_label})', new_x='LMARGIN', new_y='NEXT')
        pdf.ln(1)

        values = coding_data.get('values', {})
        for field in fields:
            answer = values.get(field['id'])
            if not answer:
                continue

            display = _field_display(field, answer, missing_labels)

            # Field label (bold) + value
            pdf.set_font('DejaVu', 'B', 8)
            pdf.set_text_color(50, 50, 50)
            label_w = pdf.get_string_width(field['label'] + ':  ') + 2
            pdf.cell(label_w, 5, field['label'] + ':')
            pdf.set_font('DejaVu', '', 8)
            pdf.set_text_color(30, 30, 30)
            remaining = pdf.w - pdf.l_margin - pdf.r_margin - label_w
            # If the value is long, wrap it.
            if pdf.get_string_width(display) > remaining:
                pdf.ln(5)
                pdf.multi_cell(0, 4.5, display, new_x='LMARGIN', new_y='NEXT')
            else:
                pdf.cell(0, 5, display, new_x='LMARGIN', new_y='NEXT')

        pdf.ln(3)

        # --- Evidence per field ---
        has_evidence = False
        for field in fields:
            answer = values.get(field['id'])
            if not answer:
                continue
            quote = answer.get('quote', '').strip()
            location = answer.get('location', '').strip()
            note = answer.get('note', '').strip()
            if not quote and not location and not note:
                continue

            if not has_evidence:
                pdf.set_font('DejaVu', 'B', 9)
                pdf.set_text_color(30, 30, 30)
                pdf.cell(0, 6, 'Evidence', new_x='LMARGIN', new_y='NEXT')
                pdf.ln(1)
                has_evidence = True

            pdf.set_font('DejaVu', 'B', 8)
            pdf.set_text_color(70, 70, 70)
            pdf.cell(0, 5, field['label'], new_x='LMARGIN', new_y='NEXT')

            if quote:
                pdf.set_x(pdf.l_margin + 5)
                pdf.set_font('DejaVu', 'I', 8)
                pdf.set_text_color(60, 60, 60)
                pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin - 5, 4.5, f'"{quote}"', new_x='LMARGIN', new_y='NEXT')

            if location:
                pdf.set_x(pdf.l_margin + 5)
                pdf.set_font('DejaVu', '', 7)
                pdf.set_text_color(100, 100, 100)
                pdf.cell(0, 4, f'Location: {location}', new_x='LMARGIN', new_y='NEXT')

            if note:
                pdf.set_x(pdf.l_margin + 5)
                pdf.set_font('DejaVu', '', 7)
                pdf.set_text_color(100, 100, 100)
                pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin - 5, 4, f'Note: {note}', new_x='LMARGIN', new_y='NEXT')

            pdf.ln(1)

        # --- Summary & metadata ---
        pdf.ln(2)
        pdf.set_draw_color(200, 200, 200)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2)
        pdf.set_font('DejaVu', '', 7)
        pdf.set_text_color(100, 100, 100)
        reviewer = coding_data.get('reviewer', '')
        actor = coding_data.get('actor_type', 'human')
        summary = coding_data.get('summary', '')
        created = coding.get('created', '')
        meta_lines = []
        if reviewer:
            meta_lines.append(f'Reviewer: {reviewer} ({actor})')
        if summary:
            meta_lines.append(f'Summary: {summary}')
        if created:
            meta_lines.append(f'Coded: {created}')
        for line in meta_lines:
            pdf.multi_cell(0, 4, line, new_x='LMARGIN', new_y='NEXT')

    return pdf.output()
