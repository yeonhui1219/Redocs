// src/components/CorrectionModal.tsx
'use client';

import React from 'react';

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

interface CorrectionModalProps {
  isOpen: boolean;
  onClose: () => void;
  stats: CorrectionStats | null;
}

export default function CorrectionModal({ isOpen, onClose, stats }: CorrectionModalProps) {
  if (!isOpen || !stats) {
    return null;
  }

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 z-50 flex justify-center items-center">
      <div className="bg-white rounded-lg shadow-xl p-8 max-w-md w-full">
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-gray-800">AI 교정 리포트</h2>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-800 text-2xl">&times;</button>
        </div>
        
        {/* 1. 종합 품질 점수 */}
        <div className="mb-6">
            <h3 className="text-lg font-semibold text-gray-700 mb-3">종합 품질 점수</h3>
            <div className="flex justify-around text-center">
                <div>
                    <div className="text-4xl font-bold text-blue-600">{stats.qualityScore}점</div>
                    <div className="text-sm text-gray-500 mt-1">문서 품질</div>
                </div>
                <div>
                    <div className="text-4xl font-bold text-green-600">{stats.readabilityGrade}</div>
                    <div className="text-sm text-gray-500 mt-1">가독성</div>
                </div>
            </div>
        </div>

        {/* 2. 총 수정된 항목 수 */}
        <div className="mb-6">
            <h3 className="text-lg font-semibold text-gray-700 mb-3">총 수정 항목</h3>
            <div className="bg-gray-100 rounded-lg p-4 text-center">
                <p className="text-gray-800">
                    AI가 <span className="font-bold text-blue-600 text-lg">{stats.totalCorrections}개</span>의 오류를 수정했습니다.
                </p>
            </div>
        </div>

        {/* 3. 유형별 수정 내역 */}
        <div>
            <h3 className="text-lg font-semibold text-gray-700 mb-3">유형별 수정 내역 (영수증)</h3>
            <ul className="space-y-2">
                <li className="flex justify-between items-center bg-gray-50 p-3 rounded-md">
                    <span className="font-medium text-gray-600">맞춤법</span>
                    <span className="font-bold text-lg text-gray-800">{stats.correctionsByType.spell}개</span>
                </li>
                <li className="flex justify-between items-center bg-gray-50 p-3 rounded-md">
                    <span className="font-medium text-gray-600">띄어쓰기</span>
                    <span className="font-bold text-lg text-gray-800">{stats.correctionsByType.spacing}개</span>
                </li>
                <li className="flex justify-between items-center bg-gray-50 p-3 rounded-md">
                    <span className="font-medium text-gray-600">문법</span>
                    <span className="font-bold text-lg text-gray-800">{stats.correctionsByType.grammar}개</span>
                </li>
                <li className="flex justify-between items-center bg-gray-50 p-3 rounded-md">
                    <span className="font-medium text-gray-600">어휘 제안</span>
                    <span className="font-bold text-lg text-gray-800">{stats.correctionsByType.vocabulary}개</span>
                </li>
            </ul>
        </div>

        <div className="mt-8 text-right">
            <button onClick={onClose} className="px-6 py-2 bg-blue-600 text-white font-semibold rounded-lg shadow-md hover:bg-blue-700">
                확인
            </button>
        </div>
      </div>
    </div>
  );
}
