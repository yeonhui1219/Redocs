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
