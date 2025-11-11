"use client";
import React, { useState, useId, useRef } from "react";
import { Upload } from "lucide-react";
import { FileUploadCardProps, DocType } from "@/types/upload";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

const LS_COMPANY_KEY = "redocs_company"; // ← 통일

export default function FileUploadCard({
  company,
  initialDocType = "공문서",
  defaultAutoAnalyze = true,
  onFileUpload,
  onCompanyChange,
}: FileUploadCardProps) {
  const [docType, setDocType] = useState<DocType>(initialDocType);
  const [autoAnalyze, setAutoAnalyze] = useState(defaultAutoAnalyze);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const labelId = useId();

  const [companyInput, setCompanyInput] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    const saved = localStorage.getItem(LS_COMPANY_KEY); // ← 통일
    return saved ?? "";
  });

  const openPicker = () => fileInputRef.current?.click();

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);

    const invalid = files.find((f) => !f.name.toLowerCase().endsWith(".docx"));
    if (invalid) {
      alert("오직 .docx 파일만 업로드할 수 있습니다.");
      return;
    }

    const tooBig = files.find((f) => f.size > 50 * 1024 * 1024);
    if (tooBig) {
      alert("파일이 50MB를 초과합니다.");
      return;
    }

    const finalCompany = company ?? companyInput.trim();
    if (!finalCompany) {
      alert("회사/기관을 입력해주세요.");
      return;
    }

    // ⬇️ 업로드 시에도 상위/스토리지 동기화(필수 아님, 안정성 위해)
    onCompanyChange?.(finalCompany);
    if (!company) localStorage.setItem(LS_COMPANY_KEY, finalCompany); // ← 통일

    onFileUpload?.(files, { company: finalCompany, docType, autoAnalyze });
  };

  const onDrop: React.DragEventHandler<HTMLDivElement> = (e) => {
    e.preventDefault();
    e.currentTarget.classList.remove("ring-2", "ring-blue-400", "bg-blue-50");
    handleFiles(e.dataTransfer.files);
  };

  // ⬇️ 추가: 입력 변경 시 부모로 올리고 스토리지에 저장
  const handleCompanyInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setCompanyInput(value);
    onCompanyChange?.(value);
    if (typeof window !== "undefined") {
      localStorage.setItem(LS_COMPANY_KEY, value);
    }
  };

  return (
    <div className=" w-full rounded-2xl border border-gray-200 bg-white p-8 shadow-sm">
      <div
        onClick={openPicker}
        onDragOver={(e) => {
          e.preventDefault();
          e.currentTarget.classList.add(
            "ring-2",
            "ring-blue-400",
            "bg-blue-50"
          );
        }}
        onDragLeave={(e) => {
          e.currentTarget.classList.remove(
            "ring-2",
            "ring-blue-400",
            "bg-blue-50"
          );
        }}
        onDrop={onDrop}
        className="cursor-pointer rounded-xl border border-dashed border-gray-300 px-6 py-10 text-center transition-shadow hover:shadow-sm"
        role="region"
        aria-labelledby={labelId}
      >
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-blue-50">
          <Upload className="h-6 w-6 text-blue-500" />
        </div>
        <p id={labelId} className="mb-1 text-base font-semibold text-gray-800">
          파일을 드래그하거나 클릭하여 업로드하세요.
        </p>
        <p className="mb-6 text-sm text-gray-400">
          지원: <strong>.docx</strong> · 최대 50MB/파일 <br />
          <strong className="text-blue-400">
            최소 10개의 파일 업로드 필요
          </strong>
        </p>
        <input
          type="file"
          ref={fileInputRef}
          accept=".docx"
          className="hidden"
          onChange={(e) => handleFiles(e.target.files)}
        />
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-center gap-4 overflow-visible">
        <div className="relative">
          <label className="mb-1 block text-xs text-gray-500">회사/기관</label>
          {company ? (
            <>
              <button
                type="button"
                disabled
                className="w-64 cursor-not-allowed rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-left text-gray-700"
                title="회사 정보는 계정 설정에서 변경할 수 있어요"
              >
                {company}
              </button>
              <span className="pointer-events-none absolute right-3 top-8 text-gray-400">
                ▾
              </span>
            </>
          ) : (
            <>
              <input
                value={companyInput}
                onChange={handleCompanyInputChange}
                placeholder="회사/기관명을 입력하세요"
                list="company-suggestions"
                className="w-64 rounded-lg border border-gray-200 bg-white px-3 py-2 text-gray-800"
              />
              <datalist id="company-suggestions">
                <option value="우리회사" />
                <option value="테스트기관" />
                <option value="샘플기업" />
              </datalist>
            </>
          )}
        </div>

        <div>
          <label className="mb-1 block text-xs text-gray-500">문서 유형</label>
          <Select
            value={docType}
            onValueChange={(v) => setDocType(v as DocType)}
          >
            <SelectTrigger className="w-64">
              <SelectValue placeholder="문서 유형 선택" />
            </SelectTrigger>
            {/* 포털로 body에 붙기 때문에 클리핑 안 됨 */}
            <SelectContent side="bottom" align="start" className="z-1000">
              <SelectItem value="공문서">공문서</SelectItem>
              <SelectItem value="보고서">보고서</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {/* 자동 분석 */}
        <label className="mt-6 flex items-center gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            checked={autoAnalyze}
            onChange={(e) => setAutoAnalyze(e.target.checked)}
            className="h-4 w-4 accent-blue-600"
          />
          업로드 후 자동 분석
        </label>
      </div>
    </div>
  );
}
