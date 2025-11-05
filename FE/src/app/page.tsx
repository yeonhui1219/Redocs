// src/app/page.tsx
'use client';

import React, { useEffect } from 'react';
import { useDraftStore } from '@/store/draftStore';

// 분리된 컴포넌트들을 import
import DraftingPanel from '@/components/DraftingPanel';
import EditorPanel from '@/components/EditorPanel';
import CorrectionPanel from '@/components/CorrectionPanel';

declare global {
  interface Window {
    DocEditor: any;
  }
}

export default function App() {
  const {
    viewMode,
    updateAiResults,
    cleanupFileUrl,
    documentKey, // Get documentKey to access the editor instance
  } = useDraftStore();

  const getEditorInstance = () => {
    if (documentKey && window.DocEditor && window.DocEditor.instances && window.DocEditor.instances[documentKey]) {
      return window.DocEditor.instances[documentKey];
    }
    return null;
  };

  // Function to handle replacing selected text
  const handleReplaceSelectedText = () => {
    const docEditor = getEditorInstance();
    if (docEditor && docEditor.Api) {
      docEditor.Api.InsertText('오늘의 저녁 메뉴 :');
      console.log("✅ Text replaced with '오늘의 저녁 메뉴 :'");
    } else {
      console.warn('🔴 OnlyOffice editor not initialized or Api not available.');
    }
  };

  // === Effect Hook (AI 결과 시뮬레이션) ===
  useEffect(() => {
    if (viewMode === 'reviewing') {
      const timerId = setTimeout(() => updateAiResults(), 500);
      return () => clearTimeout(timerId);
    }
  }, [viewMode, updateAiResults]);

  // === Effect Hook (URL 클린업) ===
  useEffect(() => {
    // 컴포넌트가 언마운트될 때 URL을 정리합니다.
    return () => {
      cleanupFileUrl();
    };
  }, [cleanupFileUrl]);

  // === JSX 렌더링 ===
  const isEditorReady = !!getEditorInstance();

  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div className="max-w-full mx-auto" style={{ height: 'calc(100vh - 4rem)' }}>
        {/* 1단계: 'drafting' 모드일 때 */}
        {viewMode === 'drafting' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <DraftingPanel />
          </div>
        )}

        {/* 2단계: 'editing' 모드일 때 */}
        {viewMode === 'editing' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <EditorPanel />
          </div>
        )}

        {/* 3단계: 'reviewing' 모드일 때 */}
        {viewMode === 'reviewing' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
            <EditorPanel />
            <CorrectionPanel />
            <button
              onClick={handleReplaceSelectedText}
              className={`col-span-12 lg:col-span-1 text-white font-bold py-2 px-4 rounded mt-4 ${
                !isEditorReady ? 'bg-gray-400 cursor-not-allowed' : 'bg-blue-500 hover:bg-blue-700'
              }`}
              disabled={!isEditorReady} // docEditor가 있을 때만 활성화
            >
              {!isEditorReady ? '에디터 준비 중...' : '선택 텍스트 교체'}
            </button>
          </div>
        )}
      </div>
    </main>
  );
}
