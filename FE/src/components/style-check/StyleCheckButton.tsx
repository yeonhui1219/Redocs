"use client";
import { SlidersHorizontal } from "lucide-react";
import clsx from "clsx";
import { StyleCheckButtonProps } from "@/types/stylecheck";

export default function StyleCheckButton({
  onClick,
  active,
  className,
}: StyleCheckButtonProps) {
  return (
    <button
      onClick={onClick}
      className={clsx(
        "inline-flex items-center gap-1.5 rounded-xl border px-4 py-2 text-sm font-medium shadow-sm transition-all",
        active
          ? "border-blue-200 bg-blue-50 text-blue-700"
          : "border-gray-200 bg-white text-gray-900 hover:bg-gray-50 active:bg-gray-100",
        className
      )}
    >
      <SlidersHorizontal className="h-4 w-4" aria-hidden />
      형식 확인
    </button>
  );
}
