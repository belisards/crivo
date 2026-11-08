"""Conservative deduplication: exact DOI, or title+year without DOI conflict."""
import re
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import unquote

def doi(value):
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", unquote(str(value or '')).strip().lower()).strip()

def title(value):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', value).casefold()))

def classify(a, b):
    da, db = doi(a.get('doi')), doi(b.get('doi'))
    ta, tb = title(a['title']), title(b['title'])
    if da and db and da == db:
        return 'exact_doi'
    same_year = a.get('year') and str(a.get('year')) == str(b.get('year'))
    if len(ta) >= 20 and ta == tb and same_year and not (da and db and da != db):
        return 'exact_title_year'
    if len(ta) >= 20 and len(tb) >= 20 and SequenceMatcher(None, ta, tb).ratio() >= .9:
        return 'candidate'
    return None
