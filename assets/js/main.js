(function () {
  'use strict';

  function initMobileMenu() {
    const button = document.getElementById('mobile-toggle');
    const links = document.querySelector('.nav-links');
    if (!button || !links) return;

    button.setAttribute('aria-expanded', 'false');
    button.addEventListener('click', () => {
      button.setAttribute('aria-expanded', String(links.classList.toggle('active')));
    });
  }

  function initFilters() {
    const buttons = document.querySelectorAll('.tab-btn');
    const search = document.getElementById('pub-search');
    const counter = document.getElementById('pub-count');
    const items = document.querySelectorAll('[data-category]');
    if (!items.length) return;

    function filterItems() {
      const topic = document.querySelector('.filter-tabs:not(#year-filters) .tab-btn.active');
      const year = document.querySelector('#year-filters .tab-btn.active');
      const activeTopic = topic?.dataset.filter || 'all';
      const activeYear = year?.dataset.year || 'all';
      const query = search?.value.trim().toLowerCase() || '';
      let visible = 0;

      items.forEach(item => {
        const matchesTopic = activeTopic === 'all' || item.dataset.category === activeTopic;
        const matchesYear = activeYear === 'all' || item.dataset.year === activeYear;
        const matchesQuery = !query || item.textContent.toLowerCase().includes(query);
        const shown = matchesTopic && matchesYear && matchesQuery;

        item.classList.toggle('is-hidden', !shown);
        if (shown) visible++;
      });

      if (counter) counter.textContent = visible;
    }

    buttons.forEach(button => {
      button.addEventListener('click', event => {
        event.preventDefault();
        const group = button.closest('.filter-tabs');
        const siblings = group ? group.querySelectorAll('.tab-btn') : buttons;
        siblings.forEach(sibling => sibling.classList.remove('active'));
        button.classList.add('active');
        filterItems();
      });
    });

    search?.addEventListener('input', filterItems);
    document.addEventListener('rchep:languagechange', filterItems);
    filterItems();
  }

  function initBackToTop() {
    const button = document.createElement('button');
    button.className = 'back-to-top';
    button.setAttribute('aria-label', 'Back to top');
    button.innerHTML = '<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 15l7-7 7 7"/></svg>';
    document.body.appendChild(button);

    const updateVisibility = () => button.classList.toggle('visible', window.scrollY > 300);
    window.addEventListener('scroll', updateVisibility, { passive: true });
    button.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    updateVisibility();
  }

  function renderMathTypography() {
    const mathReplacements = [
      // NOTE: patterns must match the real page text: $T\bar{T}$ (single backslash before bar).
      [/\$T\\bar\{T\}\$/g, '<span class="math-tex"><span class="math-var">T</span><span class="math-bar">T̄</span></span>'],
      [/\$\\bar\{T\}T\$/g, '<span class="math-tex"><span class="math-bar">T̄</span><span class="math-var">T</span></span>'],
      [/T̄T̄/g, '<span class="math-tex"><span class="math-var">T</span><span class="math-bar">T̄</span></span>'],
      [/\$\\text\{AdS\}_3\/\\text\{CFT\}_2\$/g, '<span class="math-tex">AdS<sub>3</sub>/CFT<sub>2</sub></span>'],
      [/\$\\text\{AdS\}_3\$/g, '<span class="math-tex">AdS<sub>3</sub></span>'],
      [/\$\\text\{CFT\}_2\$/g, '<span class="math-tex">CFT<sub>2</sub></span>'],
      [/\$\\sqrt\{s\}\s*=\s*13\.6\s*\\text\{\s*TeV\}\$/g, '<span class="math-tex">&radic;s = 13.6 TeV</span>'],
      [/\$\\sqrt\{s\}\s*=\s*13\s*\\text\{\s*TeV\}\$/g, '<span class="math-tex">&radic;s = 13 TeV</span>'],
      [/\$\\sqrt\{s\}\s*=\s*13\s*TeV\$/g, '<span class="math-tex">&radic;s = 13 TeV</span>']
    ];

    document.querySelectorAll('.pub-title, .event-info h4, .event-info h5, .card-title, .card-body li').forEach(el => {
      const original = el.innerHTML;
      let html = original;
      for (const [re, rep] of mathReplacements) {
        html = html.replace(re, rep);
      }
      if (html !== original) {
        el.innerHTML = html;
      }
    });
  }

  function renderIcons() {
    window.lucide?.createIcons();
  }

  function bootRchep() {
    const root = document.documentElement;
    if (root.dataset.rchepBooted === '1') return;
    root.dataset.rchepBooted = '1';

    renderMathTypography();
    document.addEventListener('rchep:languagechange', renderMathTypography);
    initMobileMenu();
    initFilters();
    initBackToTop();

    // The async icon bundle can finish on either side of boot.
    if (window.lucide) renderIcons();
    else document.getElementById('lucide-script')?.addEventListener('load', renderIcons, { once: true });
    document.addEventListener('rchep:languagechange', renderIcons);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootRchep, { once: true });
  } else {
    bootRchep();
  }
}());
