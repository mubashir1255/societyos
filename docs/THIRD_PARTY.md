# Third-party components

Runtime dependencies are recorded in `frontend/package-lock.json` and `backend/requirements.lock.txt`; production additionally installs mysqlclient from `backend/requirements-production.txt`. Preserve applicable upstream license notices when redistributing binaries or bundled dependencies.

The interface uses local CSS and system fonts. No remote font, icon CDN, analytics script, Bootstrap, jQuery or external HTML template is required. Existing SocietyOS icons are retained in `frontend/public/`.

Major components: Next.js, React, TypeScript, Django, Django REST Framework, drf-spectacular, WhiteNoise, Pillow, qrcode, ReportLab, XlsxWriter and Redis client. Playwright and Prettier are development dependencies only; the standalone frontend runtime image copies the built runtime rather than the entire development dependency tree.

Versions and known-vulnerability audit results are documented in `docs/VALIDATION.md`. Dependency audits are point-in-time evidence, not a license audit or guarantee against vulnerabilities.
