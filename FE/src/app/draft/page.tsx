// app/draft/page.tsx
"use client";

import React from "react";
import { useRouter } from "next/navigation";
import DraftingPanel from "@/components/DraftingPanel";

export default function DraftPage() {
  const router = useRouter();

  return (
    <main className="bg-gray-100 p-4 lg:p-8 min-h-screen font-sans">
      <div
        className="max-w-full mx-auto"
        style={{ height: "calc(100vh - 4rem)" }}
      >
        {/* DraftingPanel에 콜백만 전달하면 됨 */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 h-full">
          <DraftingPanel
            onStartReview={(draftId) => {
              // 이후 서버가 발급하는 ID로 교체하면 됨
              router.push(`/review/${draftId}`);
            }}
          />
        </div>
      </div>
    </main>
  );
}
