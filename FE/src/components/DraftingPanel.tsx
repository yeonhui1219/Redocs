// src/components/DraftingPanel.tsx
'use client';

import React, { useRef } from 'react';
import { useDraftStore } from '@/store/draftStore';
import { PanelStyle } from '@/types';

// 스타일을 반환하는 함수
const getStyleClasses = (style: PanelStyle) => {
  switch (style) {
    case 'card':
      return 'bg-white rounded-2xl shadow-xl border-4 border-blue-500';
    case 'compact':
      return 'bg-gray-50 rounded-md border border-gray-300';
    default:
      return 'bg-white rounded-lg shadow-lg';
  }
};

export default function DraftingPanel() {
  const fileInputRef = useRef<HTMLInputElement>(null);

  // 스토어에서 필요한 상태와 액션만 가져오기
  const {
    docType, setDocType,
    company, setCompany,
    team, setTeam,
    recipient, setRecipient,
    sender, setSender,
    title, setTitle,
    draft, setDraft,
    uploadedFileName,
    setUploadedFileInfo, // `handleFile` 대신 `setUploadedFileInfo`를 가져옵니다.
    panelStyles
  } = useDraftStore();

  // 파일을 백엔드에 업로드하는 새 함수
  const uploadFileToServer = async (file: File) => {
    if (!file) return;

    const allowedTypes = ['docx', 'pdf'];
    const fileExtension = file.name.split('.').pop()?.toLowerCase();

    if (!fileExtension || !allowedTypes.includes(fileExtension)) {
      alert('지원되는 파일 형식(.docx, .pdf)이 아닙니다.');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      console.log("Uploading file to backend...");
      const response = await fetch('http://localhost:8001/upload', {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error('File upload failed.');
      }

      const result = await response.json();
      console.log("✅ File uploaded successfully. Response:", result);
      
      // 성공 시, 새로운 스토어 액션을 호출하여 상태를 업데이트하고 화면을 전환합니다.
      setUploadedFileInfo(result);

    } catch (error) {
      console.error("❌ Error uploading file:", error);
      alert('파일 업로드 중 오류가 발생했습니다.');
    }
  };

  const handleFileUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      uploadFileToServer(file); // 새로 만든 업로드 함수 호출
    }
  };

  const handleDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    const file = event.dataTransfer.files?.[0];
    if (file) {
      uploadFileToServer(file); // 새로 만든 업로드 함수 호출
    }
  };

  const styleClasses = getStyleClasses(panelStyles.drafting);

  return (
    <div className={`lg:col-span-12 flex flex-col h-full ${styleClasses}`}>
      <div className="p-5 border-b border-gray-200">
        <h2 className="text-xl font-bold text-gray-800">새 문서 시작하기</h2>
      </div>
      {/* 스크롤 영역 */}
      <div className="flex-1 overflow-y-auto p-5 grid grid-cols-1 md:grid-cols-10 gap-6">
        
        {/* 왼쪽: 문서 유형, 조직, 수신, 발신, 파일 업로드 */}
        <div className="space-y-5 md:col-span-3">
          {/* 문서 유형 */}
          <div>
            <label htmlFor="doc-type" className="block text-sm font-medium text-gray-700 mb-1">문서 유형</label>
            <select id="doc-type" value={docType} onChange={(e) => setDocType(e.target.value)} className="w-full px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500">
              <option>공문</option> <option>보고서</option> <option>이메일</option>
            </select>
          </div>
          {/* 조직 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">조직</label>
            <div className="flex space-x-2">
              <select id="company" value={company} onChange={(e) => setCompany(e.target.value)} className="w-1/2 px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500">
                <option>회사 A</option> <option>회사 B</option>
              </select>
              <select id="team" value={team} onChange={(e) => setTeam(e.target.value)} className="w-1/2 px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500">
                <option>팀 A</option> <option>팀 B</option>
              </select>
            </div>
          </div>
          {/* 수신 */}
          <div>
            <label htmlFor="recipient" className="block text-sm font-medium text-gray-700 mb-1">수신</label>
            <input type="text" id="recipient" value={recipient} onChange={(e) => setRecipient(e.target.value)} className="w-full px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" placeholder="예: △△기관 귀중" />
          </div>
          <div>
            <label htmlFor="sender" className="block text-sm font-medium text-gray-700 mb-1">발신</label>
            <input type="text" id="sender" value={sender} onChange={(e) => setSender(e.target.value)} className="w-full px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" placeholder="예: OO기관 OO부서" />
          </div>
          {/* 파일 업로드 */}
          <div className="flex flex-col items-center justify-center space-y-4">
            <div
              onDragOver={handleDragOver}
              onDrop={handleDrop}
              className="w-full p-8 border-2 border-dashed border-gray-300 rounded-lg text-center cursor-pointer hover:border-blue-500 bg-gray-50"
              onClick={handleFileUploadClick}
            >
              {/* ... (SVG 아이콘) ... */}
              <svg className="mx-auto h-12 w-12 text-gray-400" stroke="currentColor" fill="none" viewBox="0 0 48 48" aria-hidden="true">
                <path d="M28 8H12a4 4 0 00-4 4v20m32-12v8m0 0v8a4 4 0 01-4 4H12a4 4 0 01-4-4v-4m32-4l-3.172-3.172a4 4 0 00-5.656 0L28 28M8 32l9.172-9.172a4 4 0 015.656 0L28 28m0 0l4 4m4-24h8m-4-4v8m-12 4h.02" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <p className="mt-1 text-sm text-gray-600">파일을 끌어다 놓거나 클릭하여 업로드</p>
              <p className="text-xs text-gray-500">PDF</p>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                accept=".docx,.pdf"
                className="hidden"
              />
            </div>
            <span className="text-sm text-gray-500">또는</span>
            <button onClick={handleFileUploadClick} className="px-4 py-2 bg-white text-gray-700 font-medium rounded-md border border-gray-300 shadow-sm hover:bg-gray-50">
              파일 선택
            </button>
          </div>
        </div>

        {/* 오른쪽: 제목 및 초안 입력 */}
        <div className="space-y-5 md:col-span-7">
          <div>
            <label htmlFor="title" className="block text-sm font-medium text-gray-700 mb-1">제목</label>
            <input type="text" id="title" value={title} onChange={(e) => setTitle(e.target.value)} className="w-full px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" placeholder="장비 교체 일정 통보에 관한 공문" />
          </div>
          <div>
            <label htmlFor="draft-input" className="block text-sm font-medium text-gray-700 mb-1">초안 입력</label>
            <textarea id="draft-input" value={draft} onChange={(e) => setDraft(e.target.value)} rows={16} className="w-full px-3 py-2 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" placeholder="이곳에 자유롭게 초안을 입력하세요."></textarea>
          </div>
        </div>
      </div>

      {/* 하단 액션 영역 */}
      <div className="p-5 border-t border-gray-200 bg-gray-50 rounded-b-lg">
        {/* 버튼 로직은 page.tsx가 아닌 스토어의 setViewMode를 직접 호출하도록 수정 */}
        <button 
          onClick={() => useDraftStore.setState({ viewMode: 'reviewing' })} 
          className="w-full px-4 py-2.5 bg-blue-600 text-white font-bold rounded-md shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50"
          disabled={!draft && !uploadedFileName}
        >
          {uploadedFileName ? `${uploadedFileName} AI 검토 시작` : '초안 AI 검토 시작하기'}
        </button>
      </div>
    </div>
  );
}