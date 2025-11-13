// src/components/EditorPanel.tsx
"use client";

import React, { useEffect, useState } from "react";
import { DocumentEditor } from "@onlyoffice/document-editor-react";
import { useDraftStore } from "@/store/draftStore";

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
  const [config, setConfig] = useState<any>(null);
  const [docTitle, setDocTitle] = useState("미리보기");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const initializeEditorConfig = async () => {
      // 3. jobId와 스크립트 로드 여부를 확인합니다.
      if (jobId && isScriptLoaded) {
        try {
          setError(null); // 이전 에러 상태 초기화
          const response = await fetch(
            `/api/onlyoffice/result?jobId=${jobId}&verifyS3=false`
          );

          if (!response.ok) {
            throw new Error("문서 정보를 불러오는 데 실패했습니다.");
          }

          const result = await response.json();
          const { docKey, s3Url, token, title: apiTitle } = result;

          const fileType = s3Url.split(".").pop().split("?")[0] || "docx";

          // 4. API 응답으로 받은 정보로 config 객체 생성
          const newConfig = {
            document: {
              fileType: fileType,
              key: docKey,
              title: apiTitle || "문서",
              url: s3Url,
            },
            documentType: "word",
            editorConfig: {
              mode: "edit",
              user: {
                id: jobId,
                name: `${jobId.substring(0, 4)} User`,
              },
            },
            token: token,
          };

          setConfig(newConfig);
          setDocTitle(apiTitle || "문서 보기"); // 문서 제목 상태 업데이트

        } catch (err: any) {
          console.error("❌ Error creating OnlyOffice config:", err);
          setError(err.message || "알 수 없는 오류가 발생했습니다.");
        }
      }
    };

    initializeEditorConfig();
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
          <div className="p-8 text-red-600 bg-red-50 h-full w-full text-center">
            <h3 className="text-lg font-bold mb-4">오류</h3>
            <p>{error}</p>
          </div>
        )}

        {!error && isScriptLoaded && config && (
          <AnyDocumentEditor
            id="onlyoffice-editor"
            // 7. documentServerUrl 수정 및 주석 추가
            documentServerUrl="https://redocs.co.kr:8082" // 개발용 URL. 프로덕션에서는 Nginx를 통해 라우팅된 주소(예: https://redocs.co.kr/onlyoffice)를 사용해야 합니다.
            config={config}
            className="w-full h-full"
          />
        )}

        {!error && (!isScriptLoaded || !config) && (
          <div className="p-8 text-gray-800 bg-white h-full w-full">
            <h3 className="text-lg font-bold mb-4">초안 내용</h3>
            <pre className="whitespace-pre-wrap font-sans text-sm">{draft}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
