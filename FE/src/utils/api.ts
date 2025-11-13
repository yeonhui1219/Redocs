// src/utils/api.ts
export async function createJob(jobName = "review-draft-session") {
  const res = await fetch(`/api/jobs/new`, {
    // ← 변경
    method: "POST",
    headers: { "Content-Type": "application/json", accept: "*/*" },
    body: JSON.stringify({ jobName }),
  });
  if (!res.ok)
    throw new Error(`Create job failed: ${res.status} ${await res.text()}`);
  return res.json() as Promise<{ jobId: string }>;
}

export async function markJobReady(
  jobId: string,
  company: string,
  docType: "news" | "report"
) {
  const res = await fetch(
    `/api/jobs/ready?jobId=${encodeURIComponent(jobId)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json", accept: "*/*" },
      body: JSON.stringify({ company, docType }),
    }
  );

  if (!res.ok) {
    const t = await res.text().catch(() => "");
    throw new Error(`markJobReady failed: ${res.status} ${t}`);
  }

  return res.json().catch(() => ({}));
}
