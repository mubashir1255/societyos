# Deploying SocietyOS on Render (free)

One Docker container on Render's free plan runs Next.js (public), Django/Gunicorn
(private, 127.0.0.1:8000) and the notification/daily-jobs worker. Data lives in
free managed services, so restarts and redeploys lose nothing:

| Need | Service | Variables |
| --- | --- | --- |
| Web app | Render (free web service) | set by `render.yaml` |
| PostgreSQL | Supabase (free) | `DB_HOST`, `DB_USER`, `DB_PASSWORD` (port 5432, database `postgres`) |
| Redis | Upstash (free) | `REDIS_URL` (the `rediss://…` URL) |
| Uploaded files | Supabase Storage, private bucket `societyos-media` | `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` |

Never commit any of these values. Enter them only in Render's dashboard.

## 1. Create the services

Create everything in **Singapore** (same region as the Render service in `render.yaml`).

- **Supabase database:** this can be an existing project shared with another app. In **SQL Editor**, run
  the following with your own strong password. It gives SocietyOS its own login and schema, with no access to other tables:

  ```sql
  create role societyos_app with login password 'YOUR-STRONG-PASSWORD';
  create schema societyos authorization societyos_app;
  alter role societyos_app set search_path = societyos;
  ```

  Then go to **Connect** → **Session pooler** and copy the host. `DB_USER` is `societyos_app.<project-ref>` (the project
  ref is the part after `postgres.` in the pooler user), and `DB_PASSWORD` is the password above.
- **Upstash:** Create Database → Redis → free plan → copy the `rediss://default:…@…:6379` URL.
- **Supabase:** New project → Storage → New bucket `societyos-media` (**private**). Then go to Project Settings →
  Storage → S3 Connection: copy *Endpoint* and *Region*, and create an access key pair.

## 2. Deploy

1. Render → **New → Blueprint** → connect this GitHub repository. Render reads `render.yaml`.
2. Fill in every value it asks for. For the first accounts:
   - `BOOTSTRAP_PLATFORM_EMAIL` / `BOOTSTRAP_PLATFORM_PASSWORD`: platform operator
   - `BOOTSTRAP_SOCIETY_NAME`, `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`: your
     society and its administrator

   Passwords must be strong: 8+ characters, not common, not similar to the email.
   Email settings can be left empty for now.
3. **Apply.** The first build takes about 10 minutes. The log should show
   `Platform operator created` and `Society and administrator created`, then `Ready`.
4. Open `https://<service>.onrender.com` and sign in.
5. After the first login, **delete the two `BOOTSTRAP_*_PASSWORD` variables** in Render →
   Environment. Accounts are only created when missing, so nothing is lost.

## 3. Check the visitor IP setting (rate limiting)

Login lockouts and request limits work per visitor IP. With `LOG_CLIENT_IP_HEADERS=1`, each visit to
`https://<service>.onrender.com/api/health/` writes a `client-ip headers:` line to the Render log.
Open that URL from your phone, compare `chosen` with your IP (search "what is my ip"), and:

- If they match, you're done. Set `LOG_CLIENT_IP_HEADERS=0`.
- If `chosen` is a different address, find your IP's position in `x-forwarded-for`, counting from the
  right (rightmost = 1), and set `CLIENT_IP_HOPS` to that number. Then set `LOG_CLIENT_IP_HEADERS=0`.

## 4. Keep it awake

Render free services sleep after 15 minutes without traffic, and the first visit after that waits about
a minute. Create a free monitor at **uptimerobot.com** (HTTP(s), every 5 minutes) for
`https://<service>.onrender.com/api/health/`. One service running all month fits in Render's free
hours.

## Notes and limits

- Free plan: 512 MB RAM, 0.1 CPU. Measured locally: about 170–250 MB in use. It's slow under
  heavy load. For many users, move to the Docker Compose setup in `deploy/` on a VPS.
- Daily jobs (session cleanup, reminders, notices) run after `DAILY_JOBS_HOUR` (default 02:00,
  `TIME_ZONE`). Automatic monthly invoice generation is **off**. Set `MAINTENANCE_BILLING=1` to
  enable it.
- Password-reset email needs SMTP: set `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
  `DEFAULT_FROM_EMAIL` (e.g. Brevo or a Gmail app password). Set `EMAIL_NOTIFICATIONS=1` to also
  send notification emails.
- Supabase free projects have no downloadable backups. Export the database regularly
  (Database → Backups, or `pg_dump`). Inactive free projects are paused after a week; the app's
  worker queries the database every 15 seconds, which keeps it active while Render is awake.
