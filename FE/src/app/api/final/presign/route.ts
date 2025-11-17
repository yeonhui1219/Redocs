// src/app/api/final/presign/route.ts
import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

// presign-batch 에서 쓰던 BE_PRESIGN_TARGET 재사용
const TARGET = process.env.BE_PRESIGN_TARGET?.replace(/\/$/, "");

// POST /api/final/presign?jobId=...
export async function POST(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const jobId = searchParams.get("jobId");

  if (!jobId) {
    return NextResponse.json(
      { code: "JOB_ID_REQUIRED", message: "jobId 쿼리 파라미터가 필요합니다." },
      { status: 400 }
    );
  }

  if (!TARGET) {
    return NextResponse.json(
      {
        code: "BE_TARGET_NOT_SET",
        message: "BE_PRESIGN_TARGET 환경변수가 설정되어 있지 않습니다.",
      },
      { status: 500 }
    );
  }

  // 백엔드로 그대로 프록시
  const backendUrl = `${TARGET}/api/final/presign?jobId=${encodeURIComponent(
    jobId
  )}`;

  try {
    const backendRes = await fetch(backendUrl, {
      method: "POST",
      // 필요하면 헤더 복사 / Authorization 등 추가
      headers: {
        "Content-Type": "application/json",
      },
      body: await req.text(), // 보통 final/presign 은 body 안쓸 수도 있음
    });

    const text = await backendRes.text();

    return new NextResponse(text, {
      status: backendRes.status,
      headers: {
        "Content-Type":
          backendRes.headers.get("Content-Type") || "application/json",
      },
    });
  } catch (err: any) {
    console.error("[FINAL PRESIGN PROXY ERROR]", err);
    return NextResponse.json(
      {
        code: "FINAL_PRESIGN_PROXY_ERROR",
        message: "final presign 요청 중 오류가 발생했습니다.",
        detail: err?.message || String(err),
      },
      { status: 500 }
    );
  }
}
