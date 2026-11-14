"""Optional local Poppler adapter. Extracted text is a reading aid, never review evidence."""

import hashlib
import shutil
import subprocess
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

from .errors import CrivoError

MAX_TEXT = 4_000_000


class PDFText:
    """Bounded, in-memory cache; original PDFs and review storage are never modified."""

    def __init__(self):
        self.cache = OrderedDict()
        self.lock = threading.Lock()

    def extract(self, content):
        key = hashlib.sha256(content).hexdigest()
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            binary = shutil.which('pdftotext')
            if not binary:
                raise CrivoError('Text extraction is unavailable. Open the original PDF instead.')
            try:
                with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as output:
                    source = Path(tmp) / 'source.pdf'
                    source.write_bytes(content)
                    result = subprocess.run(
                        [binary, '-enc', 'UTF-8', '-eol', 'unix', str(source), '-'],
                        stdout=output,
                        stderr=subprocess.PIPE,
                        timeout=30,
                        check=False,
                    )
                    if result.returncode:
                        raise CrivoError('This PDF could not be converted to text. Open the original PDF instead.')
                    output.seek(0)
                    text = output.read(MAX_TEXT + 1)
            except subprocess.TimeoutExpired:
                raise CrivoError('Text extraction took too long. Open the original PDF instead.') from None
            except OSError:
                raise CrivoError('Text extraction is unavailable. Open the original PDF instead.') from None
            if len(text) > MAX_TEXT:
                raise CrivoError('This document is too large for the text reader. Open the original PDF instead.')
            chunks = text.decode('utf-8', errors='replace').split('\f')
            if chunks and not chunks[-1].strip():
                chunks.pop()
            pages = [{'number': index + 1, 'text': page.strip()} for index, page in enumerate(chunks)]
            response = {
                'source_sha256': key,
                'extractor': 'Poppler pdftotext',
                'pages': pages,
                'status': 'ready' if any(p['text'] for p in pages) else 'no_text',
            }
            self.cache[key] = response
            while len(self.cache) > 8:
                self.cache.popitem(last=False)
            return response
