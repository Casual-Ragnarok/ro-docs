/* Progressive search and collapsible wiki navigation; the article is static HTML. */
(() => {
  const library = document.querySelector('.ra-library-panel');
  const toc = document.querySelector('.ra-toc-panel');
  const mobile = matchMedia('(max-width:760px)');
  const tablet = matchMedia('(max-width:1199px)');
  const adapt = () => { library.open = !mobile.matches; toc.open = !tablet.matches; };
  adapt();
  mobile.addEventListener('change', adapt);
  tablet.addEventListener('change', adapt);

  // Leave every source anchor in place; filtering only changes the side directory.
  const tocInput = document.querySelector('#ra-toc-search');
  const tocRows = [...document.querySelectorAll('#ra-toc-list > li')];
  tocInput.addEventListener('input', () => {
    const q = tocInput.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const row of tocRows) {
      row.hidden = !row.textContent.toLocaleLowerCase().includes(q);
      if (!row.hidden) count++;
    }
    document.querySelector('.ra-toc-count').textContent = `${count} 个章节${q ? '匹配' : ''}`;
  });
  document.querySelector('#ra-toc-list').addEventListener('click', event => {
    if (event.target.closest('a') && tablet.matches) toc.open = false;
  });

  const searchInput = document.querySelector('#ra-library-search');
  const status = document.querySelector('#ra-search-status');
  const results = document.querySelector('#ra-search-results');
  const indexUrl = new URL(document.body.dataset.searchIndex, document.baseURI);
  let cachedIndex, searchTimer, revision = 0;
  const getIndex = () => cachedIndex ||= fetch(indexUrl).then(response => {
    if (!response.ok) throw new Error('Search index unavailable');
    return response.json();
  }).catch(error => { cachedIndex = null; throw error; });
  const docLinks = [...document.querySelectorAll('.ra-doc-link')];
  const groups = [...document.querySelectorAll('.ra-doc-group')];
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    const version = ++revision;
    const query = searchInput.value.trim().toLocaleLowerCase();
    const words = query.split(/\s+/).filter(Boolean);
    let titles = 0;
    for (const link of docLinks) {
      link.parentElement.hidden = !words.every(word => link.textContent.toLocaleLowerCase().includes(word));
      if (!link.parentElement.hidden) titles++;
    }
    for (const group of groups) group.hidden = !group.querySelector('li:not([hidden])');
    results.replaceChildren();
    results.hidden = !query;
    status.textContent = query ? `${titles} 篇标题匹配，正在检索正文…` : '';
    if (!query) return;
    searchTimer = setTimeout(async () => {
      try {
        const index = await getIndex();
        if (version !== revision) return;
        const matches = index.filter(entry => {
          const searchable = `${entry.title}\n${entry.heading}\n${entry.text}`.toLocaleLowerCase();
          return words.every(word => searchable.includes(word));
        });
        const score = entry => {
          const heading = entry.heading.toLocaleLowerCase();
          if (heading === query) return 100;
          if (heading.startsWith(query)) return 80;
          if (heading.includes(query)) return 60;
          return words.every(word => heading.includes(word)) ? 40 : 0;
        };
        matches.sort((a, b) => score(b) - score(a));
        status.textContent = `${titles} 篇标题匹配 · ${matches.length} 处正文匹配${matches.length > 30 ? '（显示前 30 条）' : ''}`;
        for (const entry of matches.slice(0, 30)) {
          const link = document.createElement('a');
          link.className = 'ra-search-result';
          link.href = new URL(entry.url, indexUrl).href;
          const heading = document.createElement('strong');
          heading.textContent = entry.heading;
          const title = document.createElement('small');
          title.textContent = entry.title;
          const excerpt = document.createElement('p');
          const start = Math.max(0, entry.text.toLocaleLowerCase().indexOf(words[0]) - 24);
          excerpt.textContent = (start ? '…' : '') + entry.text.slice(start, start + 110).replace(/\s+/g, ' ') + '…';
          link.append(heading, title, excerpt);
          results.append(link);
        }
      } catch {
        if (version === revision) status.textContent = `${titles} 篇标题匹配；正文索引暂不可用，可用浏览器查找（Ctrl+F / ⌘F）。`;
      }
    }, 180);
  });

  const markHash = () => {
    for (const row of tocRows) {
      const a = row.querySelector('a');
      if (a.hash === location.hash && location.hash) a.setAttribute('aria-current', 'location');
      else a.removeAttribute('aria-current');
    }
  };
  addEventListener('hashchange', markHash);
  markHash();
})();
