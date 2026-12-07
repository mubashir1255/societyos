# Local setup and acceptance testing

## Prerequisites and installation

Use Python 3.12 or newer and Node.js 22 or newer. The validated environment used Python 3.12 and Node 24 on Linux. The Windows launchers are supplied; they have not been executed on Windows in this environment.

Run `setup_local.cmd` on Windows or `python3 scripts/setup.py` on macOS/Linux. The script creates `.venv`, installs locked Python and npm dependencies, generates settings, applies migrations and seeds fictional data. It does not overwrite existing settings, reset passwords or delete data. Keep generated credentials private.

Run `start_local.cmd` or `python3 scripts/run_local.py`. The launcher refuses occupied ports instead of killing other processes. Both services bind to loopback. Open http://127.0.0.1:3000 and use the generated password with `admin@demo.societyos.test`. Do not mix 127.0.0.1 and localhost during the same session: their cookies are separate.

For no demo data, run setup with `--no-demo`. Then use the virtual environment's Python:

```sh
.venv/bin/python backend/manage.py provision_society --name "My Society" --email admin@example.com
.venv/bin/python backend/manage.py provision_platform --email platform@example.com
```

On Windows substitute `.venv\Scripts\python.exe`. Commands prompt for passwords; do not put real passwords in shell arguments. Platform operators manage societies and plan limits; society administrators manage tenant records.

## Normal workflows to try

1. As administrator, create a property, resident and user. Check property search, permissions and tenant-specific selectors.
2. Create an invoice with additional line items, record a partial payment, download the receipt and invoice PDF, export CSV/XLSX, then review outstanding balances.
3. Create a visitor pass; use a guard account to look up its code and record entry and exit. QR passes point to the frontend address. Camera scanning needs browser BarcodeDetector support, camera permission and HTTPS or localhost; manual code entry always remains available.
4. As resident, submit a complaint, add a comment, reserve a facility, cancel within its policy and upload a document. Resident visibility is restricted to their own account/property and permitted shared society resources.
5. Check approvals, targeted notices, control-centre branding, reports, password change, sign-out and platform onboarding/suspension.

Local email uses Django's console email backend: reset/verification links appear in the backend terminal. Sending real email requires SMTP settings. The optional SMS, WhatsApp, payment-gateway and voice integration seams are retained; they do not become live integrations without a provider implementation and credentials.

## Automated checks

From the project root after setup:

```sh
.venv/bin/python backend/manage.py test tests --settings=config.settings.test
.venv/bin/python backend/manage.py makemigrations --check --dry-run
cd frontend
npm run build
npm audit
npx playwright install chromium
```

Stop any local servers before browser testing. Set `DEMO_PASSWORD` to the generated demo password in your terminal environment, then run `npm run test:e2e` from `frontend`. The test runner starts both servers, exercises the optimized build and stops them afterward. Browser tests create fictional QA records in the local demo database. Never run them against production. `SOCIETYOS_PYTHON` can point to a different virtual-environment interpreter.

For MySQL row-lock tests use `config.settings.test_mysql` and a dedicated empty test database/server. The test account needs permission to create/drop `test_<DB_NAME>`; do not grant those privileges to the production application account. See deployment documentation.

## Troubleshooting

- **Backend unavailable:** keep the launcher terminal open and inspect its first error. Both ports 3000 and 8000 must be free.
- **Security token/origin error:** use exactly one configured local URL and reload. For a custom domain update frontend `PUBLIC_ORIGIN`/`ALLOWED_ORIGINS` and backend `PUBLIC_ORIGIN`/trusted origins together.
- **Existing demo society but no credentials file:** an earlier installation's password was preserved. Use `manage.py changepassword <username>` locally; do not delete an existing database to recover an account.
- **Missing option in a long selector:** use the adjacent Find field. Forms load up to 100 options plus the selected record, keeping large forms bounded.
- **Database missing:** setup creates it through migrations. Do not move only `backend/`; retain the complete project layout.
- **No internet:** already installed local dependencies continue working. A fresh setup needs package access or previously populated pip/npm caches. The source ZIP is not a portable bundle of platform-specific runtimes.
- **Old frontend still appears:** unregister any service worker from an earlier build and reload. The new service worker never caches authenticated pages or API data.
