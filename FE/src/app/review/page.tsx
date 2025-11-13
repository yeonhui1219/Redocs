// src/app/review/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import DraftingPanel from "@/components/DraftingPanel";
import { useDraftStore } from "@/store/draftStore";
import { createJob } from "@/utils/api"; // ✅ 유틸 함수 import

export default function ReviewPage() {
  const { jobId, setJobId } = useDraftStore();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // ✅ 페이지 진입 시 jobId 자동 발급
  useEffect(() => {
    if (jobId) return; // 이미 있으면 중복 요청 방지
    const createJobSession = async () => {
      try {
        setLoading(true);
        const { jobId } = await createJob("review-draft-session");
        setJobId(jobId);
        console.log("✅ jobId 생성:", jobId);
      } catch (err) {
        console.error(err);
        setError("Job 생성 실패");
      } finally {
        setLoading(false);
      }
    };
    createJobSession();
  }, [jobId, setJobId]);

  // === JSX ===
  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div
        className="max-w-full mx-auto"
        style={{ height: "calc(100vh - 4rem)" }}
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
          {error ? (
            <div className="col-span-12 flex items-center justify-center text-red-500">
              {error}
            </div>
          ) : loading || !jobId ? (
            <div className="col-span-12 flex items-center justify-center text-gray-500">
              세션 생성 중...
            </div>
          ) : (
            <DraftingPanel />
          )}
        </div>
      </div>
    </main>
  );
}
