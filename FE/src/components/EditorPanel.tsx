// src/components/EditorPanel.tsx
"use client";

import React, { useEffect, useState } from "react";
import { DocumentEditor } from "@onlyoffice/document-editor-react";
import { useDraftStore } from "@/store/draftStore";
import { subscribeToOnlyOfficeStream, OnlyOfficeReadyData, StreamCallbacks } from "@/utils/onlyofficeStream";
import { startPollingForResult } from "@/utils/polling"; // Polling 유틸리티 임포트

// s3Url에서 "rendered.docx"와 "docx"를 추출하는 함수
function extractTitleAndFileType(s3Url: string): { title: string; fileType: string } | null {
  const match = decodeURIComponent(s3Url).match(/filename="([^"]+)"/);
  if (!match || !match[1]) return null;

  const title = match[1]; // 예: "rendered.docx"
  const fileType = title.includes('.') ? title.split('.').pop()! : ''; // 예: "docx"
  return { title, fileType };
}

// OnlyOffice 에디터 설정을 위한 타입 정의
interface OnlyOfficeConfig {
  document: {
    fileType: string;
    key: string;
    title: string;
    url: string;
  };
  documentType: string;
  editorConfig: {
    mode: "edit" | "view";
    user: {
      id: string;
      name: string;
    };
    callbackUrl: string;
  };
  token: string;
}

export default function EditorPanel() {
  const AnyDocumentEditor = DocumentEditor as any;
  
  // 1. 스토어에서 필요한 상태와 액션을 가져옵니다.
  const {
    jobId, // 동적으로 사용할 jobId
    draft,
    isScriptLoaded,
    previewDate,
  } = useDraftStore();

  // 2. 컴포넌트 내부 상태를 정의합니다.
  const [config, setConfig] = useState<OnlyOfficeConfig | null>(null);
  const [docTitle, setDocTitle] = useState("미리보기");
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState("문서 정보를 기다리는 중..."); // 사용자에게 보여줄 상태 메시지

  useEffect(() => {
    // 8. 연결을 관리할 클린업 함수 (SSE 또는 Polling)
    let closeConnection: (() => void) | undefined;

    // 4. API 응답으로 받은 정보로 config 객체 생성하는 로직을 함수로 추출
    const handleReady = (data: OnlyOfficeReadyData) => {
      // data 객체에 userId와 userName이 포함되어 있다고 가정합니다.
      // OnlyOfficeReadyData 타입 정의도 업데이트해야 합니다.
      const { docKey, s3Url, token, userId, userName } = data;

      if (!userId || !userName) {
        console.error("User ID or User Name is missing in the ready data", data);
        setError("서버 응답에 사용자 정보가 누락되었습니다.");
        return;
      }

      console.log("[EditorPanel] ✅ onReady data received:", data);
      setStatusMessage("문서 로딩 중...");

      let parsedInfo = extractTitleAndFileType(s3Url);
      if (!parsedInfo) {
        console.error("S3 URL에서 파일 정보를 파싱할 수 없습니다.");
        parsedInfo = { title: "document.docx", fileType: "docx" };
      }

      const newConfig: OnlyOfficeConfig = {
        document: {
          fileType: parsedInfo.fileType,
          key: docKey,
          title: parsedInfo.title,
          url: s3Url,
        },
        documentType: "word",
        editorConfig: {
          mode: "edit",
          user: {
            id: userId,   // 백엔드에서 받은 userId 사용
            name: userName, // 백엔드에서 받은 userName 사용
          },
          callbackUrl: "https://api.redocs.co.kr/api/onlyoffice/callback"
        },
        token: token,
      };

      setConfig(newConfig);
      console.log("[EditorPanel] Final config:", newConfig);
      setDocTitle(parsedInfo.title || "문서 보기");
    };

    const initializeEditor = () => {
      if (!jobId || !isScriptLoaded) return;

      setError(null);
      setStatusMessage("SSE 서버에 연결하는 중...");

      // --- SSE 연결 시도 ---
      const sseCallbacks: StreamCallbacks = {
        onReady: handleReady,
        onPing: () => {
          // console.log("[EditorPanel] SSE Ping received");
          setStatusMessage("서버와 연결 유지 중...");
        },
        onError: (err: Event) => {
          console.warn("⚠️ [EditorPanel] SSE Connection failed, falling back to Polling.", err);
          setStatusMessage("SSE 연결 실패. Polling으로 전환합니다...");

          // --- Polling으로 Fallback ---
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

    // 5. 컴포넌트 언마운트 시 모든 연결(SSE 또는 Polling) 종료
    return () => {
      if (closeConnection) {
        console.log("[EditorPanel] Cleaning up connection...");
        closeConnection();
      }
    };
  }, [jobId, isScriptLoaded]); // 5. jobId나 스크립트 로드 상태가 변경될 때마다 실행

  return (
    <div className="lg:col-span-8 flex flex-col h-full bg-white rounded-lg shadow-lg">
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">{docTitle}</h2>
        <span className="text-sm text-gray-500">{previewDate}</span>
      </div>
      <div className="flex-1 relative bg-gray-200 flex items-center justify-center">
        {/* 6. 렌더링 로직 수정 */}
        {error && (
          <div className="p-8 text-red-600 bg-red-50 h-full w-full text-center flex flex-col justify-center items-center">
            <h3 className="text-lg font-bold mb-4">오류</h3>
            <p>{error}</p>
          </div>
        )}

        {!error && isScriptLoaded && config && (
          <AnyDocumentEditor
            id="onlyoffice-editor"
            documentServerUrl="http://k13e109.p.ssafy.io:8082"
            config={config}
            className="w-full h-full"
          />
        )}

        {/* 로딩 중 또는 초기 상태 표시 */}
        {!error && (!config || !isScriptLoaded) && (
          <div className="p-8 text-gray-800 bg-white h-full w-full flex flex-col justify-center items-center">
            <div className="text-center">
              <h3 className="text-lg font-bold mb-4">{statusMessage}</h3>
              {statusMessage.includes("Polling") && <p className="text-sm text-gray-500">백업 플랜 가동 중...</p>}
              <pre className="mt-4 p-4 bg-gray-50 rounded text-left whitespace-pre-wrap font-sans text-sm">{draft}</pre>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
