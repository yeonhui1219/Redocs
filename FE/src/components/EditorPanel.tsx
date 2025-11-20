// src/components/EditorPanel.tsx
"use client";

import React, { useEffect, useState, useMemo } from "react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation"; // ✅ 추가
import { ArrowLeft } from "lucide-react";
// 1. [오류 수정] dynamic import 대신 직접 import 사용 (또는 AnyDocumentEditor를 정의해야 함)
//    여기서는 가져온 이름인 'DocumentEditor'를 JSX에서 사용하도록 수정합니다.
const DynamicDocumentEditor = dynamic(
  () =>
    import("@onlyoffice/document-editor-react").then(
      (mod) => mod.DocumentEditor
    ),
  { ssr: false }
);
import { useDraftStore } from "@/store/draftStore";
import { shallow } from "zustand/shallow";
import {
  subscribeToOnlyOfficeStream,
  OnlyOfficeReadyData,
  StreamCallbacks,
} from "@/utils/onlyofficeStream";
import { startPollingForResult } from "@/utils/polling";

// OnlyOffice 설정 타입을 미리 정의 (필요에 따라 수정)

interface OnlyOfficeConfig {
  document: {
    fileType: string;

    key: string;

    title: string;

    url: string;
  };

  documentType: string;

  // ✅ [수정] editorConfig는 JWT 토큰에서 가져오므로 제거합니다.

  token: string;
}

export default function EditorPanel() {
  const jobId = useDraftStore((s) => s.jobId);

  const draft = useDraftStore((s) => s.draft);

  const previewDate = useDraftStore((s) => s.previewDate);
  const router = useRouter();

  // --- 2. [오류 수정] 필수적인 state 훅들을 컴포넌트 최상단에 정의 ---

  // (제공된 파일 조각에서 누락되었으나 로직상 반드시 필요함)

  const [config, setConfig] = useState<OnlyOfficeConfig | null>(null);

  const [docTitle, setDocTitle] = useState("문서 로딩 중...");

  const [statusMessage, setStatusMessage] = useState("문서 정보 요청 중...");

  const [error, setError] = useState<string | null>(null);

  // 스크립트 로드 상태 (예시 - 실제 구현에 맞게 수정 필요)

  // 여기서는 스크립트가 항상 로드되었다고 가정

  const isScriptLoaded = true;

  const handleBackToDraft = () => {
    if (jobId) {
      router.push(`/review/${encodeURIComponent(jobId)}`);
    } else {
      router.push("/"); // jobId 없으면 그냥 메인으로
    }
  };

  // --- 3. [오류 수정] 모든 로직을 useEffect 훅 내부로 이동 ---

  useEffect(() => {
    let closeConnection: (() => void) | null = null;

    // SSE 또는 Polling에서 Ready 데이터를 받았을 때의 공통 핸들러

    const handleReady = (data: OnlyOfficeReadyData) => {
      // ✅ [수정] 백엔드 DTO 필드명 변경에 따라 's3Url' 대신 'url'을 사용합니다.
      const { docKey, token, title, fileType } = data;
      const docUrl = data.url || (data as any).s3Url;

      // ✅ [수정] 필수 데이터 검증 로직 업데이트

      if (!title || !fileType) {
        console.error("Essential data is missing in the ready data", data);

        setError("서버 응답에 필수 정보(파일명 등)가 누락되었습니다.");

        return;
      }

      console.log("[EditorPanel] ✅ onReady data received:", data);

      setStatusMessage("문서 로딩 중...");

      // ✅ [수정] newConfig 객체에서 editorConfig를 제거합니다.

      // 에디터는 이제 토큰(JWT)에 포함된 editorConfig를 자동으로 사용합니다.

      const newConfig: OnlyOfficeConfig = {
        document: {
          fileType: fileType,

          key: docKey,

          title: title,

          url: docUrl,
        },

        documentType: "word",

        token: token,
      };

      setConfig(newConfig);

      console.log("[EditorPanel] Final config:", newConfig);

      setDocTitle(title || "문서 보기");
    };

    // SSE 및 Polling 시작 로직
    const initializeEditor = () => {
      if (!jobId || !isScriptLoaded) return;

      setError(null);
      setConfig(null); // jobId가 바뀌면 config 초기화
      setStatusMessage("SSE 서버에 연결하는 중...");

      const sseCallbacks: StreamCallbacks = {
        onReady: handleReady,
        onPing: () => {
          setStatusMessage("서버와 연결 유지 중...");
        },
        onError: (err: Event) => {
          console.warn(
            "⚠️ [EditorPanel] SSE Connection failed, falling back to Polling.",
            err
          );
          setStatusMessage("SSE 연결 실패. Polling으로 전환합니다...");

          closeConnection = startPollingForResult(jobId, {
            onReady: handleReady,
            onError: (pollError) => {
              console.error("❌ [EditorPanel] Polling failed:", pollError);
              setError("문서 정보를 불러오는 데 최종적으로 실패했습니다.");
              setStatusMessage("오류 발생");
            },
            onTimeout: () => {
              console.error("❌ [EditorPanel] Polling timed out.");
              setError("문서 정보를 불러오는 데 시간이 너무 오래 걸립니다.");
              setStatusMessage("시간 초과");
            },
          });
        },
      };

      closeConnection = subscribeToOnlyOfficeStream(jobId, sseCallbacks);
    };

    initializeEditor();

    // 컴포넌트 언마운트 시 모든 연결(SSE 또는 Polling) 종료
    return () => {
      if (closeConnection) {
        console.log("[EditorPanel] Cleaning up connection...");
        closeConnection();
      }
    };
  }, [jobId, isScriptLoaded]); // jobId나 스크립트 로드 상태가 변경될 때마다 실행

  // --- 4. [오류 수정] JSX 렌더링 부분 ---
  return (
    <div className="lg:col-span-8 flex flex-col h-full bg-white rounded-lg shadow-lg">
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">{docTitle}</h2>

        <div className="flex items-center gap-3">
          {/* 기존 previewDate 유지 */}
          <span className="text-sm text-gray-500">{previewDate}</span>
          {/* ✅ 초안 페이지로 돌아가기 버튼 */}
          <button
            type="button"
            onClick={handleBackToDraft}
            className="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-blue-500 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 hover:border-blue-700 transition"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>뒤로가기</span>
          </button>
        </div>
      </div>

      <div className="flex-1 relative bg-gray-200 flex items-center justify-center">
        {error && (
          <div className="p-8 text-red-600 bg-red-50 h-full w-full text-center flex flex-col justify-center items-center">
            <h3 className="text-lg font-bold mb-4">오류</h3>
            <p>{error}</p>
          </div>
        )}

        {!error && isScriptLoaded && config && (
          // 5. [오류 수정] <AnyDocumentEditor> -> <DocumentEditor>로 변경
          <DynamicDocumentEditor
            id="onlyoffice-editor"
            documentServerUrl="https://redocs.co.kr/ds/"
            config={config}
          />
        )}

        {!error && (!config || !isScriptLoaded) && (
          <div className="p-8 text-gray-800 bg-white h-full w-full flex flex-col justify-center items-center">
            <div className="text-center">
              <h3 className="text-lg font-bold mb-4">{statusMessage}</h3>
              {statusMessage.includes("Polling") && (
                <p className="text-sm text-gray-500">백업 플랜 가동 중...</p>
              )}
              <pre className="mt-4 p-4 bg-gray-50 rounded text-left whitespace-pre-wrap font-sans text-sm">
                {draft}
              </pre>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// 6. [오류 수정] 파일 끝의 불필요한 괄호 2개 제거 @FE\src\components\EditorPanel.tsx
