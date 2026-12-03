(function () {
  'use strict';

  if (typeof window.renderMathInElement !== 'function') return;

  const options = {
    output: 'mathml',
    throwOnError: false,
    trust: false,
    delimiters: [
      { left: '$$', right: '$$', display: true },
      { left: '\\[', right: '\\]', display: true },
      { left: '\\(', right: '\\)', display: false },
      { left: '$', right: '$', display: false }
    ],
    ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code', 'option', 'math', 'svg'],
    ignoredClasses: ['katex', 'katex-error', 'no-math']
  };

  function renderMath() {
    document.querySelectorAll('[data-math]').forEach(section => {
      window.renderMathInElement(section, options);
    });
  }

  renderMath();
  document.addEventListener('rchep:languagechange', renderMath);
}());
