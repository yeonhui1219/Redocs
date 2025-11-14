import { NextRequest, NextResponse } from "next/server";

const TARGET = process.env.NEXT_PUBLIC_FASTAPI_BASE || "https://redocs.co.kr";

export const runtime = "nodejs"; // 반드시 node 환경에서 실행

export async function POST(req: NextRequest) {
  try {
    const form = await req.formData();

    // FastAPI로 서버 간 요청
    const url = `${TARGET}/fastapi/quick-process`;
    console.log("🔵 Proxy → FastAPI 요청 URL:", url);

    const response = await fetch(url, {
      method: "POST",
      body: form,
    });

    const contentType =
      response.headers.get("content-type") || "application/json";
    const buffer = await response.arrayBuffer();

    return new NextResponse(buffer, {
      status: response.status,
      headers: { "content-type": contentType },
    });
  } catch (err) {
    console.error("🔴 Proxy error:", err);
    return NextResponse.json(
      { error: "Proxy failed", detail: String(err) },
      { status: 500 }
    );
  }
}
