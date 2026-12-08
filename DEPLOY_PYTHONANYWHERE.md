# Deploying SocietyOS on PythonAnywhere (free, no card)

PythonAnywhere runs Python web apps only, so the Next.js frontend is shipped as plain files
(`frontend/out`, already built in this repository). Django serves those files and the API on
`https://USERNAME.pythonanywhere.com`. The database is SQLite (`database/local.sqlite3`) and uploads
are stored on disk (`database/private_media`). Nothing external is needed.

Free-plan limits: 512 MB disk, one web worker (requests are handled one at a time), no scheduled tasks,
email sending not supported. Log in and click **Run until 1 month from today** on the Web tab every
month, or the site is switched off.

Replace `USERNAME` below with your PythonAnywhere username.

## 1. Get the code (Bash console)

Dashboard → **Consoles** → **Bash**:

```sh
git clone https://github.com/mubashir1255/societyos.git ~/societyos
cd ~/societyos
python3.12 -m venv ~/.virtualenvs/societyos
~/.virtualenvs/societyos/bin/pip install -r backend/requirements.lock.txt
python3.12 scripts/configure_pythonanywhere.py --domain USERNAME.pythonanywhere.com
cd backend
export DJANGO_SETTINGS_MODULE=config.settings.pythonanywhere
~/.virtualenvs/societyos/bin/python manage.py migrate --noinput
~/.virtualenvs/societyos/bin/python manage.py createcachetable
```

## 2. Create the first accounts

Still in `~/societyos/backend`. Use your own emails and strong passwords (8+ characters):

```sh
BOOTSTRAP_PLATFORM_EMAIL=you+platform@gmail.com BOOTSTRAP_PLATFORM_PASSWORD='…' \
BOOTSTRAP_SOCIETY_NAME='Green Valley Society' \
BOOTSTRAP_ADMIN_EMAIL=you+admin@gmail.com BOOTSTRAP_ADMIN_PASSWORD='…' \
~/.virtualenvs/societyos/bin/python manage.py bootstrap_accounts
history -c
```

## 3. Create the web app (Web tab)

1. **Add a new web app** → your free domain → **Manual configuration** (not "Django") → **Python 3.12**.
2. **Virtualenv:** `/home/USERNAME/.virtualenvs/societyos`
3. **Source code:** `/home/USERNAME/societyos/backend`
4. **WSGI configuration file:** open it, replace everything with the contents of
   `deploy/pythonanywhere/wsgi.py`, and save.
5. **Force HTTPS:** on. The app trusts that every request arrived over HTTPS.
6. Click **Reload**, then open `https://USERNAME.pythonanywhere.com`.

No static-file mappings are needed; WhiteNoise serves the frontend.

## Updating

```sh
cd ~/societyos && git pull
cd backend && DJANGO_SETTINGS_MODULE=config.settings.pythonanywhere ~/.virtualenvs/societyos/bin/python manage.py migrate --noinput
```

Then **Reload** on the Web tab. After changing the frontend, rebuild it locally with
`cd frontend && STATIC_EXPORT=1 npm run build` and commit `frontend/out`.

## Notes

- Accounts with MySQL (free accounts created before 2026-01-15): set `DB_ENGINE=mysql`, `DB_HOST`,
  `DB_NAME` (`USERNAME$societyos`), `DB_USER`, `DB_PASSWORD` in `backend/.env`, and
  `pip install mysqlclient`.
- Back up `database/local.sqlite3` and `database/private_media/` (Files tab → download) now and then.
- Password-reset emails are only written to the server log until SMTP is configured, which free accounts
  may not be able to use.
