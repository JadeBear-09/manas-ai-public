import type { NextConfig } from "next";

// The browser calls /api/* on this origin; Next forwards it to the FastAPI service.
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  // AyurParam answers can take a while on a cold GPU (model load plus generation), so the /api proxy
  // waits up to 3 minutes instead of the default 30 s. Self-hosted only: on Vercel the proxy limit is
  // 120 s, which is why the API gives up on the model after 100 s (render.yaml).
  experimental: { proxyTimeout: 180_000 },
  async headers() {
    // Result links carry the assessment id, so no Referer leaves the site; framing is refused so the
    // delete button cannot be clickjacked.
    const security = [
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ];
    return [{ source: "/:path*", headers: security }];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
