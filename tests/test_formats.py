"""Offline export parsers: RIS, Scopus CSV, Web of Science tab/plain text and Crivo JSON."""

import unittest
from pathlib import Path

from crivo.core import validate_record
from crivo.formats import FORMATS, detect, parse

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'formats'
FILES = {
    'ris': 'sample.ris',
    'scopus-csv': 'scopus.csv',
    'wos-tab': 'wos.txt',
    'wos-plain': 'wos-plain.txt',
    'crivo-json': 'crivo.json',
}
KEYS = {'title', 'abstract', 'authors', 'year', 'doi', 'url', 'source_id', 'source_database', 'type', 'language', 'venue', 'raw'}


def fixture(fmt):
    return (FIXTURES / FILES[fmt]).read_bytes()


class Formats(unittest.TestCase):
    def test_every_fixture_parses_into_valid_records(self):
        self.assertEqual(set(FORMATS), set(FILES))
        for fmt in FORMATS:
            with self.subTest(fmt=fmt):
                records = parse(fmt, fixture(fmt))
                self.assertEqual(len(records), 2)
                for rec in records:
                    validate_record(rec)
                    if fmt != 'crivo-json':
                        self.assertLessEqual(KEYS, set(rec))
                        self.assertTrue(all(isinstance(v, str) for v in rec['raw'].values()))

    def test_detect(self):
        for fmt in FORMATS:
            with self.subTest(fmt=fmt):
                self.assertEqual(detect(fixture(fmt)), fmt)
        self.assertEqual(detect(fixture('wos-tab').decode('utf-8-sig').encode('utf-16')), 'wos-tab')
        self.assertIsNone(detect(b'just some text\n'))
        self.assertIsNone(detect(b''))
        self.assertIsNone(detect(b'\xff\xfe\x00\xd8'))

    def test_ris(self):
        a, b = parse('ris', fixture('ris'))
        self.assertEqual(a['title'], 'Moderação de conteúdo em plataformas digitais: um estudo exploratório')
        self.assertEqual(a['authors'], 'Silva, Ana; Souza, João Pedro')
        self.assertEqual(
            (a['year'], a['doi'], a['venue'], a['type'], a['language']),
            ('2023', '10.1590/example.2023.001', 'Revista Brasileira de Comunicação', 'JOUR', 'Portuguese'),
        )
        self.assertEqual((a['source_id'], a['source_database']), ('2-s2.0-85100000001', 'scopus'))
        self.assertEqual(a['keywords'], 'moderação; plataformas')
        self.assertEqual(a['raw']['KW'], 'moderação\nplataformas')
        self.assertEqual(
            (b['title'], b['authors'], b['year'], b['abstract'], b['venue']),
            ('Desinformación y redes sociales en América Latina', 'García, María', '2021', '', 'Actas del Congreso'),
        )
        self.assertEqual((b['source_id'], b['source_database']), ('WOS:000600000000002', 'wos'))

    def test_scopus_csv(self):
        a, b = parse('scopus-csv', fixture('scopus-csv'))
        self.assertEqual(a['title'], 'Moderação de conteúdo em plataformas digitais')
        self.assertEqual(a['authors'], 'Silva A.; Souza J.P.')
        self.assertEqual(a['abstract'], 'Invented abstract, with a comma and a "quoted" word. Second line.')
        self.assertEqual(
            (a['source_id'], a['source_database'], a['venue'], a['type']),
            ('2-s2.0-85100000001', 'scopus', 'Revista Brasileira de Comunicação', 'Article'),
        )
        self.assertEqual(a['raw']['Author full names'], 'Silva, Ana; Souza, João Pedro')
        self.assertIn('Authors', a['raw'])
        self.assertEqual((b['abstract'], b['doi'], b['language']), ('', '', 'Spanish'))
        self.assertEqual(b['raw']['Abstract'], '[No abstract available]')

    def test_wos_tab_with_scielo_and_utf16(self):
        for data in (
            fixture('wos-tab'),
            fixture('wos-tab').decode('utf-8-sig').encode('utf-16-le'),
            fixture('wos-tab').decode('utf-8-sig').encode('utf-16'),
        ):
            a, b = parse('wos-tab', data)
            self.assertEqual(a['title'], 'Moderação de conteúdo em plataformas digitais')
            self.assertEqual(a['authors'], 'Silva, Ana; Souza, Joao Pedro')
            self.assertEqual(a['abstract'], 'Invented abstract with "quotes" inside.')
            self.assertEqual(
                (a['source_id'], a['source_database'], a['venue'], a['doi']),
                ('WOS:000600000000001', 'wos', 'REVISTA BRASILEIRA DE COMUNICACAO', '10.1590/example.2023.001'),
            )
            self.assertEqual(
                (b['source_id'], b['source_database'], b['abstract'], b['language']),
                ('SCIELO:S0102-69092021000100001', 'scielo_ci', '', 'Spanish'),
            )
            self.assertNotIn('', a['raw'])

    def test_wos_plain(self):
        a, b = parse('wos-plain', fixture('wos-plain'))
        self.assertEqual(a['title'], 'Moderação de conteúdo em plataformas digitais: um estudo exploratório')
        self.assertEqual(a['authors'], 'Silva, Ana; Souza, Joao Pedro')
        self.assertEqual(a['raw']['AU'], 'Silva, A; Souza, JP')
        self.assertEqual(a['abstract'], 'Invented abstract that spans two lines.')
        self.assertEqual((a['year'], a['source_database'], a['type']), ('2023', 'wos', 'Article'))
        self.assertEqual((b['authors'], b['abstract'], b['source_database'], b['type']), ('García, M', '', 'scielo_ci', 'J'))

    def test_crivo_json_pass_through(self):
        records = parse('crivo-json', fixture('crivo-json'))
        self.assertEqual(records[0], {'title': 'Estudo sintético de importação', 'year': 2024, 'doi': '10.1234/example', 'custom': 'kept'})
        self.assertEqual(parse('crivo-json', b'[{"title": "Only"}]'), [{'title': 'Only'}])

    def test_errors(self):
        cases = {
            ('nope', b'x'): 'Unknown import format',
            ('ris', b''): 'empty',
            ('ris', b'TY  - JOUR\r\nTI  - No end\r\n'): 'no ER',
            ('ris', b'TY  - JOUR\nTI  - A\nTY  - JOUR\nTI  - B\nER  - \n'): 'line 1 has no ER',
            ('ris', b'TI  - Orphan\nER  - \n'): 'before any TY',
            ('ris', b'TY  - JOUR\nTI  - A\nER  - \nTY  - JOUR\nAU  - X\nER  - \n'): 'RIS records without title: 2',
            ('scopus-csv', b'Authors,Title,EID\nA,First,1\nB,,2\nC,Third,3\nD,  ,4\n'): 'rows without title: 3, 5',
            ('scopus-csv', b'Authors,Title\nA,T,extra\n'): 'row 2 has 3 columns',
            ('scopus-csv', b'Authors,Name\nA,T\n'): 'Title column',
            ('scopus-csv', b'Authors,Title\n'): 'no records',
            ('wos-tab', b'PT\tTI\tUT\nJ\tOk\tWOS:1\nJ\t\tWOS:2\n'): 'rows without title: 3',
            ('wos-tab', b'PT\tTI\nJ\tA\tunexpected\n'): 'row 2 has 3 columns',
            ('wos-tab', b'Title,Authors\nA,B\n'): 'header',
            ('wos-plain', b'PT J\nTI Unterminated\n'): 'no ER',
            ('wos-plain', b'PT J\nAU X\nER\nEF\n'): 'records without title: 1',
            ('wos-plain', b'   stray continuation\n'): 'continuation outside',
            ('crivo-json', b'{"records": 3}'): 'array of records',
            ('crivo-json', b'[{"title": "ok"}, {"title": ""}, 4]'): 'not objects: 3',
            ('crivo-json', b'[{"title": "ok"}, {"title": " "}]'): 'without title: 2',
            ('crivo-json', b'[{"title": '): 'Malformed JSON',
            ('ris', b'\xff\xfe\x00\xd8'): 'not valid',
            ('ris', b'TY  - JOUR\n\xe9\n'): 're-export it as UTF-8',
        }
        for (fmt, data), message in cases.items():
            with self.subTest(fmt=fmt, data=data), self.assertRaises(ValueError) as caught:
                parse(fmt, data)
            self.assertIn(message, str(caught.exception))

    def test_tolerates_trailing_tabs_and_quotes_in_wos_tab(self):
        (rec,) = parse('wos-tab', b'PT\tTI\tAB\tPY\tUT\t\t\nJ\t"Quoted" title\tAbs\t2020\tWOS:9\t\t\n\n')
        self.assertEqual((rec['title'], rec['abstract'], rec['year'], rec['source_id']), ('"Quoted" title', 'Abs', '2020', 'WOS:9'))


if __name__ == '__main__':
    unittest.main()
