// src/app/review/page.tsx
"use client";

import React from "react";

// 초안 작성을 위한 컴포넌트만 import
import DraftingPanel from "@/components/DraftingPanel";

export default function ReviewPage() {
  // === JSX 렌더링 ===
  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div
        className="max-w-full mx-auto"
        style={{ height: "calc(100vh - 4rem)" }}
      >
        {/* 초안 작성 패널만 렌더링 */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
          <DraftingPanel />
        </div>
      </div>
    </main>
  );
}
