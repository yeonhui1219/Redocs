// src/app/api/fastapi/draft/route.ts
import { NextRequest, NextResponse } from "next/server";

const FASTAPI_BASE =
  process.env.NEXT_PUBLIC_FASTAPI_BASE ?? "http://localhost:8001";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();

    const res = await fetch(`${FASTAPI_BASE}/fastapi/draft`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    const text = await res.text();

    if (!res.ok) {
      // FastAPI에서 에러 텍스트를 그대로 넘겨주기
      return new NextResponse(text, { status: res.status });
    }

    // 정상 응답이면 JSON으로 파싱 시도
    try {
      const json = JSON.parse(text);
      return NextResponse.json(json, { status: res.status });
    } catch {
      // 혹시 JSON이 아니면 원문 그대로
      return new NextResponse(text, { status: res.status });
    }
  } catch (e) {
    console.error("❌ /api/fastapi/draft proxy 오류:", e);
    return NextResponse.json({ detail: "draft proxy error" }, { status: 500 });
  }
}
