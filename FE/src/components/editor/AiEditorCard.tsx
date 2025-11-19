import { Wand2 } from "lucide-react";
import clsx from "clsx";
import { AiEditorProps } from "@/types/ai-editors";

export default function AiEditorCard({
  className,
  disabled,
  onApplyClick,
}: AiEditorProps) {
  return (
    <section
      className={clsx(
        "rounded-2xl border border-gray-200 bg-white p-4 shadow-sm",
        "md:p-5",
        className
      )}
      aria-labelledby="ai-correction-title"
    >
      {/* 헤더 */}
      <div className="flex items-start gap-2.5">
        <div className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full bg-blue-50">
          <Wand2 className="h-4 w-4 text-blue-600" />
        </div>
        <div className="flex-1">
          <h3
            id="ai-correction-title"
            className="text-base font-semibold text-gray-900"
          >
            AI 교정
          </h3>
          <p className="mt-1 text-sm leading-5 text-gray-500">
            규칙 위반을 찾고 자동 수정합니다.
            <br className="hidden sm:block" />
            결과는 미리보기에서 확인 및 수정 가능합니다.
          </p>
        </div>
      </div>

      {/* 액션 영역 */}
      <div className="mt-4 flex items-center justify-end">
        <button
          type="button"
          className={clsx(
            "inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-sm font-medium",
            "shadow-sm transition-colors",
            disabled
              ? "cursor-not-allowed bg-gray-100 text-gray-400"
              : "bg-blue-600 text-white hover:bg-blue-700 active:bg-blue-800"
          )}
          aria-disabled={disabled}
          onClick={onApplyClick}
        >
          <Wand2 className="h-4 w-4" aria-hidden />
          AI 자동 교정 적용
        </button>
      </div>
    </section>
  );
}
