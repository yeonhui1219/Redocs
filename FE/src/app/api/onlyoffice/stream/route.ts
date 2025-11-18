// src/app/api/stream/jobs/route.ts
import type { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";

const BE_BASE = process.env.BE_PRESIGN_TARGET ?? "https://redocs.co.kr";

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const jobId = searchParams.get("jobId");

  if (!jobId) {
    return new Response(
      JSON.stringify({ error: "jobId query param is required" }),
      { status: 400, headers: { "Content-Type": "application/json" } }
    );
  }

  const backendUrl = `${BE_BASE}/api/onlyoffice/stream?jobId=${encodeURIComponent(
    jobId
  )}`;
  console.log("[SSE PROXY] Connect =>", backendUrl);

  const backendRes = await fetch(backendUrl, {
    headers: { accept: "text/event-stream" },
    cache: "no-store",
  });

  if (!backendRes.ok || !backendRes.body) {
    const text = await backendRes.text().catch(() => "");
    console.error("[SSE PROXY] backend error", backendRes.status, text);
    return new Response(
      JSON.stringify({
        error: "backend error",
        status: backendRes.status,
        body: text,
      }),
      { status: 500, headers: { "Content-Type": "application/json" } }
    );
  }

  const headers = new Headers();
  headers.set("Content-Type", "text/event-stream; charset=utf-8");
  headers.set("Cache-Control", "no-cache, no-transform");
  headers.set("Connection", "keep-alive");
  headers.set("X-Accel-Buffering", "no");

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();

  const stream = new ReadableStream({
    async start(controller) {
      const reader = backendRes.body!.getReader();
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) {
            console.log("[SSE PROXY] backend stream done");
            controller.close();
            break;
          }
          const text = decoder.decode(value, { stream: true });
          console.log("[SSE PROXY CHUNK]", text); // 🔥 여기서 review_ready 포함되는지 확인
          controller.enqueue(encoder.encode(text));
        }
      } catch (err: any) {
        console.error("[SSE PROXY] Stream error:", err);
        controller.error(err);
      }
    },
  });

  return new Response(stream, {
    status: 200,
    headers,
  });
}
