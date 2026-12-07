"use client";
import Link from "next/link";
import { text, type Submit } from "@/lib/api";
import { Action } from "./Forms";
export function Status({ value }: { value: any }) {
  return (
    <span
      className={"status " + text(value).toLowerCase().replaceAll(" ", "_")}
    >
      {text(value).replaceAll("_", " ")}
    </span>
  );
}
export function Empty({ title = "No records yet" }: { title?: string }) {
  return (
    <div className="empty">
      <span>◫</span>
      <h3>{title}</h3>
      <p>Records will appear here when they are added.</p>
    </div>
  );
}
export function List({ d, path }: { d: any; path: string }) {
  const p = d.page,
    base = path.split("?")[0];
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">YOUR WORKSPACE</p>
          <h1>{d.title}</h1>
          <p>
            {p.count} records · Page {p.number} of {p.pages}
          </p>
        </div>
        <div className="buttons">
          {d.can_export && d.module !== "users" && (
            <>
              <a
                className="button secondary"
                href={`/api/ui/app/${d.module}/export/`}
              >
                CSV ↓
              </a>
              <a
                className="button secondary"
                href={`/api/ui/app/${d.module}/export/?format=xlsx`}
              >
                Excel ↓
              </a>
            </>
          )}
          {d.can_create && (
            <Link className="button" href={base + "new/"}>
              + New record
            </Link>
          )}
        </div>
      </div>
      <section className="panel">
        <form className="search-row" action={base}>
          <input
            name="q"
            defaultValue={d.query}
            placeholder={"Search " + d.title.toLowerCase() + "…"}
            aria-label="Search records"
          />
          <button className="secondary">Search</button>
        </form>
        {d.rows.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {d.columns.map((c: string, i: number) => (
                    <th key={i}>{c}</th>
                  ))}
                  <th>
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {d.rows.map((r: any) => (
                  <tr key={r.obj.id}>
                    {r.values.map((v: any, i: number) => (
                      <td key={i}>
                        {i === 0 ? (
                          <Link className="record-link" href={r.obj.url}>
                            {text(v)}
                          </Link>
                        ) : d.columns[i].toLowerCase().includes("status") ? (
                          <Status value={v} />
                        ) : (
                          text(v)
                        )}
                      </td>
                    ))}
                    <td>
                      <Link aria-label={"Open " + r.obj.label} href={r.obj.url}>
                        ↗
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty />
        )}
        <div className="pagination">
          <small>{p.count} total records</small>
          <div className="buttons">
            {p.has_previous && (
              <Link
                className="button small secondary"
                href={
                  base +
                  "?q=" +
                  encodeURIComponent(d.query) +
                  "&page=" +
                  (p.number - 1)
                }
              >
                ← Previous
              </Link>
            )}
            {p.has_next && (
              <Link
                className="button small secondary"
                href={
                  base +
                  "?q=" +
                  encodeURIComponent(d.query) +
                  "&page=" +
                  (p.number + 1)
                }
              >
                Next →
              </Link>
            )}
          </div>
        </div>
      </section>
    </>
  );
}
export function Detail({
  d,
  submit,
  canPay = false,
}: {
  d: any;
  submit: Submit;
  canPay?: boolean;
}) {
  const m = d.module,
    o = d.obj,
    path = `/app/${m}/${o.id}/action/`;
  return (
    <>
      <div className="heading">
        <div>
          <Link className="eyebrow" href={"/app/" + m + "/"}>
            ← {m.toUpperCase()}
          </Link>
          <h1>{d.title}</h1>
          <p>Record details and available actions</p>
        </div>
        <div className="buttons">
          {o.pdf_url && (
            <>
              <Link className="button secondary" href={`/print/${m}/${o.id}/`}>
                Print
              </Link>
              <a className="button secondary" href={o.pdf_url}>
                PDF ↓
              </a>
            </>
          )}
          {d.can_edit && (
            <Link className="button" href={o.url + "edit/"}>
              Edit record
            </Link>
          )}
        </div>
      </div>
      <div className="detail-grid">
        <section className="panel">
          <h2>Overview</h2>
          {d.attachments?.map((a: any) =>
            a.image ? (
              <img
                className="record-photo"
                key={a.url}
                src={a.url}
                alt={a.label}
              />
            ) : (
              <a key={a.url} className="button secondary" href={a.url}>
                Download {a.label}
              </a>
            ),
          )}
          <dl className="details">
            {d.fields.map(([l, v]: any[], i: number) => (
              <div key={i}>
                <dt>{l}</dt>
                <dd>
                  {l.toLowerCase() === "status" ? (
                    <Status value={v} />
                  ) : (
                    text(v)
                  )}
                </dd>
              </div>
            ))}
          </dl>
          {d.items && (
            <>
              <h3>Invoice items</h3>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Description</th>
                      <th>Quantity</th>
                      <th>Amount (PKR)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((i: any, j: number) => (
                      <tr key={j}>
                        <td>{i.description}</td>
                        <td>{i.quantity}</td>
                        <td>{i.amount}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {m === "documents" && (
            <a className="button" href={`/api/ui/download/${o.id}/`}>
              Download document ↓
            </a>
          )}
        </section>
        <aside className="panel">
          <p className="eyebrow">WORKFLOW</p>
          <h2>Actions</h2>
          {m === "facilities" && (
            <Link className="button" href={`/facilities/${o.id}/availability/`}>
              Check availability
            </Link>
          )}
          {d.invoice_url && (
            <Link className="button secondary" href={d.invoice_url}>
              Booking invoice
            </Link>
          )}
          {m === "complaints" && (
            <Link className="button" href={`/complaints/${o.id}/comment/`}>
              Add comment
            </Link>
          )}
          {m === "invoices" && canPay && (
            <Link
              className="button"
              href={"/app/payments/new/?invoice=" + o.id}
            >
              Record payment
            </Link>
          )}
          {m === "visitors" && (
            <div className="pass">
              <img
                src={`/api/ui/qr/${o.id}/`}
                width="220"
                height="220"
                alt="Visitor QR pass"
              />
              <label htmlFor="pass-code">Pass code</label>
              <input id="pass-code" readOnly value={d.pass_token} />
              <small>
                Show this pass at the gate. Validity and entry history are
                checked on the server.
              </small>
            </div>
          )}
          {d.can_gate && (
            <Action
              path={path}
              submit={submit}
              buttons={[
                { label: "Allow entry", action: "entry" },
                { label: "Mark exit", action: "exit" },
                { label: "Deny", action: "deny", danger: true },
              ]}
            >
              <label>
                Gate
                <input name="gate" defaultValue="Main gate" />
              </label>
              <label>
                Note
                <textarea name="reason" maxLength={2000} />
              </label>
            </Action>
          )}
          {d.can_reverse && (
            <Action
              path={path}
              submit={submit}
              buttons={[
                { label: "Reverse payment", action: "reverse", danger: true },
              ]}
            >
              <label>
                Reversal reason
                <textarea name="reason" required maxLength={2000} />
              </label>
            </Action>
          )}
          {d.can_transition && (
            <Action
              path={path}
              submit={submit}
              buttons={[{ label: "Update complaint", action: "transition" }]}
            >
              <label>
                Next status
                <select name="status">
                  {[
                    "assigned",
                    "in_progress",
                    "on_hold",
                    "resolved",
                    "closed",
                    "open",
                    "rejected",
                  ].map((s) => (
                    <option key={s} value={s}>
                      {s.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Assign team member
                <select name="assigned_to">
                  <option value="">Keep current assignment</option>
                  {d.assignees.map((a: any) => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Public update
                <textarea name="reason" maxLength={4000} />
              </label>
            </Action>
          )}
          {d.can_transfer && (
            <Action
              path={path}
              submit={submit}
              buttons={[{ label: "Transfer ownership", action: "transfer" }]}
            >
              <label>
                New owner
                <select name="owner" required>
                  <option value="">Select owner</option>
                  {d.owners.map((a: any) => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </label>
            </Action>
          )}
          {d.can_approve && ["approvals", "bookings"].includes(m) && (
            <Action
              path={path}
              submit={submit}
              buttons={[
                { label: "Approve", action: "approved" },
                { label: "Reject", action: "rejected", danger: true },
              ]}
            >
              <label>
                Decision note
                <textarea name="reason" maxLength={2000} />
              </label>
            </Action>
          )}
          {d.can_cancel && (
            <Action
              path={path}
              submit={submit}
              buttons={[
                { label: "Cancel record", action: "cancel", danger: true },
              ]}
            >
              <label>
                Cancellation reason
                <textarea name="reason" required maxLength={2000} />
              </label>
            </Action>
          )}
          {m === "notifications" && (
            <Action
              path={path}
              submit={submit}
              buttons={[{ label: "Mark as read", action: "read" }]}
            />
          )}
        </aside>
      </div>
      {d.timeline?.length > 0 && (
        <section className="panel timeline">
          <h2>Activity</h2>
          {d.timeline.map((e: any) => (
            <article key={e.id}>
              <span />
              <div>
                <p>{e.message}</p>
                <small>{text(e.created_at)}</small>
              </div>
            </article>
          ))}
        </section>
      )}
    </>
  );
}
