# SocietyOS — Next.js edition

A multi-tenant society management application with a Next.js/React/TypeScript frontend and the existing Django domain services, permissions and database migrations.

**Deploy free:** [`DEPLOY_PYTHONANYWHERE.md`](DEPLOY_PYTHONANYWHERE.md) (no card) or [`DEPLOY_RENDER.md`](DEPLOY_RENDER.md).

## Start locally

Install **Python 3.12+** and **Node.js 22+** (Node 24 recommended). Extract the ZIP to a normal writable folder. Initial installation needs internet to download dependencies. Subsequent local runs work offline; email and external integrations require their configured services.

On Windows, run `setup_local.cmd` once, then `start_local.cmd`. On macOS/Linux, open a terminal in this folder:

```sh
python3 scripts/setup.py
python3 scripts/run_local.py
```

Open **http://127.0.0.1:3000** (http://localhost:3000 also works). Keep the terminal open. Ctrl+C stops both servers. The backend runs privately on port 8000; use port 3000 for the application.

Setup generates unique local secrets, initializes SQLite and creates fictional demo data. It preserves existing settings and data when run again. The generated demo password and accounts are saved in `database/LOCAL_DEMO_CREDENTIALS.txt`.

| Role | Demo email |
| --- | --- |
| Society administrator | admin@demo.societyos.test |
| Resident | resident@demo.societyos.test |
| Tenant | tenant@demo.societyos.test |
| Guard | guard@demo.societyos.test |
| Accounts manager | accounts@demo.societyos.test |
| Security manager | security@demo.societyos.test |
| Complaints manager | complaints@demo.societyos.test |
| Facility manager | facilities@demo.societyos.test |
| Platform operator | platform@demo.societyos.test |
| Second society administrator | city@demo.societyos.test |

To start without demo data, use `python3 scripts/setup.py --no-demo`, then provision a society as described in `docs/LOCAL_TESTING.md`.

## Project layout

| Folder | Responsibility |
| --- | --- |
| `frontend/` | Next.js App Router, React components, TypeScript, styling, icons, same-origin API proxy and browser tests |
| `backend/` | Django applications, REST API, JSON UI adapter, business rules, permissions, migrations and backend tests |
| `database/` | Local database and private uploaded files generated at runtime; migration guidance |
| `deploy/` | Production Dockerfiles, Compose, Gunicorn, Nginx TLS and proxy configuration |
| `scripts/` | Cross-platform setup, configuration, local launch and packaging helpers |
| `docs/` | Local testing, security, architecture, deployment and original product references |
| `tests/results/` | Sanitized acceptance and audit reports |

The legacy HTML templates, browser scripts and standalone CSS frontend have been removed. All application screens are React components served by Next.js. `frontend/src/app/globals.css` supplies the new Next.js styling; Next.js still renders HTML and uses CSS/JavaScript in the browser. The two backend `.txt` templates only format password-reset emails.

## Production build on localhost

After setup:

```sh
cd frontend
npm run build
cd ..
python3 scripts/run_local.py --production-build
```

This tests the optimized Next.js build against the local Django/SQLite server. It is not the public production server configuration. For an HTTPS server using MySQL, Redis, Gunicorn and Nginx, follow **`docs/DEPLOYMENT.md`**.

## What is included

Property and society structure, residents and households, ownership and tenancies, domestic workers, billing and invoice items, payments and reversals, visitor passes and gate operations, incidents and blacklist, complaints and comments, facilities and bookings, vehicles and staff, notices and notifications, private documents, approvals, audit history, user permissions, exports, PDF/print views, reports, platform onboarding, password resets and email verification.

Existing database tables and migrations are retained. Read **`database/README.md` before connecting an existing database or moving existing media**. No original database, credentials, private uploads, node_modules or virtual environment are shipped in this clean source ZIP.

See `docs/VALIDATION.md` for measured test results and remaining deployment checks. Security hardening reduces risk; it cannot guarantee that an application will never be compromised.
