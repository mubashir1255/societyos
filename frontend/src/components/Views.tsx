"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { text, type Submit } from "@/lib/api";
import { DynamicForm, Action } from "./Forms";
import { Status, Empty } from "./Records";
function Mini({ items, title }: { items: any[]; title: string }) {
  return items.length ? (
    <div className="mini-list">
      {items.map((o) => (
        <Link key={o.id} href={o.url}>
          <div>
            <strong>{o.title || o.name || o.label}</strong>
            <small>{o.property_label || o.purpose || "Community update"}</small>
          </div>
          <Status value={o.status || o.priority || "New"} />
        </Link>
      ))}
    </div>
  ) : (
    <Empty title={title} />
  );
}
export function Dashboard({ d }: { d: any }) {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">COMMUNITY OVERVIEW</p>
          <h1>
            {d.resident_mode
              ? "A place to feel at home."
              : "Your community, at a glance."}
          </h1>
          <p>Everything you need to keep your society moving.</p>
        </div>
        <span className="live">
          <i /> Live workspace
        </span>
      </div>
      <div className="stats">
        {d.cards.map(([l, v, n]: any[], i: number) => (
          <article key={l}>
            <div>
              {l}
              <span>{["↗", "◈", "☷", "◎"][i % 4]}</span>
            </div>
            <strong>{text(v)}</strong>
            <small>{n}</small>
          </article>
        ))}
      </div>
      <div className="dashboard-grid">
        {d.show_finance && (
          <section className="panel">
            <div className="section-heading">
              <div>
                <p className="eyebrow">FINANCIAL ACTIVITY</p>
                <h2>Collections over time</h2>
              </div>
              <Link href="/app/payments/">View payments ↗</Link>
            </div>
            <div
              className="chart"
              role="img"
              aria-label={
                "Monthly collections: " +
                d.trend.map((t: any) => t.label + " PKR " + t.value).join(", ")
              }
            >
              {d.trend.map((t: any, i: number) => (
                <div className="chart-column" key={i}>
                  <span>{Number(t.value).toLocaleString()}</span>
                  <div className="bar-track">
                    <div className="bar" style={{ height: t.height + "%" }} />
                  </div>
                  <small>{t.label}</small>
                </div>
              ))}
            </div>
          </section>
        )}
        <section className="panel community">
          <div className="buildings" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </div>
          <p className="eyebrow">DPO HABITAT</p>
          <h2>
            Better living.
            <br />
            Connected communities.
          </h2>
          <p>Manage everyday needs, stay informed, and make things happen.</p>
          {d.property_count > 0 && (
            <div className="occupancy">
              <strong>
                {d.occupied} / {d.property_count}
              </strong>
              <span>properties occupied</span>
            </div>
          )}
        </section>
        {d.show_complaints && (
          <section className="panel">
            <div className="section-heading">
              <h2>Recent complaints</h2>
              <Link href="/app/complaints/">View all ↗</Link>
            </div>
            <Mini items={d.complaints} title="All quiet here" />
          </section>
        )}
        {d.show_visitors && (
          <section className="panel">
            <div className="section-heading">
              <h2>Visitor activity</h2>
              <Link href="/app/visitors/">View all ↗</Link>
            </div>
            <Mini items={d.visitors} title="No recent visitors" />
          </section>
        )}
        {d.show_notices && (
          <section className="panel wide">
            <div className="section-heading">
              <h2>Community noticeboard</h2>
              <Link href="/app/notices/">All notices ↗</Link>
            </div>
            <div className="notices">
              {d.notices.length ? (
                d.notices.map((n: any) => (
                  <Link className="notice" key={n.id} href={n.url}>
                    <Status value={n.priority} />
                    <h3>{n.title}</h3>
                    <p>{n.body}</p>
                    <span>Read notice ↗</span>
                  </Link>
                ))
              ) : (
                <Empty title="No current notices" />
              )}
            </div>
          </section>
        )}
      </div>
    </>
  );
}
function Scanner() {
  const router = useRouter(),
    video = useRef<HTMLVideoElement>(null),
    stream = useRef<MediaStream | null>(null),
    timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const [error, setError] = useState(""),
    [active, setActive] = useState(false);
  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    if (timer.current) clearInterval(timer.current);
    setActive(false);
  }
  useEffect(
    () => () => {
      stream.current?.getTracks().forEach((t) => t.stop());
      if (timer.current) clearInterval(timer.current);
    },
    [],
  );
  async function start() {
    try {
      const D = (window as any).BarcodeDetector;
      if (!D)
        throw Error(
          "Camera scanning is unavailable in this browser. Enter the pass code below.",
        );
      setError("");
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      setActive(true);
      if (video.current) {
        video.current.srcObject = stream.current;
        await video.current.play();
      }
      const detector = new D({ formats: ["qr_code"] });
      let busy = false;
      timer.current = setInterval(async () => {
        if (!video.current || busy) return;
        busy = true;
        try {
          const found = await detector.detect(video.current);
          if (found[0]) {
            let token = found[0].rawValue;
            try {
              token = new URL(token).searchParams.get("token") || token;
            } catch {}
            stop();
            router.push("/gate/?token=" + encodeURIComponent(token));
          }
        } catch {
        } finally {
          busy = false;
        }
      }, 600);
    } catch (e) {
      stop();
      setError((e as Error).message);
    }
  }
  return (
    <div className="scanner">
      <video ref={video} hidden={!active} playsInline muted />
      <button
        type="button"
        className="secondary"
        onClick={active ? stop : start}
      >
        {active ? "Stop camera" : "Scan QR with camera"}
      </button>
      {error && <p className="muted">{error}</p>}
    </div>
  );
}
export function Gate({ d, submit }: { d: any; submit: Submit }) {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">SECURITY DESK</p>
          <h1>Gate control</h1>
          <p>Validate passes and manage entry and exit.</p>
        </div>
        <Link className="button" href="/app/visitors/new/">
          + Register visitor
        </Link>
      </div>
      <div className="detail-grid">
        <section className="panel">
          <h2>Validate a visitor pass</h2>
          <Scanner />
          <form className="search-row" action="/gate/">
            <input
              name="token"
              aria-label="Pass code"
              defaultValue={d.token}
              placeholder="Paste pass code"
              required
            />
            <button>Look up</button>
          </form>
          {d.found ? (
            <div className="pass-result">
              <Status value={d.found.status} />
              <h2>{d.found.name}</h2>
              <p>
                {d.found.property_label} · {d.found.purpose}
              </p>
              <small>Valid until {text(d.found.expires)}</small>
              <p>
                <Link href={d.found.url}>View full pass ↗</Link>
              </p>
              <Action
                path={`/app/visitors/${d.found.id}/action/`}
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
                  <input name="reason" />
                </label>
              </Action>
            </div>
          ) : d.token ? (
            <div className="alert error">
              No pass matches this code in your society.
            </div>
          ) : (
            <p className="muted">Scan the QR or paste a code to get started.</p>
          )}
        </section>
        <section className="panel">
          <h2>Currently inside</h2>
          <Mini items={d.inside} title="No visitors inside" />
        </section>
      </div>
      <section className="panel">
        <h2>Expected visitors</h2>
        <Mini items={d.expected} title="No expected visitors" />
      </section>
    </>
  );
}
export function Platform({
  d,
  path,
  submit,
}: {
  d: any;
  path: string;
  submit: Submit;
}) {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">PLATFORM ADMINISTRATION</p>
          <h1>Society workspaces</h1>
          <p>Onboarding, subscriptions and plan limits.</p>
        </div>
        <a className="button" href="#create-society">
          + Add society
        </a>
      </div>
      <div className="society-grid">
        {d.societies.map((s: any) => (
          <article className="panel" key={s.id}>
            <div className="section-heading">
              <Status value={s.active ? "Active" : "Suspended"} />
              <small>{s.plan}</small>
            </div>
            <h2>{s.name}</h2>
            <dl className="details">
              {[
                ["Property limit", s.property_limit],
                ["Staff limit", s.staff_limit],
                ["Storage", s.storage_limit_mb + " MB"],
                ["Visitors per month", s.monthly_visitor_limit],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            <Link className="button secondary" href={`/platform/${s.id}/edit/`}>
              Edit plan & limits
            </Link>
            <Action
              path={`/platform/${s.id}/toggle/`}
              submit={submit}
              buttons={[
                {
                  label: s.active ? "Suspend society" : "Activate society",
                  action: "toggle",
                  danger: s.active,
                },
              ]}
            />
          </article>
        ))}
      </div>
      <section className="panel" id="create-society">
        <h2>Create society & initial administrator</h2>
        <DynamicForm
          schema={d.form}
          path={path}
          submit={submit}
          button="Create society"
        />
      </section>
    </>
  );
}
export function Reports({ d }: { d: any }) {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">FINANCIAL REPORTS</p>
          <h1>Outstanding & aging</h1>
          <p>Total outstanding: PKR {Number(d.total).toLocaleString()}</p>
        </div>
        <Link className="button" href="/billing/reminders/">
          Send reminders
        </Link>
      </div>
      <div className="stats">
        {d.aging.map(([k, v]: any[]) => (
          <article key={k}>
            <div>{k}</div>
            <strong>PKR {Number(v).toLocaleString()}</strong>
          </article>
        ))}
      </div>
      <section className="panel">
        <h2>Outstanding invoices</h2>
        {d.defaulters.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Property</th>
                  <th>Due date</th>
                  <th>Outstanding (PKR)</th>
                </tr>
              </thead>
              <tbody>
                {d.defaulters.map((i: any) => (
                  <tr key={i.id}>
                    <td>
                      <Link href={i.url}>{i.label}</Link>
                    </td>
                    <td>{i.property_label}</td>
                    <td>{i.due_date}</td>
                    <td>{i.outstanding}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No outstanding invoices" />
        )}
      </section>
      <div className="dashboard-grid">
        {d.groups.map(([label, rows]: any[]) => (
          <section className="panel" key={label}>
            <h2>By {label.toLowerCase()}</h2>
            <div className="table-scroll">
              <table>
                <tbody>
                  {rows.map(([k, v]: any[], i: number) => (
                    <tr key={i}>
                      <td>{k}</td>
                      <td>PKR {Number(v).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
export function Availability({ d }: { d: any }) {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">FACILITY AVAILABILITY</p>
          <h1>{d.facility.name}</h1>
          <p>
            Capacity {d.facility.capacity} · PKR {d.facility.price} per
            reservation
          </p>
        </div>
        <Link className="button" href="/app/bookings/new/">
          Book facility
        </Link>
      </div>
      <section className="panel">
        <p>
          Open {d.facility.opens} – {d.facility.closes} · Maximum{" "}
          {d.facility.max_duration_minutes} minutes
        </p>
        <p>{d.facility.rules}</p>
        <h2>Reserved & unavailable times</h2>
        {d.slots.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Starts</th>
                  <th>Ends</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {d.slots.map((s: any[], i: number) => (
                  <tr key={i}>
                    {s.map((v, j) => (
                      <td key={j}>{text(v)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No upcoming reservations" />
        )}
      </section>
    </>
  );
}
