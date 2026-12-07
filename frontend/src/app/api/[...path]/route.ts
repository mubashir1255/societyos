import { NextRequest, NextResponse } from "next/server";
export const dynamic = "force-dynamic";
export const runtime = "nodejs";
const MAX = 8 * 1024 * 1024;
async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  if (
    !["ui", "v1", "health"].includes(path[0]) ||
    path.some((s) => !/^[a-zA-Z0-9_.-]+$/.test(s) || s === "." || s === "..")
  )
    return NextResponse.json({ detail: "Unknown endpoint." }, { status: 404 });
  const backend = new URL(
    process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000",
  );
  const target = new URL("/api/" + path.join("/") + "/", backend);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  for (const key of [
    "cookie",
    "content-type",
    "x-csrftoken",
    "authorization",
    "origin",
    "referer",
    "accept",
  ]) {
    const v = request.headers.get(key);
    if (v) headers.set(key, v);
  }
  const publicOrigin = process.env.PUBLIC_ORIGIN || "http://127.0.0.1:3000";
  if (process.env.PROXY_SECRET) {
    headers.set("x-societyos-proxy-key", process.env.PROXY_SECRET);
    headers.set(
      "x-forwarded-proto",
      new URL(publicOrigin).protocol.replace(":", ""),
    );
  }
  if (process.env.TRUST_EDGE_PROXY === "1") {
    // CLIENT_IP_HEADER names the header the hosting edge sets. For a
    // comma-separated chain (x-forwarded-for), CLIENT_IP_HOPS counts from the
    // right: entries further left can be supplied by the client and spoofed.
    const name = (process.env.CLIENT_IP_HEADER || "x-real-ip").toLowerCase();
    const chain = (request.headers.get(name) || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const hops = Math.max(1, Number(process.env.CLIENT_IP_HOPS || 1));
    const ip = chain[chain.length - hops];
    if (process.env.LOG_CLIENT_IP_HEADERS === "1" && path[0] === "health")
      console.log(
        "client-ip headers:",
        JSON.stringify({
          "x-forwarded-for": request.headers.get("x-forwarded-for"),
          "x-real-ip": request.headers.get("x-real-ip"),
          "true-client-ip": request.headers.get("true-client-ip"),
          "cf-connecting-ip": request.headers.get("cf-connecting-ip"),
          chosen: ip,
        }),
      );
    if (ip && /^[a-fA-F0-9:.]{3,45}$/.test(ip)) headers.set("x-real-ip", ip);
  }
  if (
    path[0] === "ui" &&
    !["GET", "HEAD", "OPTIONS"].includes(request.method)
  ) {
    const allowed = (process.env.ALLOWED_ORIGINS || publicOrigin)
      .split(",")
      .map((s) => s.trim());
    if (!allowed.includes(request.headers.get("origin") || ""))
      return NextResponse.json(
        {
          detail:
            "Request origin is not allowed. Use the configured application address.",
        },
        { status: 403 },
      );
  }
  try {
    let body: ArrayBuffer | undefined;
    if (!["GET", "HEAD"].includes(request.method)) {
      if (Number(request.headers.get("content-length") || 0) > MAX)
        return NextResponse.json(
          { detail: "Request exceeds 8 MB." },
          { status: 413 },
        );
      const chunks: Uint8Array[] = [];
      let size = 0;
      const reader = request.body?.getReader();
      if (reader)
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > MAX) {
            await reader.cancel();
            return NextResponse.json(
              { detail: "Request exceeds 8 MB." },
              { status: 413 },
            );
          }
          chunks.push(value);
        }
      const bytes = new Uint8Array(size);
      let offset = 0;
      for (const c of chunks) {
        bytes.set(c, offset);
        offset += c.length;
      }
      body = bytes.buffer;
    }
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(60000),
    });
    const out = new Headers({ "Cache-Control": "private, no-store" });
    for (const k of [
      "content-type",
      "content-disposition",
      "retry-after",
      "x-content-type-options",
    ]) {
      const v = upstream.headers.get(k);
      if (v) out.set(k, v);
    }
    for (const cookie of upstream.headers.getSetCookie())
      out.append("set-cookie", cookie);
    const location = upstream.headers.get("location");
    if (location && upstream.status >= 300 && upstream.status < 400) {
      const dest = new URL(location, backend);
      if (dest.origin !== backend.origin)
        return NextResponse.json(
          { detail: "Invalid redirect." },
          { status: 502 },
        );
      let redirect =
        dest.pathname.replace(/^\/api\/ui(?=\/)/, "") + dest.search;
      if (redirect.startsWith("/login/")) {
        const next = (dest.searchParams.get("next") || "/").replace(
          /^\/api\/ui(?=\/)/,
          "",
        );
        redirect =
          "/login/?next=" +
          encodeURIComponent(
            next.startsWith("/") && !next.startsWith("//") ? next : "/",
          );
      }
      out.set("content-type", "application/json");
      return new NextResponse(JSON.stringify({ redirect }), { headers: out });
    }
    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: out,
    });
  } catch {
    return NextResponse.json(
      { detail: "The backend is unavailable. Check that Django is running." },
      { status: 502 },
    );
  }
}
export {
  proxy as GET,
  proxy as POST,
  proxy as PATCH,
  proxy as PUT,
  proxy as DELETE,
  proxy as OPTIONS,
  proxy as HEAD,
};
