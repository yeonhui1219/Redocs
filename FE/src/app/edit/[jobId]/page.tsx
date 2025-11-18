// src/app/edit/[jobId]/page.tsx
"use client";

import React, { useEffect } from "react";
import { useParams } from "next/navigation";
import { useDraftStore } from "@/store/draftStore";

// 분리된 컴포넌트들을 import
import EditorPanel from "@/components/EditorPanel";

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

  // === Effect Hook (AI 결과 시뮬레이션) ===
  useEffect(() => {
    // jobId가 있을 때만 AI 결과 시뮬레이션 실행
    if (jobId) {
      const timerId = setTimeout(() => updateAiResults(), 500);
      return () => clearTimeout(timerId);
    }
  }, [jobId, updateAiResults]);

  // === Effect Hook (URL 및 에디터 인스턴스 클린업) ===
  useEffect(() => {
    // 컴포넌트가 언마운트될 때 URL과 에디터 인스턴스를 정리합니다.
    return () => {
      cleanupFileUrl();
      if (docEditor) {
        setDocEditor(null);
      }
    };
  }, [cleanupFileUrl, docEditor, setDocEditor]);

  // === JSX 렌더링 ===
  // jobId가 없으면 에러 메시지를 바로 렌더링합니다.
  if (!jobId) {
    return (
      <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
        <div className="max-w-full mx-auto flex justify-center items-center" style={{ height: "calc(100vh - 4rem)" }}>
          <p className="text-red-500 text-xl">Job ID가 없습니다.</p>
        </div>
      </main>
    );
  }

  // EditorPanel이 내부적으로 로딩 상태를 처리한다고 가정합니다.
  // 이 페이지 컴포넌트 자체의 로딩 상태는 제거합니다.
  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div
        className="max-w-full mx-auto grid grid-cols-1"
        style={{ height: "calc(100vh - 4rem)" }}
      >
        <EditorPanel />
      </div>
    </main>
  );
}
