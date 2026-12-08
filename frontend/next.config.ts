import type { NextConfig } from "next";
// STATIC_EXPORT=1 builds plain files for hosts without Node (PythonAnywhere):
// Django then serves the pages and the /api/* routes itself, and sends the
// security headers (apps/core/static_site.py). pageExtensions drops the Node-only
// API proxy (route.ts) from that build.
const staticExport = process.env.STATIC_EXPORT === "1";
const config: NextConfig = {
  output: staticExport ? "export" : "standalone",
  ...(staticExport ? { pageExtensions: ["tsx"] } : {}),
  poweredByHeader: false,
  trailingSlash: true,
  images: { unoptimized: true },
  ...(staticExport ? {} : { headers }),
};
async function headers() {
  return [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "same-origin" },
        {
          key: "Permissions-Policy",
          value: "camera=(self), microphone=(), geolocation=()",
        },
        {
          key: "Content-Security-Policy",
          value:
            "default-src 'self'; script-src 'self' 'unsafe-inline'" +
            (process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : "") +
            "; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'" +
            (process.env.NODE_ENV === "development" ? " ws: wss:" : "") +
            "; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
        },
      ],
    },
  ];
}
export default config;
