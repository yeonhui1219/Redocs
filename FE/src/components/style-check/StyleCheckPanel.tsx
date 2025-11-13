"use client";
import { StyleCheckPanelProps } from "@/types/stylecheck";

export default function StyleCheckPanel({
  isOpen,
  onClose,
  children,
}: StyleCheckPanelProps) {
  if (!isOpen) return null;
  return (
    <aside className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} />
      <div className="relative h-full w-[540px] bg-white p-6 shadow-xl overflow-y-auto">
        {children}
      </div>
    </aside>
  );
}
