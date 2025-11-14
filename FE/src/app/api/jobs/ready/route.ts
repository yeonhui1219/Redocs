// src/app/api/jobs/ready/route.ts
import { NextRequest, NextResponse } from "next/server";

const TARGET = process.env.NEXT_PUBLIC_FASTAPI_BASE || "https://redocs.co.kr";

export async function POST(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const jobId = searchParams.get("jobId");

  if (!jobId) {
    return NextResponse.json({ error: "Missing jobId" }, { status: 400 });
  }

  const body = await req.json(); // { company: string, docType: string }

  const upstream = await fetch(`${TARGET}/api/jobs/${jobId}/ready`, {
    method: "POST",
    headers: { "Content-Type": "application/json", accept: "*/*" },
    body: JSON.stringify(body),
  });

  const text = await upstream.text();
  try {
    return NextResponse.json(JSON.parse(text), { status: upstream.status });
  } catch {
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "text/plain",
      },
    });
  }
}
