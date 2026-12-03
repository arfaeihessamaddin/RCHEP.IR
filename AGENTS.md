# Editing RCHEP

- Start in `site/pages/<page>/page.html` and follow only the include for the section being edited. Page titles and assets are configured in `site/pages.json`.
- Edit seminar cards in `site/seminars/` and their order in `schedule.json`. Edit publication records in `site/publications/<year>.json`.
- Shared HTML is in `templates/`. Shared CSS is in `site/styles/`. Email bodies are in `templates/mail/`.
- The root HTML files, `papers.json`, and `assets/css/style.css` are generated. Read them for output checks. Make edits in the source files and rebuild with `python3 scripts/build_site.py`.
- The mail entry points are `scripts/email_fetcher.py` and `scripts/newsletter_manager.py`. Follow their imports to the module for the task.
- Run `python3 tests/run.py` for offline verification. Vendor JavaScript is under `assets/js/vendor/` and `assets/js/lucide.min.js`.
