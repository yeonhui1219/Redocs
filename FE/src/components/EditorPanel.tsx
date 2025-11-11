// src/components/EditorPanel.tsx
"use client";

import React, { useEffect, useState } from "react";
import { DocumentEditor } from "@onlyoffice/document-editor-react";
import { useDraftStore } from "@/store/draftStore";

export default function EditorPanel() {
  const AnyDocumentEditor = DocumentEditor as any;
  const {
    uploadedFileName,
    previewDate,
    fileUrl,
    draft,
    documentKey,
    isScriptLoaded,
    setDocEditor, // 스토어에 에디터 인스턴스를 저장하기 위한 액션
  } = useDraftStore();

  const [config, setConfig] = useState<any>(null);

  useEffect(() => {
    // 에디터 초기화를 위한 비동기 함수
    const initializeEditorConfig = async () => {
      if (fileUrl && uploadedFileName && documentKey && isScriptLoaded) {
        const name = uploadedFileName || "";
        const parts = name.split(".");
        const fileType = parts.length > 1 ? parts.pop() || "" : "";

        const baseConfig = {
          document: {
            fileType: fileType,
            key: documentKey,
            title: uploadedFileName,
            url: fileUrl,
          },
          documentType: "word",
          editorConfig: {
            mode: "edit",
            callbackUrl:
              "http://host.docker.internal:3000/api/onlyoffice/callback",
            user: {
              id: "user-1",
              name: "Gemini User",
            },
            plugins: {
              autostart: ["asc.{38E022EA-AD92-45FC-B22B-89494F89284B}"],
              pluginsData: [
                "http://localhost:8080/sdkjs-plugins/ai-plugin/config.json",
              ],
            },
          },
        };

        try {
          // 백엔드 서버에 토큰 요청
          const tokenResponse = await fetch(
            "http://localhost:8001/generate-token",
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(baseConfig),
            }
          );

          if (!tokenResponse.ok) throw new Error("Failed to fetch JWT token");

          const { token } = await tokenResponse.json();

          // 최종 config 객체 생성
          setConfig({ ...baseConfig, token });
        } catch (error) {
          console.error("❌ Error creating OnlyOffice config:", error);
        }
      }
    };

    initializeEditorConfig();
  }, [fileUrl, uploadedFileName, documentKey, isScriptLoaded]);

  return (
    <div
      className={`lg:col-span-8 flex flex-col h-full bg-white rounded-lg shadow-lg`}
    >
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">
          {uploadedFileName ? `문서 보기: ${uploadedFileName}` : "미리보기"}
        </h2>
        <span className="text-sm text-gray-500">{previewDate}</span>
      </div>
      <div className="flex-1 relative bg-gray-200">
        {fileUrl && isScriptLoaded && config ? (
          <AnyDocumentEditor
            id="onlyoffice-editor"
            documentServerUrl="http://localhost:8080"
            config={config}
            className="w-full h-full"
          />
        ) : (
          <div className="p-8 text-gray-800 bg-white h-full">
            <h3 className="text-lg font-bold mb-4">초안 내용</h3>
            <pre className="whitespace-pre-wrap font-sans text-sm">{draft}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
