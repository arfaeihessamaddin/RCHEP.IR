/* Generated from assets/js/critical-controls-inline.js.
 * Kept inline so the controls work when external scripts are unavailable. */
(function () {
  'use strict';
  if (window.__rchepCriticalControls) return;
  window.__rchepCriticalControls = true;

  const root = document.documentElement;
  const themeButton = document.getElementById('theme-toggle');
  const languageButton = document.getElementById('lang-toggle');
  const menuButton = document.getElementById('mobile-toggle');
  const navigation = document.getElementById('primary-navigation');

  function readPreference(key, fallback) {
    try {
      return localStorage.getItem(key) || fallback;
    } catch (_) {
      return fallback;
    }
  }

  function savePreference(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_) {
      // The preference still applies to the current page.
    }
  }

  function themeIcon(theme) {
    return theme === 'dark'
      ? '<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"/></svg>'
      : '<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"/></svg>';
  }

  function applyTheme(theme) {
    const safeTheme = theme === 'dark' ? 'dark' : 'light';
    root.setAttribute('data-theme', safeTheme);
    if (themeButton) {
      themeButton.innerHTML = themeIcon(safeTheme);
    }
    updateControlLabels();
    savePreference('theme', safeTheme);
  }

  function updateControlLabels() {
    const english = root.lang === 'en';
    const dark = root.dataset.theme === 'dark';
    if (themeButton) {
      const label = dark
        ? (english ? 'Switch to light mode' : 'تغییر نمایش به حالت روشن')
        : (english ? 'Switch to dark mode' : 'تغییر نمایش به حالت تیره');
      themeButton.setAttribute('aria-label', label);
    }

    if (menuButton && navigation) {
      const open = menuButton.getAttribute('aria-expanded') === 'true';
      const label = open
        ? (english ? 'Close menu' : 'بستن منو')
        : (english ? 'Open menu' : 'باز کردن منو');
      menuButton.setAttribute('aria-label', label);
      navigation.setAttribute('aria-label', english ? 'Main navigation' : 'منوی اصلی');
    }
  }

  applyTheme(readPreference('theme', 'light'));
  if (themeButton) {
    themeButton.addEventListener('click', function () {
      applyTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
  }

  if (menuButton && navigation) {
    root.classList.add('nav-ready');

    function setMenu(open) {
      navigation.classList.toggle('menu-visible', open);
      menuButton.setAttribute('aria-expanded', String(open));
      updateControlLabels();
    }

    menuButton.addEventListener('click', function (event) {
      const open = menuButton.getAttribute('aria-expanded') === 'false';
      setMenu(open);
      if (open && event.detail === 0) navigation.querySelector('a')?.focus();
    });

    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && navigation.classList.contains('menu-visible')) {
        setMenu(false);
        menuButton.focus();
      }
    });

    document.addEventListener('click', function (event) {
      if (navigation.classList.contains('menu-visible') &&
          !menuButton.contains(event.target) && !navigation.contains(event.target)) {
        setMenu(false);
      }
    });
  }

  function activeLanguage() {
    const query = new URLSearchParams(location.search).get('lang');
    if (query === 'en' || query === 'fa') return query;
    const stored = readPreference('rchep_lang', 'fa');
    return stored === 'en' ? 'en' : 'fa';
  }

  function updatePageLinks(english) {
    document.querySelectorAll('a[href]').forEach(function (anchor) {
      const href = anchor.getAttribute('href');
      if (!href || /^(?:[a-z][a-z\d+.-]*:|\/\/|#)/i.test(href)) return;
      const fragmentStart = href.indexOf('#');
      const fragment = fragmentStart < 0 ? '' : href.slice(fragmentStart);
      const destination = fragment ? href.slice(0, fragmentStart) : href;
      const queryStart = destination.indexOf('?');
      const path = queryStart < 0 ? destination : destination.slice(0, queryStart);
      if (!path.endsWith('.html')) return;

      const params = new URLSearchParams(queryStart < 0 ? '' : destination.slice(queryStart + 1));
      if (english) params.set('lang', 'en');
      else if (params.get('lang') === 'en') params.delete('lang');
      else return;

      const search = params.toString();
      anchor.setAttribute('href', path + (search ? '?' + search : '') + fragment);
    });
  }

  function applyLanguage(language) {
    const lang = language === 'en' ? 'en' : 'fa';
    const english = lang === 'en';
    root.lang = lang;
    root.dir = english ? 'ltr' : 'rtl';
    document.body.dir = root.dir;

    if (languageButton) {
      languageButton.textContent = english ? 'فارسی' : 'English';
      languageButton.title = english ? 'تغییر زبان به فارسی' : 'Switch to English';
      languageButton.lang = english ? 'fa' : 'en';
    }

    document.querySelectorAll('[data-fa]').forEach(function (element) {
      const value = element.getAttribute(english ? 'data-en' : 'data-fa');
      if (value !== null) element.textContent = value;
    });

    document.querySelectorAll('[data-fa-placeholder]').forEach(function (element) {
      element.placeholder = english ? element.dataset.enPlaceholder : element.dataset.faPlaceholder;
    });
    updateControlLabels();
    updatePageLinks(english);
    savePreference('rchep_lang', lang);
    try {
      const url = new URL(location.href);
      if (english) url.searchParams.set('lang', 'en');
      else url.searchParams.delete('lang');
      if (url.href !== location.href) history.replaceState(history.state, '', url);
    } catch (_) { /* Language still changes without History API. */ }
    document.dispatchEvent(new Event('rchep:languagechange'));
  }

  window.rchepApplyLanguage = applyLanguage;
  applyLanguage(activeLanguage());
  if (languageButton) {
    languageButton.addEventListener('click', function (event) {
      event.preventDefault();
      applyLanguage(root.lang === 'fa' ? 'en' : 'fa');
    });
  }
}());
