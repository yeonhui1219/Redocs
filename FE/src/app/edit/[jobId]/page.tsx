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
  const {
    updateAiResults,
    cleanupFileUrl,
    docEditor,
    setDocEditor,
    setUploadedFileInfo,
  } = useDraftStore();

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // === Effect Hook (jobId로 문서 정보 로드) ===
  useEffect(() => {
    if (!jobId) {
      setError("Job ID가 없습니다.");
      setIsLoading(false);
      return;
    }

    let didCancel = false; // Flag to prevent state updates on unmounted component

    const fetchDocumentData = async () => {
      setIsLoading(true); // Move this inside the async function
      setError(null); // Clear previous errors

      try {
        // 예시: 2초 후 가짜 데이터를 반환하는 API 호출
        await new Promise(resolve => setTimeout(resolve, 2000));

        // 실제로는 fetch(`/api/documents/${jobId}`) 같은 형태가 될 것입니다.
        const mockData = {
          // 실제로는 OnlyOffice가 접근할 수 있는 문서 URL이어야 합니다.
          fileUrl: `http://localhost:3000/sample.docx`,
          // key는 OnlyOffice가 문서를 식별하는 고유한 값이어야 합니다.
          key: jobId,
          title: `문서 ${jobId}`,
        };

        if (!didCancel) { // Only update if component is still mounted
          setUploadedFileInfo(mockData);
          console.log("✅ 문서 정보 로드 완료:", mockData);
        }
      } catch (e) {
        if (!didCancel) {
          console.error("🔴 문서 정보 로드 실패:", e);
          setError("문서 정보를 불러오는 데 실패했습니다.");
        }
      } finally {
        if (!didCancel) {
          setIsLoading(false); // Set loading to false after fetch completes
        }
      }
    };

    fetchDocumentData();

    return () => {
      didCancel = true; // Cleanup function sets flag to true
    };
  }, [jobId, setUploadedFileInfo]);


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
  }, [cleanupFileUrl, docEditor, setDocEditor]);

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
