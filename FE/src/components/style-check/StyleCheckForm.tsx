"use client";
import { useState } from "react";
import { StyleCheckFormProps } from "@/types/stylecheck";
import { SlidersHorizontal, RotateCcw, Save } from "lucide-react";

export default function StyleCheckForm({
  company,
  titleFont,
  bodyFont,
  titleSizePt,
  bodySizePt,
  indent,
  lineHeight,
  listStyle,
  dateFormat,
}: StyleCheckFormProps) {
  const [form, setForm] = useState<StyleCheckFormProps>({
    company: company ?? "",
    titleFont: titleFont ?? "",
    bodyFont: bodyFont ?? "",
    titleSizePt: titleSizePt ?? "",
    bodySizePt: bodySizePt ?? "",
    indent: indent ?? "",
    lineHeight: lineHeight ?? "",
    listStyle: listStyle ?? "",
    dateFormat: dateFormat ?? "",
  });

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;

    if (["titleSizePt", "bodySizePt", "indent", "lineHeight"].includes(name)) {
      const next =
        value === "" ? "" : isNaN(Number(value)) ? "" : Number(value);
      setForm((prev) => ({ ...prev, [name]: next }));
      return;
    }

    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleReset = () => {
    setForm({
      company: "",
      titleFont: "",
      bodyFont: "",
      titleSizePt: "",
      bodySizePt: "",
      indent: "",
      lineHeight: "",
      listStyle: "",
      dateFormat: "",
    });
  };

  const handleSubmit = () => {
    alert("형식이 적용되었습니다.");
  };

  // 공통 스타일 유틸
  const labelCls = "block mb-1 text-[13px] leading-4 text-gray-400";
  const inputCls =
    "w-full h-11 rounded-xl border border-gray-200 bg-white px-3 outline-none " +
    "focus:border-blue-400 focus:ring-2 focus:ring-blue-100";

  return (
    <div className="w-full">
      <h3 className="text-lg font-semibold mb-1 flex items-center gap-1">
        <SlidersHorizontal className="h-6 w-6 text-blue-600" />
        회사별 형식 확인
      </h3>
      <p className="text-md text-gray-500 mb-4 leading-relaxed">
        AI가 학습한 형식이 맞는지 확인하고 필요하면 수정하세요. <br />
        확정 후 초안/편집 시 자동 적용됩니다.
      </p>

      <div className="space-y-3 text-sm">
        <div>
          <label htmlFor="company" className={labelCls}>
            회사
          </label>
          <input
            id="company"
            name="company"
            value={form.company}
            onChange={handleChange}
            className={inputCls}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="titleFont" className={labelCls}>
              글씨체(Font)
            </label>
            <input
              id="titleFont"
              name="titleFont"
              value={form.titleFont}
              onChange={handleChange}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="titleSizePt" className={labelCls}>
              크기(pt)
            </label>
            <input
              id="titleSizePt"
              name="titleSizePt"
              type="number"
              step="0.5"
              value={form.titleSizePt as number | ""}
              onChange={handleChange}
              className={inputCls}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="indent" className={labelCls}>
              들여쓰기(칸)
            </label>
            <input
              id="indent"
              name="indent"
              type="number"
              step="1"
              value={form.indent as number | ""}
              onChange={handleChange}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="lineHeight" className={labelCls}>
              줄간격(배)
            </label>
            <input
              id="lineHeight"
              name="lineHeight"
              type="number"
              step="0.1"
              value={form.lineHeight as number | ""}
              onChange={handleChange}
              className={inputCls}
            />
          </div>
        </div>

        <div>
          <label htmlFor="listStyle" className={labelCls}>
            목록 표기
          </label>
          <input
            id="listStyle"
            name="listStyle"
            value={form.listStyle}
            onChange={handleChange}
            className={inputCls}
          />
        </div>

        <div>
          <label htmlFor="dateFormat" className={labelCls}>
            날짜 형식
          </label>
          <input
            id="dateFormat"
            name="dateFormat"
            value={form.dateFormat}
            onChange={handleChange}
            className={inputCls}
          />
        </div>
      </div>

      <div className="flex justify-between mt-5">
        <button
          onClick={handleReset}
          className="flex items-center gap-1 border rounded-lg px-3 py-2 text-sm text-gray-700 hover:bg-gray-50"
        >
          <RotateCcw className="h-4 w-4" /> 초기화
        </button>
        <button
          onClick={handleSubmit}
          className="flex items-center gap-1 bg-blue-600 text-white rounded-lg px-3 py-2 text-sm hover:bg-blue-700"
        >
          <Save className="h-4 w-4" /> 확정 및 적용
        </button>
      </div>
    </div>
  );
}
