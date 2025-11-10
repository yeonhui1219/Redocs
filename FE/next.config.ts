import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  reactCompiler: true,
  // Docker 빌드 시 standalone 서버 구조 생성 (필수!)
  output: "standalone",

  async headers() {
    return [
      {
        // 플러그인 경로를 포함한 모든 경로에 이 설정을 적용합니다.
        source: "/:path*",
        headers: [
          {
            key: "Access-Control-Allow-Origin",
            value: "*", // 개발 중에는 모든 도메인의 요청을 허용합니다.
          },
          {
            key: "Access-Control-Allow-Methods",
            value: "GET, OPTIONS, HEAD", // 허용할 HTTP 메소드
          },
        ],
      },
    ];
  },
};

export default nextConfig;
