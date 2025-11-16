// src/app/api/company/list/route.ts
import { NextRequest, NextResponse } from "next/server";

const TARGET = process.env.NEXT_PUBLIC_FASTAPI_BASE || "https://redocs.co.kr";

export const runtime = "nodejs";

export async function GET(_req: NextRequest) {
  try {
    const url = `${TARGET}/api/company/list`;
    console.log("🔵 Proxy /api/company/list →", url);

    const upstream = await fetch(url, {
      method: "GET",
      headers: { accept: "*/*" },
    });

    const text = await upstream.text();
    console.log("🟣 Upstream /company/list:", upstream.status, text);

    // JSON이면 그대로 파싱해서 반환
    try {
      const json = JSON.parse(text);
      return NextResponse.json(json, { status: upstream.status });
    } catch {
      // 혹시 JSON 아니면 그냥 텍스트로 전달
      return new NextResponse(text, {
        status: upstream.status,
        headers: {
          "content-type": upstream.headers.get("content-type") ?? "text/plain",
        },
      });
    }
  } catch (err) {
    console.error("🔴 /api/company/list proxy error:", err);
    return NextResponse.json(
      { error: "Company list proxy failed", detail: String(err) },
      { status: 500 }
    );
  }
}
