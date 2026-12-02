"""Preserve reference content while giving legacy ASCII headings HTML semantics."""
import re

from markdown_it import MarkdownIt
from markdown_it.token import Token


def normalize_lists(text):
    """Repair translated list punctuation outside fenced examples only."""
    output, fence = [], None
    for line in text.splitlines(keepends=True):
        marker = re.match(r'^\s*(`{3,}|~{3,})', line)
        if marker:
            if fence is None:
                fence = marker[1][0]
            elif marker[1][0] == fence:
                fence = None
        elif fence is None:
            line = re.sub(r'^([1-9]|1[01])[。．]\s*(?=\S)', r'\1. ', line)
        output.append(line)
    return ''.join(output)


def make_parser():
    parser = MarkdownIt('commonmark', {'html': True}).enable('table')
    parser.renderer.rules['table_open'] = lambda tokens, idx, options, env: '<div class="ra-table-scroll" tabindex="0" aria-label="表格，可横向滚动"><table>\n'
    parser.renderer.rules['table_close'] = lambda tokens, idx, options, env: '</table></div>\n'
    return parser


def parse_reference(parser, text):
    # Both repairs preserve line counts so original anchors still map correctly.
    tokens = parser.parse(normalize_lists(text))
    result, boxes, inside_group = [], 0, False
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.type == 'table_open':
            end = i + 1
            while tokens[end].type != 'table_close':
                end += 1
            table = tokens[i:end + 1]
            if sum(t.type == 'th_open' for t in table) == 1 and not any(t.type == 'td_open' for t in table):
                title = next(t for t in table if t.type == 'inline')
                title.content = re.sub(r'^(\d+(?:\.\d+)?)[。．]\s*', r'\1. ', title.content)
                title.children = parser.parseInline(title.content)[0].children
                numbered = bool(re.match(r'^\d', title.content))
                level = 2 if numbered else 3
                opening = Token('heading_open', f'h{level}', 1)
                opening.map = token.map
                opening.meta = {'legacy_section_box': True}
                closing = Token('heading_close', f'h{level}', -1)
                result.extend([opening, title, closing])
                boxes += 1
                inside_group = True
                i = end + 1
                continue
        # Existing subsection anchors and their labels remain unchanged.
        if inside_group and token.type in ('heading_open', 'heading_close') and token.tag == 'h2':
            token.tag = 'h3'
        result.append(token)
        i += 1
    return result, boxes
