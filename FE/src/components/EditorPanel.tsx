// src/components/EditorPanel.tsx
'use client';

import React from 'react';
import { useDraftStore } from '@/store/draftStore';
import { PanelStyle } from '@/types';

// 스타일을 반환하는 함수
const getStyleClasses = (style: PanelStyle) => {
  switch (style) {
    case 'card':
      return 'bg-white rounded-2xl shadow-xl border-4 border-green-500';
    case 'compact':
      return 'bg-gray-50 rounded-md border border-gray-300';
    default:
      return 'bg-white rounded-lg shadow-lg';
  }
};

export default function EditorPanel() {
  const { uploadedFileName, previewDate, fileUrl, draft, panelStyles } = useDraftStore();

  const styleClasses = getStyleClasses(panelStyles.editor);

  return (
    <div className={`lg:col-span-8 flex flex-col h-full ${styleClasses}`}>
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">
          {uploadedFileName ? `문서 보기: ${uploadedFileName}` : '미리보기'}
        </h2>
        <span className="text-sm text-gray-500">{previewDate}</span>
      </div>
      <div className="flex-1 relative bg-gray-200">
        {fileUrl ? (
          <div id="onlyoffice-editor" className="w-full h-full"></div>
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