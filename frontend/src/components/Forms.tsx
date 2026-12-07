"use client";
import { useState, useRef } from "react";
import { readPage, type Field, type FormSchema, type Submit } from "@/lib/api";
function Input({ f, path }: { f: Field; path: string }) {
  const [options, setOptions] = useState(f.choices || []),
    [query, setQuery] = useState(""),
    [error, setError] = useState("");
  const id = "field-" + f.name;
  const common = {
    id,
    name: f.name,
    required: f.required,
    maxLength: f.max_length || undefined,
    "aria-invalid": !!f.errors.length,
    "aria-describedby": id + "-help",
  };
  let input;
  if (f.type === "checkbox")
    input = (
      <input
        {...common}
        type="checkbox"
        required={false}
        defaultChecked={!!f.value}
      />
    );
  else if (f.type === "multiselect")
    input = (
      <select
        {...common}
        multiple
        size={8}
        defaultValue={Array.isArray(f.value) ? f.value.map(String) : []}
      >
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    );
  else if (f.type === "select")
    input = (
      <select {...common} defaultValue={String(f.value ?? "")}>
        <option value="">Select {f.label.toLowerCase()}</option>
        {options
          .filter(([v]) => v !== "")
          .map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
      </select>
    );
  else if (f.type === "textarea")
    input = (
      <textarea {...common} rows={4} defaultValue={String(f.value ?? "")} />
    );
  else if (f.type === "file")
    input = (
      <input
        {...common}
        type="file"
        accept={
          f.name === "photo" || f.name === "logo"
            ? ".png,.jpg,.jpeg"
            : ".pdf,.png,.jpg,.jpeg"
        }
      />
    );
  else
    input = (
      <input
        {...common}
        type={f.type}
        defaultValue={String(f.value ?? "")}
        min={f.min ?? undefined}
        max={f.max ?? undefined}
        step={f.type === "number" ? f.step : undefined}
        autoComplete={
          f.type === "password"
            ? "current-password"
            : f.name === "username"
              ? "username"
              : undefined
        }
      />
    );
  async function search() {
    try {
      setError("");
      const u = new URL(path, "http://local");
      u.searchParams.set("choices_field", f.name);
      u.searchParams.set("choices_q", query);
      const p = await readPage(u.pathname + u.search);
      setOptions(
        p.data.form.fields.find((x: Field) => x.name === f.name)?.choices || [],
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div
      className={
        "field " +
        (["textarea", "multiselect"].includes(f.type) ? "wide " : "") +
        (f.type === "checkbox" ? "check" : "")
      }
    >
      <label htmlFor={id}>
        {f.label}
        {f.required && f.type !== "checkbox" && (
          <span className="required"> *</span>
        )}
      </label>
      {input}
      {f.searchable && (
        <div className="option-search">
          <input
            aria-label={"Find " + f.label}
            value={query}
            placeholder="Search more options…"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void search();
              }
            }}
          />
          <button type="button" className="secondary small" onClick={search}>
            Find
          </button>
        </div>
      )}
      <small id={id + "-help"}>
        {f.help}
        {f.type === "multiselect"
          ? " Hold Ctrl / Command to select multiple options."
          : ""}
      </small>
      {[...f.errors, ...(error ? [error] : [])].map((e, i) => (
        <p key={i} className="error-text">
          {e}
        </p>
      ))}
    </div>
  );
}
export function DynamicForm({
  schema,
  path,
  submit,
  lines,
  button = "Save changes",
}: {
  schema: FormSchema;
  path: string;
  submit: Submit;
  lines?: any;
  button?: string;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [extra, setExtra] = useState<{ id: number; schema: FormSchema }[]>(
      (lines?.forms || []).map((schema: FormSchema, id: number) => ({
        id,
        schema,
      })),
    );
  const nextId = useRef(extra.length);
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await submit(path, data);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send} className="dynamic-form">
      {(error || schema.errors.length > 0) && (
        <div role="alert" className="alert error">
          {error}
          {schema.errors.map((e, i) => (
            <p key={i}>{e}</p>
          ))}
        </div>
      )}
      <div className="form-grid">
        {schema.fields.map((f) => (
          <Input key={f.name} f={f} path={path} />
        ))}
      </div>
      {lines && (
        <section className="extra-lines">
          <h3>Additional invoice items</h3>
          <input type="hidden" name="lines-TOTAL_FORMS" value={extra.length} />
          <input type="hidden" name="lines-INITIAL_FORMS" value="0" />
          {extra.map((s, i) => (
            <div className="line-item" key={s.id}>
              <div className="form-grid">
                {s.schema.fields.map((f) => (
                  <Input
                    key={f.name}
                    f={{
                      ...f,
                      name: f.name
                        .replace("__prefix__", String(i))
                        .replace(/lines-\d+-/, `lines-${i}-`),
                    }}
                    path={path}
                  />
                ))}
              </div>
              <button
                type="button"
                className="secondary small"
                onClick={() => setExtra(extra.filter((_, j) => j !== i))}
              >
                Remove item {i + 1}
              </button>
            </div>
          ))}
          {lines.errors?.map((e: string, i: number) => (
            <p className="error-text" key={i}>
              {e}
            </p>
          ))}
          <button
            type="button"
            className="secondary"
            disabled={extra.length >= 20}
            onClick={() =>
              setExtra([
                ...extra,
                { id: nextId.current++, schema: lines.template },
              ])
            }
          >
            + Add line item
          </button>
        </section>
      )}
      <div className="form-footer">
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : button}
        </button>
        <small>* Required fields</small>
      </div>
    </form>
  );
}
export function Action({
  path,
  submit,
  children,
  buttons,
}: {
  path: string;
  submit: Submit;
  children?: React.ReactNode;
  buttons: { label: string; action: string; danger?: boolean }[];
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const b = (e.nativeEvent as SubmitEvent)
      .submitter as HTMLButtonElement | null;
    if (b?.value) fd.set("action", b.value);
    setBusy(true);
    setError("");
    try {
      await submit(path, fd);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="action-form" onSubmit={send}>
      {children}
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
      <div className="buttons">
        {buttons.map((b) => (
          <button
            key={b.action}
            disabled={busy}
            name="action"
            value={b.action}
            className={b.danger ? "danger" : ""}
          >
            {busy ? "Working…" : b.label}
          </button>
        ))}
      </div>
    </form>
  );
}
