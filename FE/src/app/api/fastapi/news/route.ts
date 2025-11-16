// src/app/api/fastapi/news/route.ts
import { NextRequest, NextResponse } from "next/server";

const FASTAPI_BASE =
  process.env.NEXT_PUBLIC_FASTAPI_BASE ?? "https://redocs.co.kr";

export async function POST(req: NextRequest) {
  // x-www-form-urlencoded 그대로 넘길 거라 text로 읽기
  const body = await req.text();

  const res = await fetch(`${FASTAPI_BASE}/fastapi/news`, {
    method: "POST",
    headers: {
      // 원래 요청의 content-type을 그대로 넘겨줌
      "Content-Type":
        req.headers.get("content-type") ??
        "application/x-www-form-urlencoded;charset=UTF-8",
    },
    body,
  });

  const text = await res.text(); // FastAPI에서 오는 응답이 JSON/string 둘 다 가능해서 일단 text로

  return new NextResponse(text, {
    status: res.status,
    headers: {
      // 백엔드가 내려준 content-type 유지 (없으면 JSON으로)
      "Content-Type":
        res.headers.get("content-type") ?? "application/json; charset=utf-8",
    },
  });
}
