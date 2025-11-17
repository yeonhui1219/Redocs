// src/app/api/fastapi/official-doc-s3/route.ts
import { NextRequest, NextResponse } from "next/server";

const BE_BASE = process.env.NEXT_PUBLIC_FASTAPI_BASE || "https://redocs.co.kr";

export async function POST(req: NextRequest) {
  const body = await req.text(); // x-www-form-urlencoded 그대로 전달

  const res = await fetch(`${BE_BASE}/fastapi/official-doc-s3`, {
    method: "POST",
    headers: {
      "Content-Type":
        req.headers.get("content-type") ||
        "application/x-www-form-urlencoded;charset=UTF-8",
    },
    body,
  });

  const text = await res.text();

  return new NextResponse(text, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("content-type") || "application/json",
    },
  });
}
