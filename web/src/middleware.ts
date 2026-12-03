import { NextResponse, type NextRequest } from "next/server";

// Runs before the /api rewrite in next.config.ts. It tells the API which visitor is asking (for its
// per-visitor limits) and proves the request came through this app (API_PROXY_SECRET, the same value
// as MANAS_PROXY_SECRET on the API). Incoming copies of both headers are dropped so a visitor can't
// set them. Vercel overwrites x-forwarded-for with the real client IP (its docs: "to prevent IP
// spoofing"). A self-hosted `next start` passes the visitor's own value through, so there the
// per-visitor key is only a best effort and the API's daily cap is the backstop.
export function middleware(req: NextRequest) {
  const headers = new Headers(req.headers);
  headers.delete("x-manas-proxy");
  headers.delete("x-manas-client-ip");
  const secret = process.env.API_PROXY_SECRET;
  if (secret) headers.set("x-manas-proxy", secret);
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0];
  if (ip?.trim()) headers.set("x-manas-client-ip", ip.trim());
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: "/api/:path*" };
