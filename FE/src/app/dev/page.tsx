// app/dev/page.tsx (혹은 해당 라우트)
"use client";
import { useState } from "react";
import StyleCheckButton from "@/components/style-check/StyleCheckButton";
import StyleCheckPanel from "@/components/style-check/StyleCheckPanel";
import StyleCheckForm from "@/components/style-check/StyleCheckForm";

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
    </div>
  );
}
