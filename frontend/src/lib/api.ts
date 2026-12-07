export type Field = {
  name: string;
  label: string;
  type: string;
  required: boolean;
  value: any;
  choices: [string, string][] | null;
  searchable: boolean;
  help: string;
  errors: string[];
  max_length?: number;
  min?: number;
  max?: number;
  step: string;
};
export type FormSchema = { fields: Field[]; errors: string[]; bound: boolean };
export type Payload = {
  page: string;
  data: Record<string, any>;
  session: {
    user: null | {
      id: number;
      name: string;
      email: string;
      role: string;
      email_verified: boolean;
    };
    society: null | { name: string; color: string; logo: string | null };
    navigation: { key: string; label: string; icon: string }[];
    csrf: string;
    permissions: Record<string, Record<string, boolean>>;
  };
  messages: { level: string; text: string }[];
  redirect?: string;
  detail?: string;
};
export type Submit = (path: string, data: FormData) => Promise<void>;
export const apiPath = (path: string) =>
  "/api/ui" + (path.startsWith("/") ? path : "/" + path);
export async function readPage(
  path: string,
  signal?: AbortSignal,
): Promise<Payload> {
  const r = await fetch(apiPath(path), {
    cache: "no-store",
    credentials: "same-origin",
    signal,
  });
  const p = await r.json();
  if (!r.ok)
    throw Error(
      p.detail ||
        (p.data?.throttled
          ? "Too many login attempts. Try again in 15 minutes."
          : "Unable to load this page."),
    );
  return p;
}
export function text(v: any): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "object") return v.label || JSON.stringify(v);
  return String(v);
}
export const safePath = (v: any) =>
  typeof v === "string" &&
  v.startsWith("/") &&
  !v.startsWith("//") &&
  !v.includes("\\")
    ? v
    : "/";
