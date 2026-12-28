const isDev = process.env.NODE_ENV === "development";
const explicitApiUrl = process.env.NEXT_PUBLIC_API_URL;

function apiOrigin() {
  if (!explicitApiUrl) return null;
  try {
    return new URL(explicitApiUrl).origin;
  } catch {
    return null;
  }
}

/**
 * Production security headers. Development intentionally skips them so HMR
 * and React fast refresh keep working (they are enforced in production
 * deploys, where the app is served over HTTPS).
 */
function productionSecurityHeaders() {
  const api = apiOrigin();
  const connectSrc = ["'self'", "https://*.supabase.co"];
  if (api) connectSrc.push(api);
  return [
    {
      key: "Content-Security-Policy",
      // Next.js requires 'unsafe-inline' for hydration scripts; no 'unsafe-eval'.
      value: [
        `default-src 'self'`,
        `script-src 'self' 'unsafe-inline'`,
        `style-src 'self' 'unsafe-inline'`,
        `connect-src ${connectSrc.join(" ")}`,
        `img-src 'self' data:`,
        `font-src 'self'`,
        `frame-ancestors 'none'`,
        `base-uri 'self'`,
        `form-action 'self'`,
      ].join("; "),
    },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "no-referrer" },
    { key: "X-Permitted-Cross-Domain-Policies", value: "none" },
    {
      key: "Permissions-Policy",
      value: "camera=(), microphone=(), geolocation=(), payment=()",
    },
    {
      key: "Strict-Transport-Security",
      value: "max-age=63072000; includeSubDomains",
    },
  ];
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  eslint: { ignoreDuringBuilds: true },
  typescript: { ignoreBuildErrors: false },
  /**
   * In dev, "/api/*" is same-origin and proxied to the local FastAPI backend.
   * In production, the frontend calls the API through NEXT_PUBLIC_API_URL
   * (same-origin rewrite is disabled); if that is unset a same-origin /api/*
   * is used and the backend must be hosted on the same origin.
   */
  async rewrites() {
    if (!isDev || explicitApiUrl) return [];
    const destination =
      process.env.API_PROXY_TARGET ?? "http://localhost:8471";
    return [
      {
        source: "/api/:path*",
        destination: `${destination}/api/:path*`,
      },
    ];
  },
  async headers() {
    if (isDev) return [];
    return [{ source: "/(.*)", headers: productionSecurityHeaders() }];
  },
};

export default nextConfig;
