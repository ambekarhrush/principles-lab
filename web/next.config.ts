import type { NextConfig } from "next";

// A static export (P10, Step 10): every page is HTML built from web/public/data/*.json, which
// `make export` writes from the committed reports. Cache Components and Partial Prefetching are
// not supported with `output: "export"` (node_modules/next/dist/docs/app/guides/static-exports.md).
// Styling is plain CSS: app/(site)/globals.css for the site, app/(desk)/desk.css for the dashboard.
const nextConfig: NextConfig = {
  output: "export",
  // GitHub Pages serves a project site under /<repo>/; the workflow sets PAGES_BASE_PATH.
  basePath: process.env.PAGES_BASE_PATH || "",
  trailingSlash: true, // each page is a folder index, so any static server can serve out/
  experimental: {
    globalNotFound: true, // two root layouts need their own 404: app/global-not-found.tsx
    agentUpgrade: false, // with agentRules below: otherwise `next dev` writes an AGENTS.md here
  },
  devIndicators: false, // the dashboard is presented from `next dev`; errors still show
  agentRules: false,
};

export default nextConfig;
