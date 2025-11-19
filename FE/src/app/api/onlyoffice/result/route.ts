// src/app/api/onlyoffice/result/route.ts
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

  // Forward all query params from the client to the backend
  const backendUrl = `${BE_BASE}/api/onlyoffice/result?${searchParams.toString()}`;
  
  console.log("[POLLING PROXY] Connect =>", backendUrl);

  try {
    const backendRes = await fetch(backendUrl, {
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });

    // Forward the status and body from the backend directly to the client
    const body = await backendRes.text();
    const headers = new Headers({
        'Content-Type': backendRes.headers.get('Content-Type') || 'application/json'
    });

    return new Response(body, {
      status: backendRes.status,
      headers: headers,
    });

  } catch (error) {
    console.error("[POLLING PROXY] Fetch error:", error);
    return new Response(
      JSON.stringify({ error: "Failed to connect to the backend service." }),
      { status: 502, headers: { "Content-Type": "application/json" } }
    );
  }
}
