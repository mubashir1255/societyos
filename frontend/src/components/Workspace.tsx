"use client";
import Link from "next/link";
import { useCallback, useEffect, useState, type CSSProperties } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  apiPath,
  readPage,
  safePath,
  text,
  type Payload,
  type Submit,
} from "@/lib/api";
import { DynamicForm, Action } from "./Forms";
import { Detail, Empty, List } from "./Records";
import { Availability, Dashboard, Gate, Platform, Reports } from "./Views";
export default function Workspace() {
  const pathname = usePathname(),
    params = useSearchParams(),
    router = useRouter(),
    path = pathname + (params.size ? "?" + params.toString() : "");
  const [payload, setPayload] = useState<Payload | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [revision, setRevision] = useState(0),
    [formKey, setFormKey] = useState(0),
    [menu, setMenu] = useState(false),
    [filter, setFilter] = useState(""),
    [install, setInstall] = useState<any>(null);
  const follow = useCallback(
    (v: string) => {
      const next = safePath(v);
      if (next === path) setRevision((n) => n + 1);
      else router.push(next);
    },
    [path, router],
  );
  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError("");
    setMenu(false);
    readPage(path, c.signal)
      .then((p) => {
        if (p.redirect) follow(p.redirect);
        else setPayload(p);
      })
      .catch((e) => {
        if (e.name !== "AbortError") {
          setPayload(null);
          setError(e.message);
        }
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [path, revision, follow]);
  useEffect(() => {
    if ("serviceWorker" in navigator)
      void navigator.serviceWorker.register("/sw.js");
    const f = (e: Event) => {
      e.preventDefault();
      setInstall(e);
    };
    window.addEventListener("beforeinstallprompt", f);
    return () => window.removeEventListener("beforeinstallprompt", f);
  }, []);
  const submit: Submit = async (target, data) => {
    const seed = await readPage("/session/");
    const r = await fetch(apiPath(target), {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-CSRFToken": seed.session.csrf },
      cache: "no-store",
    });
    const p = await r.json();
    if (!r.ok)
      throw Error(
        p.detail ||
          (p.data?.throttled
            ? "Too many login attempts. Try again in 15 minutes."
            : "Unable to complete the request."),
      );
    if (p.redirect) follow(p.redirect);
    else if (target === path || target.split("?")[0] === pathname) {
      setPayload(p);
      setFormKey((n) => n + 1);
    } else setRevision((n) => n + 1);
  };
  const s = payload?.session,
    d = payload?.data || {},
    authenticated = !!s?.user,
    authPage = !authenticated && payload?.page.startsWith("registration/"),
    platform = s?.user?.role === "platform_admin",
    nav = s?.navigation || [];
  function form() {
    return (
      <>
        <div className="heading">
          <div>
            <p className="eyebrow">
              {pathname === "/profile/" ? "YOUR ACCOUNT" : "WORKSPACE"}
            </p>
            <h1>{d.title || "Update record"}</h1>
            {d.subtitle && <p>{d.subtitle}</p>}
          </div>
        </div>
        {pathname === "/profile/" && (
          <section className="panel profile-actions">
            <Link className="button secondary" href="/password-change/">
              Change password
            </Link>
            <span>
              {s?.user?.email_verified
                ? "Email verified"
                : "Email not verified"}
            </span>
            {!s?.user?.email_verified && (
              <Action
                path="/verify-email/send/"
                submit={submit}
                buttons={[{ label: "Send verification email", action: "send" }]}
              />
            )}
          </section>
        )}
        <section className="panel form-panel">
          <DynamicForm
            key={path + formKey}
            schema={d.form}
            path={path}
            lines={d.lines}
            submit={submit}
            button={
              pathname.endsWith("/new/") ? "Create record" : "Save changes"
            }
          />
        </section>
      </>
    );
  }
  function content() {
    switch (payload?.page) {
      case "api_docs":
        return (
          <section className="panel">
            <p className="eyebrow">DEVELOPER REFERENCE</p>
            <h1>SocietyOS API</h1>
            <p>
              The versioned API uses the same permissions and society boundaries
              as this workspace.
            </p>
            <p>
              <a
                className="button secondary"
                href="/api/v1/schema/?format=json"
              >
                Open OpenAPI schema
              </a>
            </p>
            <h2>Mobile authentication</h2>
            <p>
              POST email and password to <code>/api/v1/auth/token/</code>. Send
              the returned token in the <code>Authorization: Token …</code>{" "}
              header. Tokens expire after 24 hours and rotate on sign-in.
            </p>
            <h2>Resources & workflows</h2>
            <p>
              List resources at <code>/api/v1/properties/</code>,{" "}
              <code>/api/v1/invoices/</code>, <code>/api/v1/visitors/</code> and
              the other endpoints in the schema. Use each record’s{" "}
              <code>workflow/</code> endpoint for payments, transitions and gate
              actions.
            </p>
            <p>
              Web sessions require the CSRF token from{" "}
              <code>/api/ui/session/</code> for mutations. All production
              requests must use the HTTPS frontend address.
            </p>
          </section>
        );
      case "dashboard":
        return <Dashboard d={d} />;
      case "list":
        return <List d={d} path={path} />;
      case "detail":
        return (
          <Detail
            d={d}
            submit={submit}
            canPay={s?.permissions.payments?.create}
          />
        );
      case "form":
        return form();
      case "control":
        return (
          <>
            <div className="heading">
              <div>
                <p className="eyebrow">SOCIETY ADMINISTRATION</p>
                <h1>Control centre</h1>
                <p>Branding, approvals and operating policies.</p>
              </div>
            </div>
            <div className="quick-links">
              <Link href="/app/users/">Users & permissions ↗</Link>
              <Link href="/app/approvals/">Approval centre ↗</Link>
              <Link href="/app/audit/">Audit trail ↗</Link>
              <Link href="/app/deliveries/">Delivery log ↗</Link>
            </div>
            <section className="panel">
              <DynamicForm
                key={path + formKey}
                path={path}
                schema={d.form}
                submit={submit}
              />
            </section>
          </>
        );
      case "platform":
        return <Platform key={formKey} d={d} path={path} submit={submit} />;
      case "gate":
        return <Gate d={d} submit={submit} />;
      case "reports":
        return <Reports d={d} />;
      case "availability":
        return <Availability d={d} />;
      case "operations":
        return (
          <>
            <div className="heading">
              <h1>{d.title}</h1>
              <a
                className="button secondary"
                href={
                  "/api/ui/reports/operations/?kind=" + d.kind + "&format=csv"
                }
              >
                CSV ↓
              </a>
            </div>
            <section className="panel">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.rows.map(([k, v]: any[], i: number) => (
                      <tr key={i}>
                        <td>{k}</td>
                        <td>{text(v)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        );
      case "search":
        return (
          <>
            <div className="heading">
              <h1>Results for “{d.query}”</h1>
            </div>
            <section className="panel">
              <form action="/search/" className="search-row">
                <input
                  name="q"
                  aria-label="Search your society"
                  defaultValue={d.query}
                />
                <button>Search</button>
              </form>
              {d.results.length ? (
                <div className="mini-list">
                  {d.results.map((r: any) => (
                    <Link key={r.module + r.object.id} href={r.object.url}>
                      <strong>{r.object.label}</strong>
                      <span>{r.module} ↗</span>
                    </Link>
                  ))}
                </div>
              ) : (
                <Empty title="No matching records" />
              )}
            </section>
          </>
        );
      case "reminders":
        return (
          <section className="panel">
            <h1>Payment reminders</h1>
            <p>
              Send reminders for outstanding invoices. Duplicate reminders on
              the same day are skipped.
            </p>
            <Action
              path={path}
              submit={submit}
              buttons={[{ label: "Send reminders", action: "send" }]}
            />
          </section>
        );
      case "print":
        return (
          <section className="panel print-panel">
            <h1>{s?.society?.name}</h1>
            <p>DPO Habitat · {d.module}</p>
            <h2>{d.obj.label}</h2>
            <dl className="details">
              {(
                d.fields ||
                Object.entries(d.obj).filter(
                  ([k]) => !["url", "pdf_url", "id", "label"].includes(k),
                )
              ).map(([k, v]: any[], i: number) => (
                <div key={i}>
                  <dt>{k.replaceAll("_", " ")}</dt>
                  <dd>{text(v)}</dd>
                </div>
              ))}
            </dl>
            {d.items && (
              <table>
                <tbody>
                  {d.items.map((i: any, j: number) => (
                    <tr key={j}>
                      <td>{i.description}</td>
                      <td>{i.quantity}</td>
                      <td>PKR {i.amount}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {d.module === "visitors" && (
              <img
                src={`/api/ui/qr/${d.obj.id}/`}
                width={200}
                height={200}
                alt="Visitor QR pass"
              />
            )}
            <div className="buttons no-print">
              <button onClick={() => window.print()}>Print</button>
              <a className="button secondary" href={d.obj.pdf_url}>
                PDF ↓
              </a>
            </div>
          </section>
        );
      case "registration/reset_complete":
      case "registration/reset_done":
        return (
          <section className="panel">
            <h1>{d.title}</h1>
            <p>{d.message}</p>
            <Link className="button" href="/login/">
              Return to sign in
            </Link>
          </section>
        );
      default:
        return d.form ? (
          form()
        ) : (
          <section className="panel">
            <h1>{d.title || "SocietyOS"}</h1>
            <p>{d.message || "Page unavailable."}</p>
          </section>
        );
    }
  }
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      {authenticated && (
        <>
          <aside className={"sidebar " + (menu ? "open" : "")}>
            <Link className="brand" href={platform ? "/platform/" : "/"}>
              <span className="brand-mark">
                {s?.society?.logo ? (
                  <img
                    src={s.society.logo}
                    width={34}
                    height={34}
                    alt="Society logo"
                  />
                ) : (
                  "H"
                )}
              </span>
              <span>
                DPO HABITAT<small>SocietyOS</small>
              </span>
            </Link>
            <div className="workspace-name">
              <span>▦</span>
              <div>
                <strong>{s?.society?.name || "Platform workspace"}</strong>
                <small>{s?.user?.role.replaceAll("_", " ")}</small>
              </div>
            </div>
            <div className="nav-search">
              <input
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder="Find a module…"
                aria-label="Find a module"
              />
            </div>
            <nav aria-label="Main navigation">
              <p className="nav-label">WORKSPACE</p>
              <Link
                className={
                  pathname === "/" || pathname === "/platform/" ? "active" : ""
                }
                href={platform ? "/platform/" : "/"}
              >
                <span>⌂</span>
                {platform ? "Societies" : "Overview"}
              </Link>
              {nav
                .filter((n) =>
                  n.label.toLowerCase().includes(filter.toLowerCase()),
                )
                .map((n) => (
                  <Link
                    key={n.key}
                    className={
                      pathname.startsWith("/app/" + n.key + "/") ? "active" : ""
                    }
                    href={"/app/" + n.key + "/"}
                  >
                    <span>{n.icon}</span>
                    {n.label}
                  </Link>
                ))}
              {s?.permissions.visitors?.gate && (
                <Link href="/gate/">
                  <span>◈</span>Security gate
                </Link>
              )}
              {s?.permissions.invoices?.export && (
                <Link href="/reports/">
                  <span>↗</span>Financial reports
                </Link>
              )}
              {s?.permissions.invoices?.create && (
                <Link href="/billing/bulk/">
                  <span>▣</span>Bulk billing
                </Link>
              )}
              {["complaints", "security", "facilities", "staff"].map(
                (kind, i) =>
                  s?.permissions[
                    ["complaints", "visitors", "bookings", "staff"][i]
                  ]?.export && (
                    <Link key={kind} href={"/reports/operations/?kind=" + kind}>
                      <span>↗</span>
                      {kind[0].toUpperCase() + kind.slice(1)} report
                    </Link>
                  ),
              )}
              {s?.user?.role === "society_admin" && (
                <Link href="/control/">
                  <span>⚙</span>Control centre
                </Link>
              )}
            </nav>
            <div className="sidebar-foot">
              <Link href="/api-docs/">API reference ↗</Link>
              <p>
                <i /> Community, connected.
              </p>
            </div>
          </aside>
          <button
            className={"backdrop " + (menu ? "show" : "")}
            aria-label="Close navigation"
            onClick={() => setMenu(false)}
          />
        </>
      )}
      <div
        className={authenticated ? "workspace" : "guest"}
        style={
          s?.society?.color && /^#[0-9a-fA-F]{6}$/.test(s.society.color)
            ? ({ "--teal": s.society.color } as CSSProperties)
            : undefined
        }
      >
        {authenticated ? (
          <header className="topbar">
            <div>
              <button
                className="menu-button secondary"
                aria-label="Open navigation"
                onClick={() => setMenu(!menu)}
              >
                ☰
              </button>
              <span className="breadcrumb">
                Workspace <span>/</span> {d.title || "Overview"}
              </span>
            </div>
            <div className="top-actions">
              {!platform && (
                <Link href="/search/" className="top-search">
                  Search society ⌕
                </Link>
              )}
              {install && (
                <button
                  className="small secondary"
                  onClick={async () => {
                    await install.prompt();
                    setInstall(null);
                  }}
                >
                  Install app
                </button>
              )}
              <Link
                className="avatar"
                href="/profile/"
                aria-label="Your profile"
              >
                {s?.user?.name.charAt(0).toUpperCase()}
              </Link>
              <button
                className="quiet"
                onClick={() =>
                  submit("/logout/", new FormData()).catch((e) =>
                    setError(e.message),
                  )
                }
              >
                Sign out
              </button>
            </div>
          </header>
        ) : (
          <header className="guest-header">
            <Link className="brand" href="/login/">
              <span className="brand-mark">H</span>
              <span>
                DPO HABITAT<small>SocietyOS · Community, connected.</small>
              </span>
            </Link>
          </header>
        )}
        <main id="main" className={authPage ? "auth-layout" : "main-content"}>
          {loading ? (
            <div className="skeleton" aria-busy="true">
              <div />
              <div />
              <div />
              <p>Opening your workspace…</p>
            </div>
          ) : error ? (
            <section className="panel error-state" role="alert">
              <h1>Unable to open this page</h1>
              <p>{error}</p>
              <div className="buttons">
                <button onClick={() => setRevision((n) => n + 1)}>
                  Try again
                </button>
                <Link className="button secondary" href="/login/">
                  Sign in
                </Link>
                <Link className="button secondary" href="/">
                  Home
                </Link>
              </div>
            </section>
          ) : (
            <>
              {payload?.messages.map((m, i) => (
                <div role="status" key={i} className={"alert " + m.level}>
                  {m.text}
                </div>
              ))}
              {authPage ? (
                <>
                  <section className="auth-story">
                    <p className="eyebrow">DPO HABITAT / SOCIETYOS</p>
                    <h1>
                      A connected
                      <br />
                      community
                      <br />
                      starts here.
                    </h1>
                    <p>
                      One thoughtful workspace for residents, teams and
                      everything that makes your society home.
                    </p>
                    <div className="auth-art" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                      <span />
                    </div>
                    <div className="auth-features">
                      <span>Property & residents</span>
                      <span>Billing & payments</span>
                      <span>Safety & community</span>
                    </div>
                  </section>
                  <section className="auth-card">
                    <p className="eyebrow">YOUR COMMUNITY WORKSPACE</p>
                    <h2>{d.title || "Welcome back"}</h2>
                    {payload?.page === "registration/login" && (
                      <p className="muted">
                        Sign in with the email assigned by your administrator.
                      </p>
                    )}
                    {d.form ? (
                      <DynamicForm
                        key={path + formKey}
                        path={path}
                        schema={d.form}
                        submit={submit}
                        button={
                          payload?.page === "registration/login"
                            ? "Sign in →"
                            : "Continue"
                        }
                      />
                    ) : (
                      <p>
                        {d.message ||
                          "This link is invalid or has expired. Request a new password reset."}
                      </p>
                    )}
                    {payload?.page === "registration/login" ? (
                      <Link className="forgot" href="/password-reset/">
                        Forgot your password?
                      </Link>
                    ) : (
                      <Link className="forgot" href="/login/">
                        Back to sign in
                      </Link>
                    )}
                    <small className="auth-footer">
                      Private access · Managed by your society
                    </small>
                  </section>
                </>
              ) : (
                content()
              )}
            </>
          )}
        </main>
        {authenticated && (
          <footer>
            <span>DPO Habitat · SocietyOS</span>
            <span>Your community, connected.</span>
          </footer>
        )}
      </div>
    </>
  );
}
