const isDev = process.env.NODE_ENV === "development";
const explicitApiUrl = process.env.NEXT_PUBLIC_API_URL;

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
};

export default nextConfig;
