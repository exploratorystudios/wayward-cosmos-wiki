(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  // Deterministic starfield: a lightweight visual echo of the seeded game.
  const canvas = $('#starfield');
  const ctx = canvas?.getContext('2d');
  let stars = [], width = 0, height = 0, seed = 424242;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const rand = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  function sizeStars() {
    if (!ctx) return;
    const ratio = Math.min(devicePixelRatio || 1, 1.5);
    width = innerWidth; height = innerHeight;
    canvas.width = Math.floor(width * ratio); canvas.height = Math.floor(height * ratio);
    canvas.style.width = `${width}px`; canvas.style.height = `${height}px`;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0); seed = 424242;
    stars = Array.from({length: Math.min(210, Math.floor(width * height / 7600))}, () => ({
      x: rand() * width, y: rand() * height, r: .25 + rand() * 1.05,
      a: .12 + rand() * .58, phase: rand() * Math.PI * 2, cyan: rand() > .88
    }));
    drawStars(0);
  }
  function drawStars(time) {
    if (!ctx) return;
    ctx.clearRect(0, 0, width, height);
    for (const star of stars) {
      const pulse = reducedMotion ? 1 : .78 + Math.sin(time * .00045 + star.phase) * .22;
      ctx.globalAlpha = star.a * pulse; ctx.fillStyle = star.cyan ? '#79ddf0' : '#dce6f2';
      ctx.fillRect(star.x, star.y, star.r, star.r);
    }
    ctx.globalAlpha = 1;
    if (!reducedMotion) requestAnimationFrame(drawStars);
  }
  sizeStars(); addEventListener('resize', sizeStars, {passive: true});

  // Responsive sidebar.
  const sidebar = $('#sidebar'), scrim = $('#sidebarScrim'), menuButton = $('#menuButton');
  const closeMenu = () => {
    sidebar?.classList.remove('open'); scrim?.classList.remove('open');
    menuButton?.setAttribute('aria-expanded', 'false'); document.body.style.overflow = '';
  };
  const openMenu = () => {
    sidebar?.classList.add('open'); scrim?.classList.add('open');
    menuButton?.setAttribute('aria-expanded', 'true'); document.body.style.overflow = 'hidden';
  };
  menuButton?.addEventListener('click', openMenu);
  $('#closeMenu')?.addEventListener('click', closeMenu);
  scrim?.addEventListener('click', closeMenu);
  $$('.primary-nav a').forEach(link => link.addEventListener('click', closeMenu));

  // Reading progress and table-of-contents tracking.
  const progress = $('#readingProgress');
  const tocLinks = $$('.toc-link');
  const headingMap = tocLinks.map(link => ({link, node: $(link.getAttribute('href'))})).filter(x => x.node);
  function onScroll() {
    const total = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    if (progress) progress.style.width = `${Math.min(100, scrollY / total * 100)}%`;
    let current = headingMap[0];
    for (const entry of headingMap) {
      if (entry.node.getBoundingClientRect().top < 150) current = entry; else break;
    }
    tocLinks.forEach(link => link.classList.toggle('visible', current?.link === link));
  }
  addEventListener('scroll', onScroll, {passive: true}); onScroll();

  // Copy controls for command and code blocks.
  $$('.code-shell').forEach(shell => {
    const button = document.createElement('button');
    button.className = 'copy-code'; button.type = 'button'; button.textContent = 'COPY';
    button.setAttribute('aria-label', 'Copy code block');
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText($('code', shell)?.textContent || '');
        button.textContent = 'COPIED'; setTimeout(() => button.textContent = 'COPY', 1200);
      } catch { button.textContent = 'SELECT'; }
    });
    shell.append(button);
  });

  // Full-text command palette.
  const modal = $('#searchModal'), input = $('#searchInput'), results = $('#searchResults'), hint = $('#searchHint');
  let index = [], selected = 0, currentResults = [];
  async function getIndex() {
    if (index.length) return index;
    try { index = await (await fetch('assets/search-index.json')).json(); }
    catch { if (hint) hint.textContent = 'SEARCH REQUIRES A LOCAL WEB SERVER'; }
    return index;
  }
  const escapeRegExp = value => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  function highlight(value, words) {
    let safe = value.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    for (const word of words) safe = safe.replace(new RegExp(`(${escapeRegExp(word)})`, 'ig'), '<mark>$1</mark>');
    return safe;
  }
  function excerpt(text, words) {
    const lower = text.toLowerCase();
    let at = Math.min(...words.map(w => { const pos = lower.indexOf(w); return pos < 0 ? Infinity : pos; }));
    if (!Number.isFinite(at)) at = 0;
    const start = Math.max(0, at - 70), end = Math.min(text.length, at + 180);
    return `${start ? '…' : ''}${text.slice(start, end)}${end < text.length ? '…' : ''}`;
  }
  function performSearch() {
    const words = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) {
      currentResults = [];
      results.innerHTML = '<div class="no-results">Enter a system, item, location, mechanic, or code module.</div>';
      hint.textContent = `TYPE TO QUERY ${index.length || 19} ARCHIVE NODES`; return;
    }
    currentResults = index.map(page => {
      const title = page.title.toLowerCase(), body = page.text.toLowerCase();
      const headings = page.headings.map(h => h.title.toLowerCase()).join(' '); let score = 0;
      for (const word of words) {
        if (!body.includes(word) && !title.includes(word) && !headings.includes(word)) return null;
        if (title.includes(word)) score += 12; if (headings.includes(word)) score += 6;
        score += Math.min(5, body.split(word).length - 1);
      }
      return {...page, score};
    }).filter(Boolean).sort((a, b) => b.score - a.score).slice(0, 12);
    selected = 0;
    hint.textContent = `${currentResults.length} MATCHING ARCHIVE NODE${currentResults.length === 1 ? '' : 'S'}`;
    results.innerHTML = currentResults.length ? currentResults.map((page, i) => `
      <a class="search-result ${i === 0 ? 'selected' : ''}" href="${page.url}">
        <div class="result-group">${page.group}</div><div class="result-title">${highlight(page.title, words)}</div>
        <div class="result-excerpt">${highlight(excerpt(page.text, words), words)}</div></a>`).join('')
      : '<div class="no-results">No archive nodes match that query.</div>';
  }
  async function openSearch() {
    modal.hidden = false; document.body.style.overflow = 'hidden';
    await getIndex(); performSearch(); requestAnimationFrame(() => input?.focus());
  }
  function closeSearch() { modal.hidden = true; input.value = ''; document.body.style.overflow = ''; }
  $$('.search-trigger').forEach(button => button.addEventListener('click', openSearch));
  $$('[data-close-search]').forEach(node => node.addEventListener('click', closeSearch));
  input?.addEventListener('input', performSearch);
  input?.addEventListener('keydown', event => {
    if (!currentResults.length) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      selected = (selected + (event.key === 'ArrowDown' ? 1 : -1) + currentResults.length) % currentResults.length;
      $$('.search-result', results).forEach((node, i) => node.classList.toggle('selected', i === selected));
      $$('.search-result', results)[selected]?.scrollIntoView({block: 'nearest'});
    } else if (event.key === 'Enter') location.href = currentResults[selected].url;
  });
  addEventListener('keydown', event => {
    if (event.key === '/' && !/input|textarea/i.test(document.activeElement?.tagName)) {
      event.preventDefault(); openSearch();
    } else if (event.key === 'Escape') {
      if (!modal?.hidden) closeSearch(); else closeMenu();
    }
  });
  $('#backToTop')?.addEventListener('click', event => {
    event.preventDefault(); scrollTo({top: 0, behavior: reducedMotion ? 'auto' : 'smooth'});
  });
})();
