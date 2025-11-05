// app/dev/page.tsx (혹은 해당 라우트)
"use client";
import { useState } from "react";
import StyleCheckButton from "@/components/style-check/StyleCheckButton";
import StyleCheckPanel from "@/components/style-check/StyleCheckPanel";
import StyleCheckForm from "@/components/style-check/StyleCheckForm";
import FileUploadCard from "@/components/file-upload/FileUploadCard";
import UploadListComponent from "@/components/file-upload/UploadList";
import type { UploadList, UploadFileInfo } from "@/types/upload";

export default function DevPage() {
  const [isOpen, setIsOpen] = useState(false);
  const [docs, setDocs] = useState<UploadList[]>([]);

  // 업로드 카드 -> 상위로 올라오는 콜백
  const handleFilesUpload = (files: File[], meta: UploadFileInfo) => {
    const newDocs: UploadList[] = files.map((f) => ({
      id: crypto.randomUUID(),
      name: f.name,
      size: f.size,
      type: meta.docType, // "공문서" | "보고서"
      uploadedAt: new Date().toISOString(),
      status: "READY", // 실제 업로드 연동 시 UPLOADING -> READY/ERROR 로 갱신
      autoAnalyze: meta.autoAnalyze,
    }));

    setDocs((prev) => [...newDocs, ...prev]); // 최신이 위로
    console.log("업로드 파일:", files);
    console.log("업로드 메타정보:", meta);
  };

  const removeOne = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  return (
    <div className="mx-auto w-full max-w-5xl p-6 space-y-8">
      <div className="flex justify-end">
        <StyleCheckButton onClick={() => setIsOpen(true)} />
        <StyleCheckPanel isOpen={isOpen} onClose={() => setIsOpen(false)}>
          <StyleCheckForm
            company=""
            fontFamily=""
            fontSize=""
            indent=""
            lineHeight=""
            listStyle=""
            dateFormat=""
          />
        </StyleCheckPanel>
      </div>
      <div className="w-full max-w-3xl space-y-6">
        <FileUploadCard onFileUpload={handleFilesUpload} />
        <UploadListComponent items={docs} onRemove={removeOne} />
      </div>
    </div>
  );
}
