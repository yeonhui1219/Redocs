// app/upload/page.tsx (새 페이지 예시)
"use client";
import { useState } from "react";

import FileUploadCard from "@/components/file-upload/FileUploadCard";
import UploadList from "@/components/file-upload/UploadList";
import FileStylePreview from "@/components/file-upload/FileStylePreview"; // 우측 패널

import type { UploadList as UploadItem, UploadFileInfo } from "@/types/upload";
import type { StyleCheckFormProps } from "@/types/stylecheck";

export default function UploadPage() {
  // ── 업로드 문서 목록
  const [docs, setDocs] = useState<UploadItem[]>([]);
  // ── 파일 업로드 카드에서 입력한 회사명(요약/미리보기 모두에 사용)
  const [company, setCompany] = useState<string>("우리회사");
  // ── 우측 형식 규칙 더미(초기표시용) — 나중에 분석값으로 갱신
  const [styleData, setStyleData] = useState<StyleCheckFormProps>({
    company,
    fontFamily: "맑은 고딕",
    fontSize: 11.5,
    indent: 2,
    lineHeight: 160,
    listStyle: "1. 2. 3.",
    dateFormat: "YYYY.MM.DD",
  });

  // 회사명 변경(업로드 카드 → 상위 lifting)
  const handleCompanyChange = (name: string) => {
    setCompany(name);
    setStyleData((prev) => ({ ...prev, company: name }));
  };

  // 업로드 콜백(업로드 카드 → 상위)
  const handleFilesUpload = (files: File[], meta: UploadFileInfo) => {
    const newDocs: UploadItem[] = files.map((f) => ({
      id: crypto.randomUUID(),
      name: f.name,
      size: f.size,
      type: meta.docType, // "공문서" | "보고서"
      uploadedAt: new Date().toISOString(),
      status: "READY",
      autoAnalyze: meta.autoAnalyze,
    }));
    setDocs((prev) => [...newDocs, ...prev]); // 최신이 위
  };

  // 목록에서 삭제
  const removeOne = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  // 우측 패널: 규칙 등록(알림만)
  const handleRegisterRule = (data: StyleCheckFormProps) => {
    alert(`'${data.company}' 규칙을 등록했습니다.`);
    console.log("등록 규칙:", data);
    // 필요 시 서버 저장 로직 추가(fetch POST ...)
  };

  return (
    <div
      className="mx-auto w-full max-w-6xl p-6 xl:max-w-[1280px]
      2xl:max-w-[1400px]"
    >
      {/* 좌: 업로드 / 우: 미리보기 */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_360px]">
        {/* LEFT */}
        <div className="space-y-6">
          <FileUploadCard
            onFileUpload={handleFilesUpload}
            onCompanyChange={handleCompanyChange}
          />

          {/* 검색창 자리 필요하면 여기에 */}
          {/* <input className="w-full rounded-lg border p-2" placeholder="파일명 검색" /> */}

          <UploadList items={docs} onRemove={removeOne} />
        </div>

        {/* RIGHT: sticky 미리보기 */}
        <aside className="lg:sticky lg:top-6">
          <FileStylePreview
            data={styleData} // 글꼴/크기/줄간격 등
            onRegisterClick={handleRegisterRule}
            // 필요 시 옵션: showAnalyzeButton={false}
          />
        </aside>
      </div>
    </div>
  );
}
