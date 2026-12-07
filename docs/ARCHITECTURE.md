# Architecture and preservation of behavior

The frontend is a Next.js App Router application in TypeScript. `Workspace.tsx` coordinates navigation and JSON view models; `Forms.tsx`, `Records.tsx` and `Views.tsx` contain reusable screens. The same-origin route handler forwards authorized requests to Django. The browser never receives internal proxy credentials or database configuration.

Django remains the source of business rules. The JSON UI adapter serializes existing validated forms, scoped querysets, permission decisions and workflow results. This keeps invoicing, payments, approvals and visitor/booking state transitions in their existing service layer rather than duplicating rules in React. The versioned REST API remains available for mobile clients. `/api-docs/` links the authenticated OpenAPI schema.

## Request paths

| Public path | Purpose | Internal destination |
| --- | --- | --- |
| `/`, `/app/*`, `/profile/`, `/gate/`, `/platform/` | Next.js screens | React application |
| `/api/ui/*` | Session-protected JSON forms, actions, private files and reports | Django UI adapter |
| `/api/v1/*` | Versioned mobile/integration API | Django REST Framework |
| `/api/health/` | Database readiness | Django SELECT 1 |

Django no longer serves application HTML pages. The old frontend browser URLs continue to exist on Next.js. API data stays private/no-store. The service worker supports installation but uses network requests, preserving session revocation and avoiding shared-device cached data.

## Concurrency and scaling

Invoices, payments, quota checks, facility reservations and approval transitions use database transactions and existing row locks. MySQL is required in production; the included concurrency tests must run there before a live rollout. Sessions reside in MySQL; production throttling/reset controls use shared Redis. Gunicorn workers recycle periodically, timeouts are bounded and the delivery worker has a shutdown signal handler.

The supplied Compose stack runs Nginx, Next.js, Django, a delivery worker, MySQL and Redis as distinct services. Only Nginx publishes ports. The migration service runs once before backend/worker start. Persistent volumes hold MySQL and private media. Backends share the same private-media mount on that host.

This separation allows independent capacity tuning but does not itself make the system highly available. Before multi-host deployment, move MySQL/Redis to managed shared services, mount consistent shared private storage (or implement quota-aware object storage), add health-aware load balancing and verify behavior under load. Do not put private responses behind a public CDN cache. Keep build versions aligned when rolling out multiple Next.js replicas.

The original schema and product services are preserved. Original product specification/roadmap files are retained under docs for reference; aspirational integrations described there are not claims of newly implemented functionality.
