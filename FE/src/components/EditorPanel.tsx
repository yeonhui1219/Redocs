// src/components/EditorPanel.tsx
'use client';

import React from 'react';
import { useDraftStore } from '@/store/draftStore';

export default function EditorPanel() {
  const { uploadedFileName, previewDate, pdfUrl, draft } = useDraftStore();

  return (
    <div className="lg:col-span-8 bg-white rounded-lg shadow-lg flex flex-col h-full">
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">
          {uploadedFileName ? `문서 보기: ${uploadedFileName}` : '미리보기'}
        </h2>
        <span className="text-sm text-gray-500">{previewDate}</span>
      </div>
      <div className="flex-1 relative bg-gray-200">
        {pdfUrl ? (
          <iframe src={pdfUrl} className="w-full h-full" title="PDF Viewer" />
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