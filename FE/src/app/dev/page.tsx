// app/dev/page.tsx (혹은 해당 라우트)
"use client";
import { useState } from "react";
import StyleCheckButton from "@/components/style-check/StyleCheckButton";
import StyleCheckPanel from "@/components/style-check/StyleCheckPanel";
import StyleCheckForm from "@/components/style-check/StyleCheckForm";
import FileUploadCard from "@/components/file-upload/FileUploadCard";

export default function DevPage() {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <div className="flex justify-end items-center gap-2 p-6">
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
      <div className="w-full max-w-3xl">
        <FileUploadCard
          onFileUpload={(files, meta) => {
            console.log("업로드 파일:", files);
            console.log("업로드 메타정보:", meta);
            alert(
              `${files.length}개의 파일 업로드 준비 완료 (${meta.company})`
            );
          }}
        />
      </div>
    </div>
  );
}
