import type { NextConfig } from "next";

// The browser always calls /api/v1 on this site's own origin, so the HttpOnly refresh cookie and
// the CSRF cookie work without CORS. What sits behind that path depends on where the app runs:
//
// - On Vercel, the repository's root vercel.json routes /api/* to the backend service before the
//   request reaches Next, so no rewrite is needed here.
// - Anywhere else (local development, or a frontend-only deployment with a separate backend),
//   Next forwards /api/v1/* to API_ORIGIN: the backend's origin, no path, default localhost:8000.
const apiOrigin = (process.env.API_ORIGIN ?? (process.env.VERCEL ? "" : "http://localhost:8000")).replace(/\/+$/, "");

const securityHeaders = [
  // No page of this app is meant to be embedded in another site.
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  async rewrites() {
    return apiOrigin ? [{ source: "/api/v1/:path*", destination: `${apiOrigin}/api/v1/:path*` }] : [];
  },
  async headers() {
    // The API rewrite is excluded: lesson PDFs are shown in a frame and must not inherit DENY.
    return [{ source: "/((?!api/).*)", headers: securityHeaders }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
