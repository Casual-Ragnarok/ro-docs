"""Build static wiki pages. pip install -r tools/requirements-docs.txt"""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
from urllib.parse import unquote, urlsplit, urlunsplit

from rathena_markdown import make_parser, parse_reference

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'docs/01-developer/01-docs/rathena'
parser = make_parser()
esc = html.escape


def relative(target, current):
    return os.path.relpath(target, current.parent).replace('\\', '/')


def plain(token):
    if token.children:
        return ''.join(child.content if child.type in ('text', 'code_inline', 'image') else ' ' if child.type in ('softbreak', 'hardbreak') else '' for child in token.children)
    return token.content


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path, help='Directory containing translated rAthena Markdown')
    args = cli.parse_args()
    source = args.source.resolve()
    index = (source / 'README.md').read_text(encoding='utf-8-sig')
    documents = [{'source': 'README.md', 'title': 'rAthena 中文开发文档', 'group': '文档总览'}]
    group = ''
    for line in index.splitlines():
        if line.startswith('## '):
            group = line[3:]
        match = re.match(r'- \[([^]]+)\]\(([^)]+\.md)\)', line)
        if match:
            documents.append({'source': match[2], 'title': match[1], 'group': group})
    assert len(documents) == 34, 'Review index changes before publishing'
    for doc in documents:
        p = Path(doc['source'])
        doc['output'] = (p.parent / ('index.html' if p.name == 'README.md' else p.stem.removesuffix('_ch') + '.html')).as_posix()
    outputs = {doc['source']: doc['output'] for doc in documents}
    DEST.mkdir(parents=True, exist_ok=True)
    assets = []
    for asset in sorted(source.rglob('*')):
        if not asset.is_file() or asset.relative_to(source).as_posix() in outputs:
            continue
        target = DEST / asset.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(asset, target)
        assets.append({'path': asset.relative_to(source).as_posix(), 'sha256': hashlib.sha256(asset.read_bytes()).hexdigest()})

    def rewrite(url, current):
        parts = urlsplit(url)
        if parts.scheme or parts.netloc or not parts.path:
            return url
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(current['source']), unquote(parts.path)))
        mapped = outputs.get(resolved)
        if mapped:
            path = posixpath.relpath(mapped, posixpath.dirname(current['output']) or '.')
            return urlunsplit(('', '', path, parts.query, parts.fragment))
        if resolved in ('yaml/db', 'yaml/sql'):
            # GitHub Pages has no directory listing: point to the complete file table.
            anchor = 'yaml-注释头分类' if resolved.endswith('/db') else 'sql-模板分类'
            return urlunsplit(('', '', 'index.html', parts.query, anchor))
        return url

    search_sections, manifest = [], []
    for number, doc in enumerate(documents):
        raw = (source / doc['source']).read_bytes()
        text = raw.decode('utf-8-sig')
        assert '\ufffd' not in text, doc['source']
        tokens, section_boxes = parse_reference(parser, text)
        lines = text.splitlines()
        ids = set(re.findall(r'\bid="([^"]+)"', text))
        headings, section = [], None
        for i, token in enumerate(tokens):
            if token.type in ('link_open', 'image'):
                attr = 'href' if token.type == 'link_open' else 'src'
                if value := token.attrGet(attr):
                    token.attrSet(attr, rewrite(value, doc))
            if token.children:
                for child in token.children:
                    if child.type in ('link_open', 'image'):
                        attr = 'href' if child.type == 'link_open' else 'src'
                        child.attrSet(attr, rewrite(child.attrGet(attr) or '', doc))
            if token.type == 'heading_open':
                label = plain(tokens[i + 1])
                prior = '\n'.join(lines[max(0, token.map[0] - 3):token.map[0]])
                explicit = re.search(r'<a id="([^"]+)"></a>\s*$', prior)
                if explicit:
                    anchor = explicit[1]
                else:
                    base = re.sub(r'[^\w-]+', '-', label.lower()).strip('-') or 'section'
                    anchor, suffix = base, 1
                    while anchor in ids:
                        suffix += 1
                        anchor = f'{base}-{suffix}'
                    ids.add(anchor)
                    token.attrSet('id', anchor)
                level = int(token.tag[1])
                if level > 1:
                    headings.append({'label': label, 'anchor': anchor, 'level': level})
                section = {'title': doc['title'], 'heading': label, 'url': doc['output'] + '#' + anchor, 'text': ''}
                search_sections.append(section)
            elif token.type in ('inline', 'fence', 'code_block') and section is not None:
                section['text'] += plain(token) + '\n'
        rendered = parser.renderer.render(tokens, parser.options, {})
        # Raw HTML anchors and inline formatting are preserved by the renderer.
        page_file = DEST / doc['output']
        page_file.parent.mkdir(parents=True, exist_ok=True)
        theme = relative(ROOT / 'docs/casualro', page_file)
        home = relative(ROOT / 'docs/index.html', page_file)
        wiki = relative(DEST / 'index.html', page_file)
        library = relative(DEST / 'search-index.json', page_file)
        sidebar = ''
        previous_group = None
        for entry in documents:
            if entry['group'] != previous_group:
                if previous_group is not None:
                    sidebar += '</ul></section>'
                sidebar += f'<section class="ra-doc-group"><h3>{esc(entry["group"])}</h3><ul>'
                previous_group = entry['group']
            url = relative(DEST / entry['output'], page_file)
            current = ' aria-current="page"' if entry is doc else ''
            sidebar += f'<li><a class="ra-doc-link" href="{esc(url)}"{current}>{esc(entry["title"])}</a></li>'
        sidebar += '</ul></section>'
        toc = ''.join(f'<li class="ra-toc-level-{h["level"]}"><a href="#{esc(h["anchor"])}">{esc(h["label"])}</a></li>' for h in headings)
        adjacent = ''
        for offset, label in [(-1, '上一篇'), (1, '下一篇')]:
            if 0 <= number + offset < len(documents):
                other = documents[number + offset]
                adjacent += f'<a href="{esc(relative(DEST / other["output"], page_file))}"><small>{label}</small>{esc(other["title"])}</a>'
        output = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(doc['title'])}，随缘仙境 rAthena 中文开发文档。">
<title>{esc(doc['title'])} · 随缘仙境</title>
<link rel="icon" href="{theme}/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="https://repos.casualro.top/shared/catalog.css">
<link rel="stylesheet" href="https://repos.casualro.top/shared/site.css">
<link rel="stylesheet" href="{theme}/rathena.css?v=20261202-format1">
<script defer src="{theme}/rathena.js?v=20261202"></script>
<script defer data-site="docs" src="https://repos.casualro.top/shared/site.js"></script>
</head>
<body class="ra-page" data-search-index="{library}">
<header><a class="skip" href="#content">跳到文档正文</a><div class="nav-wrap">
<a class="brand" href="{home}"><span class="brand-mark" aria-hidden="true">✿</span><span>随缘仙境<small>CASUAL RAGNAROK</small></span></a>
<nav aria-label="主导航"><a href="https://www.casualro.top/">首页</a><a href="https://npc.casualro.top/">NPC 索引</a><a href="https://store.casualro.top/">脚本商城</a><a href="{home}" aria-current="page">文档资料</a><a href="https://grf.casualro.top/">补丁下载</a></nav>
</div></header>
<main class="ra-layout">
<aside class="ra-library" aria-label="rAthena 文档导航"><details class="ra-library-panel" open>
<summary>rAthena 文档 <span aria-hidden="true">⌄</span></summary><div class="ra-library-content">
<label class="ra-search-label" for="ra-library-search">搜索全部文档</label>
<input id="ra-library-search" type="search" placeholder="标题、命令或正文" autocomplete="off" aria-controls="ra-doc-list ra-search-results">
<p id="ra-search-status" class="ra-search-status" role="status" aria-live="polite"></p>
<div id="ra-search-results" hidden></div><div id="ra-doc-list">{sidebar}</div>
</div></details></aside>
<div class="ra-reading-column"><nav class="ra-breadcrumb" aria-label="当前位置"><a href="{home}">文档资料</a><span aria-hidden="true">/</span><a href="{home}?category=rathena">rAthena 文档</a><span aria-hidden="true">/</span><a href="{wiki}">{esc(doc['group'])}</a></nav>
<article class="ra-article" id="content" tabindex="-1">{rendered}</article>
<nav class="ra-adjacent" aria-label="相邻文档">{adjacent}</nav>
<a class="ra-back-top" href="#content">↑ 返回顶部</a></div>
<aside class="ra-toc" aria-label="当前页面目录"><details class="ra-toc-panel" open><summary>本页目录 <span aria-hidden="true">⌄</span></summary><div class="ra-toc-content">
<label class="sr-only" for="ra-toc-search">筛选本页章节</label><input id="ra-toc-search" type="search" placeholder="查找本页章节 / 命令" aria-controls="ra-toc-list">
<p class="ra-toc-count" role="status" aria-live="polite">{len(headings)} 个章节</p><ul id="ra-toc-list">{toc}</ul>
</div></details></aside>
</main><footer id="footer"></footer>
</body></html>
'''
        page_file.write_text(output, encoding='utf-8', newline='\n')
        manifest.append({**doc, 'sourceSha256': hashlib.sha256(raw).hexdigest(), 'htmlSha256': hashlib.sha256(output.encode()).hexdigest(), 'headings': len(headings), 'restoredSectionHeadings': section_boxes})
    (DEST / 'search-index.json').write_text(json.dumps(search_sections, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    (DEST / 'build-manifest.json').write_text(json.dumps({'pages': manifest, 'assets': assets}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    catalog_file = ROOT / 'docs/index.html'
    catalog = catalog_file.read_text(encoding='utf-8')
    rows = []
    for doc in documents:
        rows.append(f'<tr><td>⭐⭐⭐⭐⭐</td><td>{esc(doc["group"])}</td><td>{esc(doc["title"])}</td><td>rAthena 中文文档 · {esc(doc["group"])}，支持章节导航与正文检索。</td><td><a href="01-developer/01-docs/rathena/{doc["output"]}">查看文档</a></td></tr>')
    section = '<!-- rathena-catalog:start -->\n<h3>rAthena 文档</h3>\n<table><thead><tr><th>推荐度</th><th>分类</th><th>名称</th><th>描述</th><th>Link</th></tr></thead><tbody>\n' + '\n'.join(rows) + '\n</tbody></table>\n<!-- rathena-catalog:end -->'
    if '<!-- rathena-catalog:start -->' in catalog:
        catalog = re.sub(r'<!-- rathena-catalog:start -->.*?<!-- rathena-catalog:end -->', lambda _: section, catalog, flags=re.S)
    else:
        catalog = catalog.replace('<div id="catalog-source">', '<div id="catalog-source">\n' + section, 1)
    catalog_file.write_text(catalog, encoding='utf-8', newline='\n')
    print(f'Generated {len(documents)} HTML pages, {len(search_sections)} search sections; copied {len(assets)} original assets.')


if __name__ == '__main__':
    main()
