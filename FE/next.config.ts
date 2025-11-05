import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  reactCompiler: true,
// Docker 빌드 시 standalone 서버 구조 생성 (필수!)
  output: "standalone",
  reactStrictMode: false, // ★★★ true에서 false로 변경
};

export default nextConfig;
