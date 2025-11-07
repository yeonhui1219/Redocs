// app/upload/page.tsx (새 페이지 예시)
"use client";
import { useState, useEffect } from "react";

import FileUploadCard from "@/components/file-upload/FileUploadCard";
import UploadList from "@/components/file-upload/UploadList";
import FileStylePreview from "@/components/file-upload/FileStylePreview"; // 우측 패널

import type { UploadList as UploadItem, UploadFileInfo } from "@/types/upload";
import type { StyleCheckFormProps } from "@/types/stylecheck";

const API_URL = "http://localhost:8081";

export default function UploadPage() {
  const [docs, setDocs] = useState<UploadItem[]>([]);
  const [company, setCompany] = useState<string>("우리회사");
  const [styleData, setStyleData] = useState<StyleCheckFormProps>({
    company,
    fontFamily: "맑은 고딕",
    fontSize: 11.5,
    indent: 2,
    lineHeight: 160,
    listStyle: "1. 2. 3.",
    dateFormat: "YYYY.MM.DD",
  });

  // 문서 상태 업데이트 함수
  const updateDocStatus = (id: string, status: UploadItem['status'], fileUrl?: string) => {
    setDocs((prev) =>
      prev.map((d) => (d.id === id ? { ...d, status, fileUrl } : d))
    );
  };

  // 개별 문서 업로드 로직
  const uploadDoc = async (doc: UploadItem) => {
    updateDocStatus(doc.id, "UPLOADING");
    const formData = new FormData();
    formData.append("file", doc.file);

    try {
      const response = await fetch(`${API_URL}/api/upload`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`Server responded with ${response.status}`);
      }

      const result = await response.json();
      const { fileUrl } = result;
      updateDocStatus(doc.id, "DONE", fileUrl);
      console.log(`✅ ${doc.name} 업로드 성공: ${fileUrl}`);

      // TODO: 여기에서 뷰어로 여는 로직을 연결할 수 있습니다.
      // 예: window.open(`/viewer?fileUrl=${encodeURIComponent(fileUrl)}`);

    } catch (error) {
      console.error(`❌ ${doc.name} 업로드 실패:`, error);
      updateDocStatus(doc.id, "ERROR");
    }
  };

  // READY 상태인 문서가 생기면 자동으로 업로드 시작
  useEffect(() => {
    const readyDocs = docs.filter((d) => d.status === "READY");
    if (readyDocs.length > 0) {
      readyDocs.forEach(uploadDoc);
    }
  }, [docs]);

  const handleCompanyChange = (name: string) => {
    setCompany(name);
    setStyleData((prev) => ({ ...prev, company: name }));
  };

  const handleFilesUpload = (files: File[], meta: UploadFileInfo) => {
    const newDocs: UploadItem[] = files.map((f) => ({
      id: crypto.randomUUID(),
      name: f.name,
      size: f.size,
      file: f, // 파일 객체 저장
      type: meta.docType,
      uploadedAt: new Date().toISOString(),
      status: "READY",
      autoAnalyze: meta.autoAnalyze,
    }));
    setDocs((prev) => [...newDocs, ...prev]);
  };

  const removeOne = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleRegisterRule = (data: StyleCheckFormProps) => {
    alert(`'${data.company}' 규칙을 등록했습니다.`);
    console.log("등록 규칙:", data);
  };

  return (
    <div className="mx-auto w-full max-w-6xl p-6 xl:max-w-[1280px] 2xl:max-w-[1400px]">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <FileUploadCard
            onFileUpload={handleFilesUpload}
            onCompanyChange={handleCompanyChange}
          />
          <UploadList items={docs} onRemove={removeOne} />
        </div>
        <aside className="lg:sticky lg:top-6">
          <FileStylePreview
            data={styleData}
            onRegisterClick={handleRegisterRule}
          />
        </aside>
      </div>
    </div>
  );
}
