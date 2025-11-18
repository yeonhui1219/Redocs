// src/app/edit/[jobId]/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useDraftStore } from "@/store/draftStore";

// 분리된 컴포넌트들을 import
import EditorPanel from "@/components/EditorPanel";
import CorrectionPanel from "@/components/CorrectionPanel";

// 로딩 상태를 표시할 간단한 컴포넌트
const LoadingSpinner = () => (
  <div className="flex justify-center items-center h-full">
    <div className="animate-spin rounded-full h-32 w-32 border-t-2 border-b-2 border-blue-500"></div>
  </div>
);

export default function EditPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const updateAiResults = useDraftStore((s) => s.updateAiResults);
  const cleanupFileUrl = useDraftStore((s) => s.cleanupFileUrl);
  const docEditor = useDraftStore((s) => s.docEditor);
  const setDocEditor = useDraftStore((s) => s.setDocEditor);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // === Effect Hook (jobId로 문서 정보 로드) ===
  useEffect(() => {
    if (!jobId) {
      setError("Job ID가 없습니다.");
      setIsLoading(false);
      return;
    }

    // jobId가 유효하면 로딩 상태를 유지하고 EditorPanel이 데이터를 로드하도록 합니다.
    setIsLoading(false); // jobId가 있으면 로딩 완료로 간주
    
    return () => {
      // 클린업 로직 (필요시 추가)
    };
  }, [jobId]);


  // === Effect Hook (AI 결과 시뮬레이션) ===
  useEffect(() => {
    // 로딩이 끝나고 문서가 준비되면 AI 결과 시뮬레이션 실행
    if (!isLoading) {
      const timerId = setTimeout(() => updateAiResults(), 500);
      return () => clearTimeout(timerId);
    }
  }, [isLoading, updateAiResults]);

  // === Effect Hook (URL 및 에디터 인스턴스 클린업) ===
  useEffect(() => {
    // 컴포넌트가 언마운트될 때 URL과 에디터 인스턴스를 정리합니다.
    return () => {
      cleanupFileUrl();
      if (docEditor) {
        setDocEditor(null);
      }
    };
  }, []);

  // === JSX 렌더링 ===
  if (isLoading) {
    return (
      <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
        <div className="max-w-full mx-auto" style={{ height: "calc(100vh - 4rem)" }}>
          <LoadingSpinner />
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
        <div className="max-w-full mx-auto flex justify-center items-center" style={{ height: "calc(100vh - 4rem)" }}>
          <p className="text-red-500 text-xl">{error}</p>
        </div>
      </main>
    );
  }

  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div
        className="max-w-full mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8"
        style={{ height: "calc(100vh - 4rem)" }}
      >
        <EditorPanel />
        <CorrectionPanel />
      </div>
    </main>
  );
}
