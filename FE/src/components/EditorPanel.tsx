// src/components/EditorPanel.tsx
'use client';

import React, { useEffect, useState, useRef } from 'react';
import { DocumentEditor } from '@onlyoffice/document-editor-react';
import { useDraftStore } from '@/store/draftStore';

export default function EditorPanel() {
  const {
    uploadedFileName,
    previewDate,
    fileUrl,
    draft,
    documentKey,
    isScriptLoaded,
  } = useDraftStore();

  const [config, setConfig] = useState<any>(null);
  const documentKeyRef = useRef<string | null>(null);

  // Effect to initialize the editor configuration
  useEffect(() => {
    const initializeEditorConfig = async () => {
      if (fileUrl && uploadedFileName && documentKey && isScriptLoaded) {
        documentKeyRef.current = documentKey;
        const name = uploadedFileName || '';
        const parts = name.split('.');
        const fileType = parts.length > 1 ? parts.pop() || '' : '';

        const baseConfig = {
          document: {
            fileType: fileType,
            key: documentKey,
            title: uploadedFileName,
            url: fileUrl,
          },
          documentType: 'word',
          type: 'embedded',
          editorConfig: {
            mode: 'edit',
            callbackUrl: 'http://host.docker.internal:3000/api/onlyoffice/callback',
            lang: 'ko',
            user: {
              id: 'user-1',
              name: 'Gemini User',
            },
          },
          events: {
            onDocumentReady: () => {
              console.log('✅ Document is loaded and ready for API calls.');
            },
            onError: (event: any) => {
              console.error('❌ ONLYOFFICE Editor reports an error:', event.data);
            },
          },
        };

        try {
          const tokenResponse = await fetch('http://localhost:8001/generate-token', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(baseConfig),
          });

          if (!tokenResponse.ok) throw new Error('Failed to fetch JWT token');

          const { token } = await tokenResponse.json();
          setConfig({ ...baseConfig, token });
        } catch (error) {
          console.error("❌ Error creating OnlyOffice config:", error);
        }
      }
    };

    initializeEditorConfig();
  }, [fileUrl, uploadedFileName, documentKey, isScriptLoaded]);

  // 클린업: 유령 인스턴스 제거
  useEffect(() => {
    return () => {
      const editorId = documentKeyRef.current;
      if (editorId && window.DocEditor?.instances?.[editorId]) {
        console.log(`🧹 Destroying editor instance ${editorId} on unmount...`);
        try {
          window.DocEditor.instances[editorId].destroyEditor();
          delete window.DocEditor.instances[editorId];
        } catch (error) {
          console.error('Error destroying editor:', error);
        }
      }
      
      // DOM 강제 청소
      const editorContainer = document.getElementById(editorId || '');
      if (editorContainer) {
        console.log(`🧹 Wiping DOM for container: ${editorId}`);
        editorContainer.innerHTML = '';
      }
    };
  }, []); // 마운트/언마운트 시에만 실행

  return (
    <div className={`lg:col-span-8 flex flex-col h-full bg-white rounded-lg shadow-lg`}>
      <div className="p-5 border-b border-gray-200 flex justify-between items-center">
        <h2 className="text-xl font-bold text-gray-800">
          {uploadedFileName ? `문서 보기: ${uploadedFileName}` : '미리보기'}
        </h2>
        <span className="text-sm text-gray-500">{previewDate}</span>
      </div>
      <div className="flex-1 relative bg-gray-200">
        {fileUrl && isScriptLoaded && config && documentKey ? (
          <DocumentEditor
            id={documentKey}
            documentServerUrl="http://localhost:8080"
            config={config}
            className="w-full h-full"
            onDocumentReady={() => {
              console.log('✅ Document is loaded and ready for API calls.');
            }}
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
