// app/dev/page.tsx
"use client";
import { useState } from "react";
import StyleCheckButton from "@/components/style-check/StyleCheckButton";
import StyleCheckPanel from "@/components/style-check/StyleCheckPanel";
import StyleCheckForm from "@/components/style-check/StyleCheckForm";
import FileUploadCard from "@/components/file-upload/FileUploadCard";
import UploadListComponent from "@/components/file-upload/UploadList";
import type { UploadList, UploadFileInfo } from "@/types/upload";
import FileStylePreview from "@/components/file-upload/FileStylePreview";
import { StyleCheckFormProps } from "@/types/stylecheck";

export default function DevPage() {
  const [isOpen, setIsOpen] = useState(false);
  const [docs, setDocs] = useState<UploadList[]>([]);
  const [company, setCompany] = useState("우리회사");
  const [styleData, setStyleData] = useState<StyleCheckFormProps>({
    company: "레독스",
    fontFamily: "맑은 고딕",
    fontSize: 11.5,
    indent: 2,
    lineHeight: 160,
    listStyle: "1. 2. 3.",
    dateFormat: "YYYY.MM.DD",
  });

  const handleCompanyChange = (name: string) => {
    setCompany(name);
    setStyleData((prev) => ({ ...prev, company: name })); // 오른쪽에도 반영
  };

  const handleFilesUpload = (files: File[], meta: UploadFileInfo) => {
    const newDocs: UploadList[] = files.map((f) => ({
      id: crypto.randomUUID(),
      name: f.name,
      size: f.size,
      type: meta.docType,
      uploadedAt: new Date().toISOString(),
      status: "READY",
      autoAnalyze: meta.autoAnalyze,
    }));
    setDocs((prev) => [...newDocs, ...prev]);
    console.log("업로드 파일:", files);
    console.log("업로드 메타정보:", meta);
  };

  const removeOne = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleRegisterRule = async (data: StyleCheckFormProps) => {
    try {
      const res = await fetch("/api/style-rules", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company: data.company,
          rules: {
            fontFamily: data.fontFamily,
            fontSize: data.fontSize,
            indent: data.indent,
            lineHeight: data.lineHeight,
            listStyle: data.listStyle,
            dateFormat: data.dateFormat,
          },
        }),
      });

      if (!res.ok) throw new Error("등록 실패");
      const json = await res.json();
      console.log("규칙 등록 완료:", json);
      alert(`'${data.company}' 규칙이 등록됐어요!`);
    } catch (e: any) {
      console.error(e);
      alert("규칙 등록 중 오류가 발생했어요.");
    }
  };

  return (
    <div className="mx-auto w-full max-w-6xl p-6">
      {/* ✅ 2컬럼 레이아웃: 좌측 콘텐츠 / 우측 미리보기 */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_360px]">
        {/* LEFT: 업로드/목록/패널 트리거 */}
        <div className="space-y-6">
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

          <FileUploadCard
            onFileUpload={handleFilesUpload}
            onCompanyChange={handleCompanyChange}
          />

          <UploadListComponent items={docs} onRemove={removeOne} />
        </div>

        {/* RIGHT: 형식 규칙 미리보기 (sticky) */}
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
