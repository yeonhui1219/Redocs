"use client";
import { FileStyleProps } from "@/types/upload";
import { Settings, Save } from "lucide-react";

export default function FileStylePreview({
  title = "형식 규칙 미리보기",
  data,
  onRegisterClick,
  disabled,
}: FileStyleProps) {
  const titleSizeText =
    Array.isArray(data.titleSizePt) && data.titleSizePt.length
      ? `${data.titleSizePt.join(", ")}pt`
      : data.titleSizePt === "" || data.titleSizePt == null
      ? "-"
      : `${data.titleSizePt}pt`;

  const bodySizeText =
    data.bodySizePt !== "" && data.bodySizePt != null
      ? `${data.bodySizePt}pt`
      : "-";

  const rows: Array<{ label: string; value: string }> = [
    { label: "글꼴(제목)", value: data.titleFont || "-" },
    { label: "글꼴(본문)", value: data.bodyFont || "-" },
    { label: "폰트 크기(제목)", value: titleSizeText },
    { label: "폰트 크기(본문)", value: bodySizeText },
    {
      label: "줄 간격",
      value:
        data.lineHeight !== "" && data.lineHeight !== undefined
          ? `${data.lineHeight}%`
          : "-",
    },
    {
      label: "문단 들여쓰기",
      value:
        data.indent !== "" && data.indent !== undefined
          ? `${data.indent}타`
          : "-",
    },
    { label: "목록 표기", value: data.listStyle || "-" },
    { label: "날짜 형식", value: data.dateFormat || "-" },
  ];

  const isDisabled =
    disabled ||
    !data.company ||
    !data.titleFont ||
    !data.bodyFont ||
    data.bodySizePt === "" ||
    data.bodySizePt == null ||
    data.lineHeight === "" ||
    data.lineHeight == null ||
    data.indent === "" ||
    data.indent == null;

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <header className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Settings className="h-5 w-5 text-gray-500" />
          <h2 className="text-lg font-semibold">{title}</h2>
        </div>
      </header>

      <div className="space-y-3">
        {rows.map((r) => (
          <div
            key={r.label}
            className="rounded-xl border border-gray-100 bg-gray-50 px-4 py-3"
          >
            <p className="text-xs text-gray-500">{r.label}</p>
            <p className="mt-0.5 text-base font-semibold text-gray-900">
              {r.value}
            </p>
          </div>
        ))}
      </div>

      <button
        type="button"
        disabled={isDisabled}
        onClick={() => onRegisterClick?.(data)}
        className={`mt-5 inline-flex w-full gap-1 items-center justify-center rounded-xl px-4 py-3 text-white transition ${
          isDisabled
            ? "bg-gray-300 cursor-not-allowed"
            : "bg-indigo-600 hover:bg-indigo-700"
        }`}
      >
        <Save className="h-5 w-5" /> 규칙 등록
      </button>

      <p className="mt-2 text-xs text-gray-500">
        회사: <span className="font-medium">{data.company || "—"}</span>
      </p>
    </section>
  );
}
