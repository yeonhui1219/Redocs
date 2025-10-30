// src/app/page.tsx
'use client';

import React, { useEffect } from 'react';
import { useDraftStore } from '@/store/draftStore';

// 분리된 컴포넌트들을 import
import DraftingPanel from '@/components/DraftingPanel';
import EditorPanel from '@/components/EditorPanel';
import CorrectionPanel from '@/components/CorrectionPanel';
import StyleManager from '@/components/StyleManager';

export default function App() {
  
  const {
    viewMode,
    updateAiResults,
    cleanupFileUrl,
    fileUrl,
    uploadedFileName,
    documentKey, // documentKey를 스토어에서 가져옵니다.
    isScriptLoaded,
  } = useDraftStore();

  const editorRef = React.useRef<any>(null);

  // === Effect Hook (AI 결과 시뮬레이션 및 클린업) ===
  useEffect(() => {
    if (viewMode === 'reviewing') {
      // viewMode가 'reviewing'으로 바뀌면 AI 결과 시뮬레이션 실행
      const timerId = setTimeout(() => updateAiResults(), 500);
      return () => clearTimeout(timerId);
    }
  }, [viewMode, updateAiResults]);

  // PDF URL 클린업 Effect
  useEffect(() => {
    // 컴포넌트가 언마운트될 때 (예: 페이지 이동 시) PDF URL 해제
    return () => {
      cleanupFileUrl();
    };
  }, [cleanupFileUrl]);

  // === Effect Hook (OnlyOffice 초기화) ===
  useEffect(() => {
    // OnlyOffice 초기화를 위한 비동기 함수
    const initializeEditor = async () => {
      // documentKey가 있어야만 실행합니다.
      if (viewMode === 'reviewing' && fileUrl && uploadedFileName && documentKey && isScriptLoaded) {
        const fileType = uploadedFileName.split('.').pop();

        // 1. 토큰을 제외한 기본 config 객체 생성
        const baseConfig = {
          document: {
            fileType: fileType,
            key: documentKey, // UUID 기반의 안전한 키를 사용합니다.
            title: uploadedFileName, // 제목은 원본 파일명을 그대로 사용합니다.
            url: fileUrl,
          },
          documentType: 'word',
          editorConfig: {
            mode: 'edit',
            callbackUrl: 'http://192.168.65.254:3000/api/onlyoffice/callback',
          },
        };

        try {
          // 2. 백엔드 서버에 토큰 요청
          console.log("Requesting JWT token from backend...");
          const tokenResponse = await fetch('http://localhost:8001/generate-token', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify(baseConfig),
          });

          if (!tokenResponse.ok) {
            throw new Error('Failed to fetch JWT token');
          }

          const { token } = await tokenResponse.json();
          console.log("✅ JWT Token received.");

          // 3. 토큰을 포함한 최종 config 객체로 편집기 초기화
          const finalConfig = { ...baseConfig, token: token };

          // @ts-ignore
          editorRef.current = new window.DocsAPI.DocEditor('onlyoffice-editor', finalConfig);

        } catch (error) {
          console.error("❌ Error initializing OnlyOffice Editor:", error);
        }
      }
    };

    initializeEditor();

    // 클린업 함수
    return () => {
      if (editorRef.current) {
        editorRef.current.destroyEditor();
        editorRef.current = null;
      }
    };
  }, [viewMode, fileUrl, uploadedFileName, documentKey, isScriptLoaded]);

  // === 4. JSX 렌더링 (조건부) ===
  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div className="max-w-full mx-auto" style={{ height: 'calc(100vh - 4rem)' }}>

        {/* 1단계: 'drafting' 모드일 때 */}
        {viewMode === 'drafting' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <DraftingPanel />
          </div>
        )}

        {/* 2단계: 'editing' 모드일 때 (EditorPanel만 전체 너비로) */}
        {viewMode === 'editing' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <EditorPanel />
          </div>
        )}

        {/* 3단계: 'reviewing' 모드일 때 (EditorPanel과 CorrectionPanel 분할) */}
        {viewMode === 'reviewing' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <EditorPanel />
            <CorrectionPanel />
          </div>
        )}

      </div>
      <StyleManager />
    </main>
  );
}