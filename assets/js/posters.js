(function () {
  'use strict';

  function initPosterInteractions() {
    const buttons = document.querySelectorAll('[data-poster]');
    if (!buttons.length) return;

    const previewEl = document.createElement('div');
    previewEl.className = 'poster-floating-preview';
    previewEl.innerHTML = `
      <img alt="پیش‌نمایش پوستر">
      <div class="preview-hint" data-fa="برای بزرگ‌نمایی کلیک کنید" data-en="Click to enlarge">برای بزرگ‌نمایی کلیک کنید</div>
    `;
    document.body.appendChild(previewEl);
    // Hide the CSS-only preview once the interactive preview is ready.
    document.documentElement.classList.add('js-posters');
    const previewImg = previewEl.querySelector('img');

    const modalEl = document.createElement('div');
    modalEl.className = 'poster-modal';
    modalEl.setAttribute('role', 'dialog');
    modalEl.setAttribute('aria-modal', 'true');
    modalEl.setAttribute('aria-labelledby', 'poster-modal-title');
    modalEl.inert = true;
    modalEl.innerHTML = `
      <div class="poster-modal-content">
        <div class="poster-modal-header">
          <span id="poster-modal-title" class="poster-modal-title"></span>
          <div class="poster-modal-actions">
            <a href="#" download class="poster-modal-btn download-link" data-fa="دریافت فایل پوستر ⬇" data-en="Download Poster ⬇">دریافت فایل پوستر ⬇</a>
            <button type="button" class="poster-modal-close" aria-label="بستن">✕</button>
          </div>
        </div>
        <div class="poster-modal-img-container">
          <img alt="پوستر کامل سمینار">
        </div>
      </div>
    `;
    document.body.appendChild(modalEl);
    const modalImg = modalEl.querySelector('img');
    const modalTitle = modalEl.querySelector('.poster-modal-title');
    const modalDownload = modalEl.querySelector('.download-link');
    const modalClose = modalEl.querySelector('.poster-modal-close');
    let activeButton;

    function updateLabels() {
      const english = document.documentElement.lang === 'en';
      const hint = previewEl.querySelector('.preview-hint');
      hint.textContent = hint.dataset[english ? 'en' : 'fa'];
      modalDownload.textContent = modalDownload.dataset[english ? 'en' : 'fa'];
      modalClose.setAttribute('aria-label', english ? 'Close' : 'بستن');
      previewImg.alt = english ? 'Poster preview' : 'پیش‌نمایش پوستر';
      modalImg.alt = english ? 'Full seminar poster' : 'پوستر کامل سمینار';
      modalTitle.textContent = activeButton?.dataset.title || (english ? 'Official Seminar Poster' : 'پوستر رسمی سمینار');
    }

    updateLabels();
    document.addEventListener('rchep:languagechange', updateLabels);

    function closeModal() {
      modalEl.inert = true;
      modalEl.classList.remove('active');
      document.body.style.overflow = '';
      activeButton?.focus();
      activeButton = null;
      previewEl.classList.remove('visible');
    }

    modalClose.addEventListener('click', closeModal);
    modalEl.addEventListener('click', (e) => {
      if (e.target === modalEl) closeModal();
    });
    window.addEventListener('keydown', (e) => {
      if (!modalEl.classList.contains('active')) return;
      if (e.key === 'Escape') {
        closeModal();
      } else if (e.key === 'Tab') {
        const first = e.shiftKey ? modalClose : modalDownload;
        const last = e.shiftKey ? modalDownload : modalClose;
        if (document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    });

    const posterPreloaded = new Set();
    const preloadPoster = (src) => {
      if (!src || posterPreloaded.has(src)) return;
      posterPreloaded.add(src);
      const image = new Image();
      image.decoding = 'async';
      image.src = src;
    };

    // Preview files are lighter twins of the posters (see scripts/make_poster_previews.py)
    const previewPath = (src) => /\.(jpe?g|png)$/i.test(src)
      ? src.replace(/\.[a-z]+$/i, '-preview.jpg')
      : src;
    const previewFor = button => button.dataset.preview || previewPath(button.dataset.poster);

    buttons.forEach(btn => {
      btn.setAttribute('aria-haspopup', 'dialog');
      const posterSrc = btn.dataset.poster;
      const previewSrc = previewFor(btn);

      const gap = 20;
      let lastX = 0;
      let lastY = 0;

      // Place the floating poster beside the pointer, always fully on screen
      const placePreview = (cx, cy) => {
        const isRtl = document.documentElement.dir !== 'ltr';
        const w = previewEl.offsetWidth || 440;
        const h = previewEl.offsetHeight || 560;
        let left = isRtl ? cx - w - gap : cx + gap;
        if (left < 16 || left + w > window.innerWidth - 16) {
          left = isRtl ? cx + gap : cx - w - gap;
        }
        left = Math.max(16, Math.min(window.innerWidth - w - 16, left));
        let top = cy - h / 2;
        top = Math.max(16, Math.min(window.innerHeight - h - 16, top));
        previewEl.style.left = `${left}px`;
        previewEl.style.top = `${top}px`;
      };

      const showPreview = (cx, cy) => {
        lastX = cx;
        lastY = cy;
        preloadPoster(previewSrc);
        // If the light preview is missing, fall back to the full poster file
        previewImg.onerror = () => {
          if (previewImg.getAttribute('src') !== posterSrc) previewImg.src = posterSrc;
        };
        previewImg.onload = () => placePreview(lastX, lastY);
        if (previewImg.getAttribute('src') !== previewSrc) previewImg.src = previewSrc;
        previewEl.classList.add('visible');
        placePreview(cx, cy);
      };

      // Hover (خرامش)
      btn.addEventListener('mouseenter', (e) => showPreview(e.clientX, e.clientY));
      btn.addEventListener('mousemove', (e) => {
        lastX = e.clientX;
        lastY = e.clientY;
        if (previewEl.classList.contains('visible')) placePreview(e.clientX, e.clientY);
      });
      btn.addEventListener('mouseleave', () => previewEl.classList.remove('visible'));
      // Keyboard (دسترس‌پذیری)
      btn.addEventListener('focus', () => {
        const r = btn.getBoundingClientRect();
        showPreview(r.left + r.width / 2, r.top + r.height / 2);
      });
      btn.addEventListener('blur', () => previewEl.classList.remove('visible'));

      // Click (زنش)
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        previewEl.classList.remove('visible');
        activeButton = btn;
        updateLabels();
        modalImg.onerror = () => {
          if (modalImg.getAttribute('src') !== posterSrc) modalImg.src = posterSrc;
        };
        modalImg.src = previewSrc;
        modalDownload.setAttribute('href', posterSrc);
        modalEl.inert = false;
        modalEl.classList.add('active');
        document.body.style.overflow = 'hidden';
        modalClose.focus();
      });
    });

    // Warm the *preview* files while the page sits idle, so hover is instant.
    // Warming the full-size posters here would tie up the connection for minutes
    // on a slow link: those are the 2164x2800 originals, ~10x the preview bytes.
    const warmPosters = () => buttons.forEach(button => preloadPoster(previewFor(button)));
    if ('requestIdleCallback' in window) {
      requestIdleCallback(warmPosters, { timeout: 3000 });
    } else {
      setTimeout(warmPosters, 1200);
    }
  }

  function initProgramNavigation() {
    document.querySelectorAll('.tab-link').forEach(link => {
      link.addEventListener('click', (e) => {
        const targetId = link.getAttribute('href');
        if (!targetId?.startsWith('#')) return;
        const target = document.getElementById(targetId.slice(1));
        if (!target) return;

        e.preventDefault();
        target.scrollIntoView({ block: 'start' });
        history.pushState(null, '', targetId);

        const group = link.closest('.nav-program-tabs');
        if (group) {
          group.querySelectorAll('.tab-link').forEach(tab => tab.classList.remove('active-tab'));
          link.classList.add('active-tab');
        }

        target.style.transition = 'box-shadow 0.4s ease, border-color 0.4s ease';
        target.style.boxShadow = '0 0 25px rgba(56, 189, 248, 0.45)';
        target.style.borderColor = 'var(--accent)';
        setTimeout(() => {
          target.style.boxShadow = '';
          target.style.borderColor = '';
        }, 2000);
      });
    });
  }

  initPosterInteractions();
  initProgramNavigation();
}());
