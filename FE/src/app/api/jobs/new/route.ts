// src/app/api/jobs/new/route.ts
import { NextResponse } from "next/server";

const TARGET = process.env.NEXT_PUBLIC_BACKEND_BASE || "https://redocs.co.kr";

export async function POST(req: Request) {
  const body = await req.json();

  const res = await fetch(`${TARGET}/api/jobs/new`, {
    method: "POST",
    headers: { "Content-Type": "application/json", accept: "*/*" },
    body: JSON.stringify(body),
  });

  const text = await res.text(); // 실패 시 에러 메시지 전달용
  let data: any = null;
  try {
    data = JSON.parse(text);
  } catch {
    /* text 그대로 둠 */
  }

  return NextResponse.json(data ?? { message: text }, { status: res.status });
}
