/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  eslint: { ignoreDuringBuilds: true },
  typescript: { ignoreBuildErrors: false },
  /**
   * The app is served from the same Next.js origin; all API calls are
   * same-origin ("/api/*") and proxied to the FastAPI backend.
   *
   * In dev this hits the local backend; in production, set
   * NEXT_PUBLIC_API_URL (e.g. https://api.example.com) and rewrite is not used.
   */
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8471/api/:path*",
      },
    ];
  },
};

export default nextConfig;
