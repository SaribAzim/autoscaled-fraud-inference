import type { NextConfig } from "next";

// Static export: the site is plain HTML/JS/CSS, so it can be hosted free on Vercel,
// Netlify or Cloudflare Pages. It replays recorded runs, so it never needs a backend.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
  // Tailwind v4 is wired in through Turbopack in this Next.js version.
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
