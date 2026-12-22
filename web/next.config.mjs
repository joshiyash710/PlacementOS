/** @type {import('next').NextConfig} */
const nextConfig = {
  // Fixed stack (CLAUDE.md): static export. The FastAPI app is a separate deploy;
  // the frontend ships as static HTML/JS and talks to it over HTTPS/WSS.
  output: "export",
  reactStrictMode: true,
  // Static export cannot use the built-in Image Optimization server.
  images: { unoptimized: true },
  // Trailing slashes keep static hosting (one file per route dir) predictable.
  trailingSlash: true,
};

export default nextConfig;
