# Deploying on an HTTPS server

The local demonstration and production use different settings. Do not expose the local launcher/runserver publicly. Production here means the supplied deployment configuration, not a claim that your particular server, domain or integrations have been commissioned.

## Target and prerequisites

The included stack targets a Linux server with Docker Engine and Compose v2, a public hostname pointing to it, and a valid TLS certificate. Nginx publishes only ports 80/443; Next.js, Django/Gunicorn, MySQL 8.4 and Redis remain on container networks. The delivery worker shares Django's code and private storage. Use a host firewall and maintain the OS/container images. Application images run as non-root users.

The configuration is a single-host baseline with persistent MySQL and media volumes. It is not a multi-zone high-availability setup. Size CPU/RAM/disk and tune WEB_CONCURRENCY using measured workload; three workers with two threads are initial defaults, not capacity guarantees.

## 1. Generate settings and install TLS

From the project root on the server:

```sh
python3 scripts/configure_production.py --domain community.example.com
```

Replace the example hostname with yours. This writes fresh random secrets to `deploy/.env` once. Keep this file private and outside version control. Set SMTP host/user/password and DEFAULT_FROM_EMAIL there; enable EMAIL_NOTIFICATIONS=1 when delivery is configured. Password-reset emails also require working SMTP even if notification delivery is off.

Put your certificate chain in `deploy/tls/fullchain.pem` and its private key in `deploy/tls/privkey.pem`. Restrict the private-key permissions, arrange automated renewal through your certificate provider and reload Nginx after renewal. No certificate or production credential is shipped in the ZIP. All subdomains covered by the HSTS policy must support HTTPS.

For an existing database, follow `database/README.md`, use a staging restore first, then adapt the Compose database endpoint/credentials to the existing managed server. Do not seed demo data.

## 2. Validate and start

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml config --quiet
docker compose --env-file deploy/.env -f deploy/compose.yaml build --pull
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d
docker compose --env-file deploy/.env -f deploy/compose.yaml exec backend python manage.py check --deploy
```

The migration service runs before backend/worker startup. Check `docker compose ... ps` and logs if health checks fail. The frontend and database must become healthy before Nginx starts. `check --deploy` should run against production settings, which the container sets by default. The project intentionally does not enroll your domain in the browser HSTS preload list; review any corresponding advisory rather than enrolling blindly.

Create the initial accounts interactively:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml exec backend python manage.py provision_platform --email platform@example.com
docker compose --env-file deploy/.env -f deploy/compose.yaml exec backend python manage.py provision_society --name "My Society" --email admin@example.com
```

Then open https://your-hostname, sign in and verify reset email, file upload/download, tenant isolation, payment/export/PDF workflows and visitor QR links. The frontend `PUBLIC_ORIGIN`, allowed origins and backend public origin must agree. Never enable TRUST_EDGE_PROXY on a Next.js server that accepts untrusted direct traffic; the supplied edge overwrites X-Real-IP. If you add a CDN/load balancer, configure real-IP trust for its exact source ranges on Nginx first.

## 3. Run the MySQL concurrency gate

This environment did not contain Docker/MySQL, so the container build, TLS endpoint and MySQL row-lock tests must be executed on the deployment/staging host. The provided isolated test stack uses a disposable tmpfs database and no application data volume:

```sh
docker compose -f deploy/compose.test.yaml up --build --abort-on-container-exit --exit-code-from test
docker compose -f deploy/compose.test.yaml down
```

Require zero failures and no MySQL concurrency skips before launch. The tests include simultaneous payment allocations and competing facility reservations. To use an external test MySQL server, install `backend/requirements-production.txt`, set DB_ENGINE=mysql and dedicated test credentials, and run `manage.py test tests --settings=config.settings.test_mysql`. Only the test account should have test-database create/drop privileges.

## 4. Operations and updates

- The supervised worker delivers the existing notification outbox with bounded retries. Inspect the delivery log for failed sends. Notifications are at-least-once around provider failure/crashes; duplicate mail is possible.
- Schedule `python manage.py run_maintenance --admin-email <society-admin-email> --billing` once daily through your host/platform scheduler for each society. Monthly billing is idempotent. Only one scheduler should own each society. Schedule `python manage.py clearsessions` daily. Do not turn web requests into long-running scheduled jobs.
- Monitor HTTPS health at `/api/health/`, request error rate/latency, database connections, disk usage, delivery failures and certificate expiry. Container health status alone does not automatically restart a still-running unhealthy process; connect monitoring/remediation to it.
- Back up MySQL and private media off-host before upgrades. Verify restore procedures regularly. Never use `docker compose down -v` on the production stack unless intentionally deleting data.
- Pull patched base images, rebuild, run tests/audits, review migrations and deploy to staging before production. Major database upgrades require their own upgrade plan. Version tags are not immutable digests; pin validated deployment images by digest in your release process.
- For code upgrades with schema migrations, use a maintenance window unless compatibility has been established. After backups and image builds, stop backend/worker/frontend/Nginx, run the `migrate` service with the new image, then start the stack. Do not let old workers write while an incompatible schema migration runs. Keep the previous image and backup available for a tested rollback.

## Scaling and resilience

Use managed MySQL with failover/backups and managed private Redis when availability matters. Run multiple application instances behind a health-aware load balancer with shared sessions/cache. All backend/worker instances must see the same private file storage; the supplied volume only shares files on one host. Storage quotas currently scan the private tenant directory, so moving to object storage requires corresponding accounting changes. Benchmark this path for large media collections.

Do not publicly expose MySQL or Redis. Redis is intentionally unauthenticated inside an isolated container network in the supplied baseline; managed/network-accessible Redis should require credentials and TLS (`rediss://`). If infrastructure is outside that private network, add database TLS options and validate certificates according to the provider.

The stack disables caching of private API responses. Next.js replicas should use the same build. Any future public CDN/ISR changes require an explicit cache design to prevent tenant data exposure.

## Sources consulted

- https://nextjs.org/docs/app/guides/self-hosting
- https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/
- https://docs.docker.com/compose/how-tos/use-secrets/

The supplied Compose configuration uses a private environment file for simplicity; managed platforms can inject the same secrets through their secret manager. Do not print resolved Compose configuration into public logs because it contains expanded secrets.
