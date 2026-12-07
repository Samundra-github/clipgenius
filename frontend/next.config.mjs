/** @type {import('next').NextConfig} */
const nextConfig = {
  images: {
    unoptimized: true,
  },
  async rewrites() {
    const internalApiUrl = process.env.INTERNAL_API_URL;
    if (!internalApiUrl) {
      return [];
    }
    const base = internalApiUrl.replace(/\/+$/, "");
    return [
      {
        source: "/api/:path*",
        destination: `${base}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
