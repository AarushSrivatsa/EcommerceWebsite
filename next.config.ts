import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverExternalPackages: [
    "postgres",
    "@remotion/bundler",
    "@remotion/renderer",
    "three",
  ],
  poweredByHeader: false,
};

export default nextConfig;