import type { NextConfig } from "next";

// A static export (P10, Step 10): every page is HTML built from web/public/data/*.json, which
// `make export` writes from the committed reports. Cache Components and Partial Prefetching are
// not supported with `output: "export"` (node_modules/next/dist/docs/app/guides/static-exports.md).
// Styling is plain CSS in app/globals.css, ported from the approved design preview.
const nextConfig: NextConfig = {
  output: "export",
  // GitHub Pages serves a project site under /<repo>/; the workflow sets PAGES_BASE_PATH.
  basePath: process.env.PAGES_BASE_PATH || "",
  trailingSlash: true, // each page is a folder index, so any static server can serve out/
};

export default nextConfig;
