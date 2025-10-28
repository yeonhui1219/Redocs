// src/app/page.tsx
'use client';

import React, { useEffect } from 'react';
import { useDraftStore } from '@/store/draftStore';

// 분리된 컴포넌트들을 import
import DraftingPanel from '@/components/DraftingPanel';
import EditorPanel from '@/components/EditorPanel';
import CorrectionPanel from '@/components/CorrectionPanel';

export default function App() {
  
  // 스토어에서 뷰 모드와 AI 결과 업데이트 함수만 가져옴
  const viewMode = useDraftStore((state) => state.viewMode);
  const updateAiResults = useDraftStore((state) => state.updateAiResults);
  const cleanupPdfUrl = useDraftStore((state) => state.cleanupPdfUrl);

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
      cleanupPdfUrl();
    };
  }, [cleanupPdfUrl]);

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
    </main>
  );
}