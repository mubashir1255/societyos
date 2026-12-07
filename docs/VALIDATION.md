# Validation report — 21 October 2026

Local verification completed on Linux with Python 3.12.14, Node.js 24.19.0, Next.js 16.4.2, React 19.3.1, Django 5.2.18 and Django REST Framework 3.17.2. Recorded test runs occurred on 20 October; the delivery report was finalized on 21 October.

| Check | Result |
| --- | --- |
| Django workflow/security suite | **135 passed, 2 skipped, 0 failed**; 137 tests discovered |
| Next.js optimized production build and TypeScript checking | **Passed** |
| Chromium browser acceptance suite through Next.js port 3000 | **10 passed, 0 skipped, 0 failed** |
| Fresh source-ZIP extraction and setup | **Passed**: new virtual environment, locked Python/npm installs, generated settings, migrations, cache table, demo seeding |
| Clean-install local launcher | **Passed**: both services started; health, login, dashboard, API schema and mobile view worked |
| Browser console / responsive checks | No page errors during checked flows; 390 px viewport had no horizontal overflow |
| Django migration drift check | **Passed**, no model changes requiring migrations |
| Python byte compilation | **Passed** |
| npm audit | **0 known vulnerabilities** in the audited dependency tree |
| pip-audit of locked local/runtime requirements | **0 known vulnerabilities** in the audited packages |
| Bandit static review | **0 high, 0 medium, 9 low** findings; reviewed below |
| Compose files | Parsed successfully as YAML; Docker execution not available |
| ZIP verification | CRC/inventory checked; runtime secrets, private uploads, local databases, dependencies, build output and screenshots excluded |

## Browser workflows exercised

1. Administrator sign-in, all 26 module lists, financial/operations reports, API reference, control centre, profile and search.
2. Property creation, editing and filtered search through React forms.
3. JSON form fields and tenant-scoped choices for invoices, payments, visitors, complaints, bookings, documents and users.
4. Resident permissions and scoped invoices, forbidden control-centre access, PDF download and print view.
5. Platform society dashboard, sign-out, guard sign-in and gate dashboard.
6. Rejection of missing-CSRF and external-origin mutations while preserving the valid session.
7. Mobile navigation, 390 px layout and sign-in through the localhost alias.
8. Invoice creation with decimal prices, added/removed line items, partial payment, outstanding balance and CSV/XLSX exports.
9. Visitor creation, QR retrieval, guard lookup, entry and exit.
10. Resident complaint/comment, facility reservation/cancellation and private document upload/download.

The suite found and helped fix the decimal HTML input-step bug, invoice selection across bounded choice lists and invoice-line identity during removal. QR generation was corrected to use the frontend public origin. All final browser cases passed after corrections.

## Security regression coverage

The original service/workflow tests were retained and adapted to the JSON UI prefix. Added tests cover private JSON fields, tenant choices and direct-object access, missing/invalid CSRF, proxy authentication, spoofed forwarded TLS headers, body limits, malformed login/workflow payloads, token expiry/rotation, upload signatures/extensions, visitor storage quotas, frontend password-reset links, password-reset token revocation and public-origin QR data.

Static review's nine low findings are eight subprocess/import warnings in local installer/launcher scripts and one empty SMTP password placeholder in the production configuration generator. The subprocess calls use fixed executable/argument lists without shell evaluation; the placeholder is intentionally empty and must be configured for SMTP. These were reviewed, not silently suppressed. This static scan is not a full penetration test.

## Checks not executed here

- **Two MySQL InnoDB concurrency tests** (simultaneous payment allocation and facility reservation) were skipped because local tests used SQLite. Docker/MySQL were unavailable and system package installation was restricted. A disposable MySQL test Compose file is included; passing that gate is required before live release.
- Production Docker image builds, Gunicorn/MySQL/Redis/Nginx integration and Django `check --deploy` on that actual stack have not been executed. YAML parsing does not validate running infrastructure.
- Windows/macOS execution, a real TLS certificate, SMTP provider delivery, camera hardware, external integrations, sustained load, multi-host failover and backup restoration require the target environment.
- Dependency audits cover the recorded npm tree and Python lockfile. They do not certify base container images, the separately installed MySQL driver, the operating system or external providers.

The result is a verified localhost application and documented production configuration. Follow DEPLOYMENT.md and complete its environment-specific gates before accepting real users. No claim of “unhackable,” unlimited scalability or exhaustive workflow verification is made.

Sanitized machine-readable evidence is in `tests/results/acceptance-summary.json`, `npm-audit.json`, `python-audit.json` and `static-review.json`. Screenshots were used for internal visual inspection and are intentionally excluded.
