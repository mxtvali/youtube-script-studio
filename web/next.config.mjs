/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Local-first desktop-style app: no image optimization server needed.
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
