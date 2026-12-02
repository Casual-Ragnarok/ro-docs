"""Check generated wiki links, anchors, source hashes, and code blocks."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / 'docs/01-developer/01-docs/rathena'


class Document(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.codes = [], [], []
        self.tables, self.table_codes = [], []
        self.in_table = self.in_table_code = False
        self.pre = False
        self.feed(path.read_text(encoding='utf-8'))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        for name in ('href', 'src'):
            if name in attrs:
                self.links.append(attrs[name])
        if tag == 'pre':
            self.pre = True
            self.codes.append('')
        if tag == 'table':
            self.in_table = True
            self.tables.append({'headers': 0, 'body': 0})
        if self.in_table and tag in ('th', 'td'):
            self.tables[-1]['headers' if tag == 'th' else 'body'] += 1
        if self.in_table and tag == 'code':
            self.in_table_code = True
            self.table_codes.append('')

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.pre = False
        if tag == 'table':
            self.in_table = False
        if tag == 'code':
            self.in_table_code = False

    def handle_data(self, data):
        if self.pre:
            self.codes[-1] += data
        if self.in_table_code:
            self.table_codes[-1] += data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    args = cli.parse_args()
    source = args.source.resolve()
    manifest = json.loads((PAGES / 'build-manifest.json').read_text(encoding='utf-8'))
    cache = {}
    def parsed(path):
        if path not in cache:
            cache[path] = Document(path)
        return cache[path]
    checked, anchors, code_count, restored, tables, table_codes = 0, 0, 0, 0, 0, 0
    from markdown_it import MarkdownIt
    markdown = MarkdownIt('commonmark', {'html': True}).enable('table')
    for page in manifest['pages']:
        raw = (source / page['source']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == page['sourceSha256'], page['source']
        output = PAGES / page['output']
        html = output.read_bytes()
        assert hashlib.sha256(html).hexdigest() == page['htmlSha256'], output
        assert '\ufffd' not in html.decode('utf-8'), output
        doc = parsed(output)
        assert len(doc.ids) == len(set(doc.ids)), ('Duplicate anchor', output)
        originals = [t.content for t in markdown.parse(raw.decode('utf-8-sig')) if t.type in ('fence', 'code_block')]
        assert doc.codes == originals, ('Code changed', output)
        code_count += len(doc.codes)
        expected_shapes, expected_codes = [], []
        source_tokens = markdown.parse(raw.decode('utf-8-sig'))
        source_lines = raw.decode('utf-8-sig').splitlines()
        for token in source_tokens:
            if token.type == 'hr':
                assert not re.match(r'^\s*[-=]{3,}[ \t]+[-=]{3,}', source_lines[token.map[0]]), ('Unconverted ASCII columns', page['source'], token.map[0] + 1)
        i = 0
        while i < len(source_tokens):
            if source_tokens[i].type != 'table_open':
                i += 1
                continue
            end = i + 1
            while source_tokens[end].type != 'table_close':
                end += 1
            block = source_tokens[i:end + 1]
            shape = {'headers': sum(t.type == 'th_open' for t in block), 'body': sum(t.type == 'td_open' for t in block)}
            if shape != {'headers': 1, 'body': 0}:
                expected_shapes.append(shape)
                expected_codes.extend(child.content for t in block if t.children for child in t.children if child.type == 'code_inline')
            i = end + 1
        assert doc.tables == expected_shapes, ('Table cells changed', output)
        assert doc.table_codes == expected_codes, ('Table syntax changed', output)
        assert all(t['body'] > 0 for t in doc.tables), ('Empty table', output)
        restored += page['restoredSectionHeadings']
        tables += len(doc.tables)
        table_codes += len(doc.table_codes)
        original_ids = re.findall(r'^<a id="([^"]+)"></a>', raw.decode('utf-8-sig'), re.M)
        assert set(original_ids) <= set(doc.ids), ('Lost source anchors', output)
        for link in doc.links:
            address = urlsplit(link)
            if address.scheme or address.netloc:
                continue
            target = (output.parent / unquote(address.path)).resolve() if address.path else output
            assert target.exists(), (output, link)
            if address.fragment and target.suffix == '.html':
                assert unquote(address.fragment) in parsed(target).ids, ('Missing anchor', output, link)
                anchors += 1
            checked += 1
    for asset in manifest['assets']:
        original = source / asset['path']
        copied = PAGES / asset['path']
        assert original.read_bytes() == copied.read_bytes(), ('Asset changed', asset['path'])
        assert hashlib.sha256(copied.read_bytes()).hexdigest() == asset['sha256']
    search = json.loads((PAGES / 'search-index.json').read_text(encoding='utf-8'))
    for item in search:
        location = urlsplit(item['url'])
        assert unquote(location.fragment) in parsed(PAGES / location.path).ids, item['url']
    report = {'pages': len(manifest['pages']), 'assets': len(manifest['assets']), 'links': checked, 'anchorLinks': anchors, 'searchSections': len(search), 'unchangedCodeBlocks': code_count, 'restoredSectionHeadings': restored, 'dataTables': tables, 'unchangedTableCodeValues': table_codes, 'emptyTables': 0, 'encoding': 'UTF-8'}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
