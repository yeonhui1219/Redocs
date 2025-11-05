"use client";
import type { UploadList } from "@/types/upload";
import { FileText } from "lucide-react";

type UploadListProps = {
  items: UploadList[];
  onRemove: (id: string) => void;
  onAnalyze?: (id: string) => void;
};

const fmtMB = (bytes: number) => (bytes / 1024 / 1024).toFixed(2) + "MB";
export default function UploadListComponent({
  items,
  onRemove,
  onAnalyze,
}: UploadListProps) {
  return (
    <section className="space-y-3">
      <div className="flex items-center gap-2">
        <div className="flex items-center gap-1">
          <FileText className="w-4 h-4 text-gray-700" />
          <span className="text-sm font-semibold text-gray-800">
            등록 문서 목록
          </span>
        </div>
        <span className="text-xs text-gray-400">({items.length})</span>
      </div>

      {/* 리스트/빈 상태 */}
      <div className="rounded-2xl border border-gray-200 bg-white">
        {items.length === 0 ? (
          <div className="py-10 text-center text-gray-400">
            업로드된 문서가 없습니다.
          </div>
        ) : (
          <ul className="divide-y">
            {items.map((d) => (
              <li
                key={d.id}
                className="flex items-center justify-between px-4 py-3"
              >
                <div className="min-w-0">
                  <div className="truncate font-medium">{d.name}</div>
                  <div className="text-xs text-gray-400">
                    {d.type} · {new Date(d.uploadedAt).toLocaleString()} ·{" "}
                    {fmtMB(d.size)}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span
                    className={
                      "text-xs rounded-full border px-2 py-1 " +
                      (d.status === "READY"
                        ? "border-green-300 text-green-600"
                        : d.status === "UPLOADING"
                        ? "border-blue-300 text-blue-600"
                        : "border-red-300 text-red-600")
                    }
                  >
                    {d.status}
                  </span>
                  {!d.autoAnalyze && (
                    <button
                      onClick={() => onAnalyze?.(d.id)}
                      className="text-xs rounded border border-blue-300 px-3 py-1 text-blue-600 hover:bg-blue-50"
                    >
                      분석 시작
                    </button>
                  )}

                  {onRemove && (
                    <button
                      onClick={() => onRemove(d.id)}
                      className="text-xs rounded border px-2 py-1 hover:bg-gray-50"
                    >
                      삭제
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
