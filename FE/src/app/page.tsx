"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";

export default function Home() {
  const router = useRouter();

  return (
    <main className="min-h-screen bg-gray-50 flex items-center justify-center p-6">
      <div className="w-full max-w-sm space-y-6 text-center">
        <h1 className="text-2xl font-semibold text-gray-900">
          Redocs 임시 허브
        </h1>
        <p className="text-sm text-gray-500 mb-8">
          아래 버튼으로 테스트 페이지로 이동하세요.
        </p>

        <div className="space-y-3">
          {/* 리뷰 페이지로 이동 */}
          <button
            onClick={() => router.push("/review")}
            className="w-full rounded-lg bg-gray-900 text-white py-3 text-sm font-medium hover:bg-black transition"
          >
            리뷰 페이지로 이동
          </button>

          {/* 업로드 페이지로 이동 */}
          <Link
            href="/upload"
            className="block w-full rounded-lg border border-gray-300 py-3 text-sm font-medium hover:bg-gray-50 transition"
          >
            파일 업로드로 이동
          </Link>
        </div>
      </div>
    </main>
  );
}
