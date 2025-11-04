// src/components/CorrectionPanel.tsx
'use client';

import React, { useState } from 'react';
import { useDraftStore } from '@/store/draftStore';
import CorrectionModal from './CorrectionModal';

// Tier 2 데이터 구조 정의
interface CorrectionStats {
  qualityScore: number;
  readabilityGrade: string;
  totalCorrections: number;
  correctionsByType: {
    spell: number;
    spacing: number;
    grammar: number;
    vocabulary: number;
  };
}

export default function CorrectionPanel() {
  const {
    score,
    summary,
    rules,
    diff,
    finalResult,
    isAutoCorrect,
    setIsAutoCorrect,
    setViewMode,
    docEditor, // 스토어에서 에디터 인스턴스를 가져옵니다.
  } = useDraftStore();

  const [isModalOpen, setIsModalOpen] = useState(false);

  // TODO: API로부터 실제 데이터를 받아오도록 수정해야 합니다.
  const [correctionStats, setCorrectionStats] = useState<CorrectionStats | null>(null);

  const handleOpenModal = () => {
    // 임시 목업 데이터
    const mockStats: CorrectionStats = {
      qualityScore: 95,
      readabilityGrade: "A+",
      totalCorrections: 12,
      correctionsByType: {
        spell: 5,
        spacing: 3,
        grammar: 2,
        vocabulary: 2,
      },
    };
    setCorrectionStats(mockStats);
    setIsModalOpen(true);
  };

  const handleCloseModal = () => {
    setIsModalOpen(false);
    setCorrectionStats(null);
  };

  const handleExport = () => {
    alert("내보내기 기능은 현재 지원되지 않습니다.");
  };

  const toggleAutoCorrect = () => setIsAutoCorrect(!isAutoCorrect);

  // --- 문장 교정 핸들러 ---
  const handleCorrectSelection = async () => {
    if (!docEditor) {
      alert("에디터가 준비되지 않았습니다.");
      return;
    }

    try {
      // 1. OnlyOffice API를 사용하여 선택된 텍스트를 가져옵니다.
      // GetSelectedText는 콜백 기반이므로 Promise로 감싸 비동기 처리를 합니다.
      const selectedText = await new Promise<string>((resolve, reject) => {
        try {
          // @ts-ignore
          docEditor.getOfficeJsApi().GetSelectedText({
            callback: (text: string) => {
              resolve(text);
            },
          });
        } catch (error) {
          reject(error);
        }
      });

      if (!selectedText || selectedText.trim() === '') {
        alert("교정할 텍스트를 먼저 선택해주세요.");
        return;
      }

      // 2. 백엔드 API에 교정 요청을 보냅니다.
      const response = await fetch('http://localhost:8001/api/correct-sentence', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ sentence: selectedText }),
      });

      if (!response.ok) {
        throw new Error('문장 교정 API 호출에 실패했습니다.');
      }

      const { corrected_sentence } = await response.json();

      // 3. 교정된 텍스트로 원본 텍스트를 교체합니다.
      // @ts-ignore
      docEditor.getOfficeJsApi().SearchAndReplace({
        searchString: selectedText,
        replaceString: corrected_sentence,
        matchCase: true, // 대소문자 구분
      });

      alert("선택된 영역이 교정되었습니다.");

    } catch (error) {
      console.error("An error occurred during sentence correction:", error);
      alert("오류가 발생했습니다. 콘솔을 확인해주세요.");
    }
  };
  // -----------------------

  return (
    <div className={`lg:col-span-4 flex flex-col h-full bg-white rounded-lg shadow-lg`}>
      <div className="p-5 border-b border-gray-200 flex justify-between items-center gap-2">
        <h2 className="text-xl font-bold text-gray-800 whitespace-nowrap">AI 교정 내용</h2>
        <div className='flex gap-2'>
          {/* --- 새 버튼 추가 --- */}
          <button 
            onClick={handleCorrectSelection} 
            className="px-4 py-2 bg-purple-600 text-white text-sm font-medium rounded-md shadow-sm hover:bg-purple-700 whitespace-nowrap"
          >
            선택 영역 교정
          </button>
          {/* ------------------ */}
          <button onClick={() => setViewMode('drafting')} className="px-4 py-2 bg-yellow-600 text-white text-sm font-medium rounded-md shadow-sm hover:bg-yellow-700 whitespace-nowrap">
            수정하기
          </button>
          <button onClick={handleOpenModal} className="px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-md shadow-sm hover:bg-green-700 whitespace-nowrap">
            리포트 보기
          </button>
          <button onClick={handleExport} className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md shadow-sm hover:bg-blue-700 whitespace-nowrap">
            내보내기
          </button>
        </div>
      </div>
      <div id="correction-pane" className="flex-1 overflow-y-auto p-5 space-y-6">
        {/* 점수 */}
        <div className="p-4 bg-blue-50 border border-blue-200 rounded-md">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-semibold text-blue-800">Style Match Score</span>
            <span id="score-text" className="text-xl font-bold text-blue-600">{score}%</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2.5">
            <div id="score-bar" className="bg-blue-600 h-2.5 rounded-full" style={{ width: `${score}%`, transition: 'width 0.5s ease-in-out' }}></div>
          </div>
        </div>
        {/* 자동 교정 토글 */}
        <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
          <span className="text-sm font-medium text-gray-700">실시간 자동 교정</span>
          <button
            type="button"
            onClick={toggleAutoCorrect}
            className={`${isAutoCorrect ? 'bg-blue-600' : 'bg-gray-200'} relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2`}
            role="switch" aria-checked={isAutoCorrect}
          >
            <span className="sr-only">자동 교정 사용</span>
            <span aria-hidden="true" className={`${isAutoCorrect ? 'translate-x-5' : 'translate-x-0'} inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out`}></span>
          </button>
        </div>
        {/* 형식 요약 */}
        <div>
          <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">형식 요약</h3>
          <ul id="summary-list" className="space-y-1 text-sm text-gray-600" dangerouslySetInnerHTML={{ __html: summary }} />
        </div>
        {/* 적용 규칙 */}
        <div>
          <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">적용 규칙</h3>
          <ul id="rules-list" className="space-y-1 text-sm text-gray-600" dangerouslySetInnerHTML={{ __html: rules }} />
        </div>
        {/* 교정 결과 */}
        <div>
          <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">교정 결과 (예시)</h3>
          <div id="diff-view" className="space-y-3">
            <div className="p-3 bg-red-50 rounded-md border border-red-200"><div className="text-xs font-medium text-red-700 mb-1">입력</div><div dangerouslySetInnerHTML={{ __html: diff.input }} /></div>
            <div className="p-3 bg-green-50 rounded-md border border-green-200"><div className="text-xs font-medium text-green-700 mb-1">수정</div><div dangerouslySetInnerHTML={{ __html: diff.output }} /></div>
          </div>
        </div>
        {/* 종합 결과 */}
        <div>
          <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">종합 결과</h3>
          <div id="final-result" className="p-4 bg-blue-50 border border-blue-200 rounded-md" dangerouslySetInnerHTML={{ __html: finalResult }} />
        </div>
      </div>
      <CorrectionModal 
        isOpen={isModalOpen} 
        onClose={handleCloseModal} 
        stats={correctionStats} 
      />
    </div>
  );
}