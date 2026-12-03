import type { NextConfig } from "next";

// The browser talks to /api/v1 on this origin; Next forwards it to the FastAPI backend.
// Same-origin requests keep the HttpOnly refresh cookie and the CSRF cookie working without CORS.
// API_ORIGIN is the backend's origin (no path), for example https://api.example.com.
if (process.env.VERCEL && !process.env.API_ORIGIN) {
  // Without it every API call on a deployed site would go to localhost and fail at runtime.
  throw new Error("Set API_ORIGIN in the Vercel project's environment variables (the backend origin, https, no path).");
}
const apiOrigin = (process.env.API_ORIGIN ?? "http://localhost:8000").replace(/\/+$/, "");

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
    return [{ source: "/api/v1/:path*", destination: `${apiOrigin}/api/v1/:path*` }];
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
