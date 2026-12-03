(function () {
  'use strict';

  function initFilters() {
    const buttons = document.querySelectorAll('.tab-btn');
    const search = document.getElementById('pub-search');
    const counter = document.getElementById('pub-count');
    const emptyState = document.getElementById('pub-empty');
    const items = document.querySelectorAll('[data-category]');
    if (!items.length) return;

    const filterPanel = document.querySelector('.publication-filters');
    if (filterPanel) {
      const mobile = window.matchMedia('(max-width: 640px)');
      const setPanelLayout = () => { filterPanel.open = !mobile.matches; };
      setPanelLayout();
      mobile.addEventListener('change', setPanelLayout);
    }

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

      if (counter) {
        counter.textContent = visible.toLocaleString(document.documentElement.lang);
      }
      if (emptyState) emptyState.hidden = visible !== 0;
    }

    function setActive(button, active) {
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    }

    buttons.forEach(button => {
      setActive(button, button.classList.contains('active'));
      button.addEventListener('click', event => {
        event.preventDefault();
        const group = button.closest('.filter-tabs');
        const siblings = group ? group.querySelectorAll('.tab-btn') : buttons;
        siblings.forEach(sibling => setActive(sibling, sibling === button));
        filterItems();
      });
    });

    search?.addEventListener('input', filterItems);
    document.getElementById('pub-reset')?.addEventListener('click', () => {
      search.value = '';
      buttons.forEach(button => setActive(button, button.dataset.year === 'all' || button.dataset.filter === 'all'));
      filterItems();
      search.focus();
    });
    document.addEventListener('rchep:languagechange', filterItems);
    filterItems();
  }

  function initCalendar() {
    const calendar = document.querySelector('.weekly-calendar-card');
    if (!calendar) return;
    const buttons = calendar.querySelectorAll('.cal-day-toggle');
    const details = calendar.querySelector('#calendar-day-details');
    const summary = calendar.querySelector('.calendar-summary');
    let activeButton;

    calendar.classList.add('calendar-ready');
    buttons.forEach(button => {
      button.disabled = false;
      button.addEventListener('click', () => {
        if (activeButton) activeButton.setAttribute('aria-pressed', 'false');
        activeButton = button;
        button.setAttribute('aria-pressed', 'true');
        const source = button.nextElementSibling;
        details.replaceChildren(...Array.from(source.children, node => node.cloneNode(true)));
        details.hidden = false;
        summary.hidden = true;
      });
    });
  }

  function initBackToTop() {
    const button = document.createElement('button');
    button.className = 'back-to-top';
    const updateLabel = () => {
      const english = document.documentElement.lang === 'en';
      button.setAttribute('aria-label', english ? 'Back to top' : 'رفتن به بالای صفحه');
    };
    updateLabel();
    document.addEventListener('rchep:languagechange', updateLabel);
    button.innerHTML = '<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 15l7-7 7 7"/></svg>';
    document.body.appendChild(button);

    const updateVisibility = () => button.classList.toggle('visible', window.scrollY > 300);
    window.addEventListener('scroll', updateVisibility, { passive: true });
    button.addEventListener('click', () => window.scrollTo({ top: 0 }));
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
    initFilters();
    initCalendar();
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
