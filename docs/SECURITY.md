# Security changes and operating boundaries

This is source review, remediation and automated regression testing, not a guarantee against compromise or an independent penetration-test certification. Results are dated in VALIDATION.md.

## Implemented protections

- React renders untrusted content as text; legacy string-built HTML and browser scripts were removed. No application component uses `dangerouslySetInnerHTML`.
- A fixed-destination Next.js proxy exposes only explicit UI/API paths, limits incoming bodies to 8 MB, bounds upstream time and refuses off-origin redirects. User input cannot choose an upstream host.
- UI mutations require the configured Origin and Django's CSRF token. Authentication uses HttpOnly session/CSRF cookies; credentials and tokens are not stored in browser localStorage. Private JSON and file responses use no-store caching.
- Production Django refuses direct unauthenticated proxy access. A shared internal secret authenticates Next.js. Forwarded TLS/IP headers are trusted only through this boundary. Nginx overwrites client-supplied IP headers. Neither Django nor MySQL nor Redis has a published public port in Compose.
- Society scoping, role permissions, resident ownership checks, approval stages, suspension checks and private file authorization remain enforced in Django. Hiding a frontend button is never the access-control decision.
- JSON serializers omit credential hashes, privilege flags, raw storage paths and unnecessary identity data. Form selectors remain tenant-scoped and bounded; selected records are retained beyond the first page.
- Existing login attempt protection is retained. Password reset and verification email requests are bounded. Production cache uses shared Redis instead of per-process state. Nginx adds request-rate and slow-request limits.
- Mobile tokens expire after 24 hours, rotate on successful sign-in and are revoked on logout/password reset/password change. Password-reset links expire after one hour. Suspended societies cannot use API data endpoints.
- Images require valid PNG/JPEG content, allowed filenames, size and pixel limits. Documents allow PDF/PNG/JPEG up to 5 MB, with content checks. Files use randomized private paths and authorized downloads. Visitor uploads now also enforce storage quotas.
- CSV formula-leading content is escaped. Workflow payloads have bounded validated types. Malformed input is returned as validation errors instead of leaking tracebacks.
- Production requires strong secrets, explicit hosts, HTTPS, secure cookies, HSTS, MySQL and shared Redis. Demo seeding is disabled under production settings. Source archives exclude runtime secrets and data.
- Next.js, Django and affected Python dependencies were updated; lockfiles make installs reproducible. Audit results cover known advisories at the recorded date, not unknown vulnerabilities.

## Deliberate limits and ongoing responsibilities

The CSP restricts sources, framing, objects and form destinations but permits inline scripts/styles for Next.js hydration and dynamic styling. It is not a strict nonce-based CSP. A stricter policy needs a nonce-aware rendering change and browser regression tests.

PDF signature checks are not malware scanning or content disarm. Downloads remain attachments and are never executed by the backend. If accepting files from a public untrusted population, add quarantine/scanning before making them available to recipients.

The generated production configuration is a single-host baseline. Managed database failover, off-host backup, restore drills, alerting, certificate renewal and capacity/load tests remain deployment responsibilities. Shared Redis or database failure causes affected operations to fail rather than silently bypassing checks. SMTP is at-least-once: a crash after the mail provider accepts a message can cause a retry/duplicate. Delivery retries are bounded and observable.

No DDoS resistance or unlimited capacity is claimed. Keep the edge and operating-system images patched, monitor errors/latency/queue depth/disk space, rotate secrets when needed, and rerun package audits before each release. Add MFA/SSO if required by your operational threat model. Never use demo accounts or development servers publicly.

Production request logs omit query strings and reset-token paths. Do not enable verbose request/body logging around authentication, uploads or private records. Restrict access and retention for audit logs and backups.
