"use client";

import { useMemo, useState, useEffect } from "react";
import { toast } from "sonner";
import FileUploadCard from "@/components/file-upload/FileUploadCard";
import UploadList from "@/components/file-upload/UploadList";
import FileStylePreview from "@/components/file-upload/FileStylePreview";

import type {
  UploadList as UploadItem,
  UploadFileInfo,
  DocType,
} from "@/types/upload";
import type { StyleCheckFormProps } from "@/types/stylecheck";
import type { PresignItem, PresignResponse } from "@/types/upload";

// ───────────────────────────────── 타입 & 기본 규칙 정의

type ReviewRow = {
  title: string;
  section: string;
  content: string;
};

const DEFAULT_STYLE: StyleCheckFormProps = {
  company: "",
  titleFont: "맑은 고딕 Bold",
  bodyFont: "맑은 고딕",
  titleSizePt: [13, 14],
  bodySizePt: 11,
  indent: 2,
  lineHeight: 160,
  listStyle: "1. 가. 1)",
  dateFormat: "YYYY. M. D.",
};

/**
 * review.json (배열) → StyleCheckFormProps 로 매핑
 */
function buildStyleFromReview(
  rows: ReviewRow[],
  base: StyleCheckFormProps
): StyleCheckFormProps {
  const next: StyleCheckFormProps = { ...base };

  for (const item of rows) {
    switch (item.section) {
      case "styles-heading1-font_size": {
        const size = Number(item.content);
        if (!Number.isNaN(size)) {
          next.titleSizePt = [size, size];
        }
        break;
      }

      case "styles-body_text-font_name": {
        next.bodyFont = item.content;
        break;
      }

      case "styles-body_text-font_size": {
        const size = Number(item.content);
        if (!Number.isNaN(size)) {
          next.bodySizePt = size;
        }
        break;
      }

      case "format-date-primary": {
        next.dateFormat = item.content;
        break;
      }

      // 필요하면 여기서 더 매핑 추가 (indent, lineHeight, listStyle 등)
      // case "some-section-name":
      //   next.indent = ...;
      //   break;
    }
  }

  return next;
}

// ───────────────────────────────── 페이지 컴포넌트

export default function UploadPage() {
  const [docs, setDocs] = useState<UploadItem[]>([]);
  const [fileBlobs, setFileBlobs] = useState<Record<string, File>>({});
  const [company, setCompany] = useState<string>("우리회사");
  const [log, setLog] = useState("");
  const [showStylePreview, setShowStylePreview] = useState(false);
  const [styleJobId, setStyleJobId] = useState<string | null>(null);

  const appendLog = (m: string) => setLog((prev) => prev + m + "\n");

  const [styleData, setStyleData] = useState<StyleCheckFormProps>({
    ...DEFAULT_STYLE,
    company,
  });

  const handleCompanyChange = (name: string) => {
    setCompany(name);
    setStyleData((prev) => ({ ...prev, company: name }));
  };

  // ───────────────────────────────── Presign API
  const PRESIGN_BASE =
    process.env.NEXT_PUBLIC_PRESIGN_BASE ?? "http://localhost:8081";

  // ───────────────────────────────── SSE: /stream/jobs 구독
  useEffect(() => {
    if (!styleJobId) return;

    const url = `/api/stream/jobs?jobId=${encodeURIComponent(styleJobId)}`;
    const es = new EventSource(url);

    appendLog(`[SSE] connect ${url}`);

    es.onopen = () => {
      appendLog("[SSE] connected");
    };

    es.onerror = (err) => {
      console.error("[SSE] error", err);
      appendLog(`[SSE] error 발생 (readyState=${es.readyState})`);
      // 여기서는 close() 안 함 → 브라우저가 자동 재접속 시도
    };

    // 서버에서 기본 message로 뭐 보내면 여기로 들어옴 (지금은 로깅만)
    es.onmessage = (event) => {
      appendLog(`[SSE] default message: ${event.data}`);
    };

    es.addEventListener("ping", (event) => {
      const e = event as MessageEvent;
      appendLog(`[SSE] ping: ${e.data}`);
    });

    es.addEventListener("review_ready", async (event) => {
      try {
        const e = event as MessageEvent;
        appendLog(`[SSE] review_ready: ${e.data}`);

        const data = JSON.parse(e.data) as {
          type?: string;
          companySlug?: string;
          jobId?: string;
          objectKey?: string;
          downloadUrl?: string;
        };

        if (data.jobId && data.jobId !== styleJobId) {
          appendLog(
            `[SSE] 다른 jobId 이벤트 무시: ${data.jobId} (현재 ${styleJobId})`
          );
          return;
        }

        if (!data.objectKey?.endsWith("review.json")) {
          appendLog(
            `[SSE] review.json 아님, 스킵 (objectKey=${data.objectKey})`
          );
          return;
        }

        if (!data.downloadUrl) {
          appendLog("[SSE] downloadUrl 없음, 무시");
          return;
        }

        appendLog(`[SSE] review.json 다운로드 시작: ${data.downloadUrl}`);

        const res = await fetch(data.downloadUrl);
        if (!res.ok) {
          const text = await res.text().catch(() => "");
          appendLog(`[SSE] review.json 다운로드 실패: ${res.status} ${text}`);
          return;
        }

        const rows = (await res.json()) as ReviewRow[];

        // 🔥 review.json → StyleCheckFormProps 로 변환
        setStyleData((prev) => {
          const base = prev ?? { ...DEFAULT_STYLE, company };
          const merged = buildStyleFromReview(rows, base);
          appendLog(`[SSE] styleData 업데이트 완료: ${JSON.stringify(merged)}`);
          return merged;
        });

        toast.success("규칙 추출 성공", {
          id: "style-rules-loading",
          description: "규칙 추출이 완료되었습니다. 확인 후 등록해주세요.",
          duration: 2000,
        });

        setShowStylePreview(true);

        appendLog("[SSE] review.json 처리 완료, SSE 연결 종료");
        es.close();
      } catch (e: any) {
        console.error("[SSE] review_ready 처리 오류", e);
        appendLog(`[SSE] review_ready 처리 오류: ${e?.message || e}`);
      }
    });

    return () => {
      appendLog("[SSE] cleanup: close()");
      es.close();
    };
  }, [styleJobId, company]);

  async function requestPresignBatch(
    files: File[],
    docTypeForApi: "report" | "news",
    jobName?: string
  ): Promise<PresignResponse> {
    const payload = {
      company,
      type: docTypeForApi,
      jobName: jobName || "임시 업로드 작업",
      files: files.map((f) => ({ filename: f.name, size: f.size })),
    };

    const res = await fetch(`${PRESIGN_BASE}/api/uploads/presign-batch`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(`${res.status} ${err?.code || ""} ${err?.message || ""}`);
    }
    return (await res.json()) as PresignResponse;
  }

  async function uploadToS3(
    putUrl: string,
    requiredHeaders: Record<string, string>,
    file: File
  ) {
    const headers = new Headers();
    Object.entries(requiredHeaders || {}).forEach(([k, v]) =>
      headers.set(k, v)
    );

    console.log("[S3 PUT] url=", putUrl);
    console.log(
      "[S3 PUT] headers to send=",
      Object.fromEntries(headers.entries())
    );
    console.log(
      "[S3 PUT] file name/size/type=",
      file.name,
      file.size,
      file.type
    );

    const res = await fetch(putUrl, { method: "PUT", headers, body: file });

    if (!res.ok) {
      const text = await res.text().catch(() => "");
      throw new Error(`PUT ${res.status} ${text}`);
    }
  }

  const setItemStatus = (id: string, status: UploadItem["status"]) => {
    setDocs((prev) => prev.map((d) => (d.id === id ? { ...d, status } : d)));
  };

  const handleFilesUpload = async (files: File[], meta: UploadFileInfo) => {
    if (!files?.length) return;

    const newDocs: UploadItem[] = files.map((f) => {
      const id = crypto.randomUUID();
      return {
        id,
        name: f.name,
        size: f.size,
        type: meta.docType,
        uploadedAt: new Date().toISOString(),
        status: "READY",
        autoAnalyze: meta.autoAnalyze,
      };
    });

    setFileBlobs((prev) => {
      const next = { ...prev };
      newDocs.forEach((d, idx) => (next[d.id] = files[idx]));
      return next;
    });

    setDocs((prev) => [...newDocs, ...prev]);
  };

  const removeOne = (id: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== id));
    setFileBlobs((prev) => {
      const { [id]: _, ...rest } = prev;
      return rest;
    });
  };

  const handleRegisterRule = async (data: StyleCheckFormProps) => {
    try {
      if (!styleJobId) {
        toast.error("연결된 jobId가 없어서 규칙을 등록할 수 없어요.");
        return;
      }

      const presignRes = await fetch(
        `/api/final/presign?jobId=${encodeURIComponent(styleJobId)}`,
        { method: "POST" }
      );

      if (!presignRes.ok) {
        const text = await presignRes.text().catch(() => "");
        throw new Error(`presign 발급 실패: ${presignRes.status} ${text}`);
      }

      const { putUrl } = await presignRes.json();

      const finalRulesPayload = {
        jobId: styleJobId,
        company: data.company,
        rules: data,
      };

      const blob = new Blob([JSON.stringify(finalRulesPayload)], {
        type: "application/json",
      });

      const putRes = await fetch(putUrl, {
        method: "PUT",
        body: blob,
        headers: { "Content-Type": "application/json" },
      });

      if (!putRes.ok) {
        const text = await putRes.text().catch(() => "");
        throw new Error(`final 업로드 실패: ${putRes.status} ${text}`);
      }

      toast.success("형식 규칙이 최종 등록되었어요!");
    } catch (err: any) {
      console.error(err);
      toast.error(`규칙 등록 중 오류가 발생했어요. (${err?.message || err})`);
    }
  };

  const readyCounts = useMemo(() => {
    const counts: Record<DocType, number> = { 공문서: 0, 보고서: 0, 기타: 0 };
    docs.forEach((d) => d.status === "READY" && (counts[d.type] += 1));
    return counts;
  }, [docs]);

  const handleUploadAll = async () => {
    toast.dismiss();
    setShowStylePreview(false);

    const groups: { label: DocType; apiType: "report" }[] = [
      { label: "보고서", apiType: "report" },
    ];

    let anyStarted = false;

    for (const g of groups) {
      const batch = docs.filter(
        (d) => d.status === "READY" && d.type === g.label
      );
      if (batch.length === 0) continue;

      if (batch.length < 10) {
        alert(
          `"${g.label}" 유형은 최소 10개 이상부터 업로드됩니다. (현재 ${batch.length}개)`
        );
        continue;
      }

      const files: File[] = [];
      const idOrder: string[] = [];
      for (const d of batch) {
        const f = fileBlobs[d.id];
        if (!f) {
          setItemStatus(d.id, "ERROR");
          appendLog(`❌ 원본 파일이 메모리에서 사라졌습니다: ${d.name}`);
          continue;
        }
        files.push(f);
        idOrder.push(d.id);
      }
      if (files.length === 0) continue;

      anyStarted = true;
      appendLog(`Presign 요청 (${g.label}): ${files.length}개`);

      try {
        const presign = await requestPresignBatch(files, g.apiType);
        console.log("[FE] presign jobId =", presign.jobId);
        let doneCount = 0;

        setStyleJobId(presign.jobId);

        await Promise.all(
          presign.items.map(async (it: PresignItem, idx: number) => {
            const file = files[idx];
            const uiId = idOrder[idx];

            setItemStatus(uiId, "UPLOADING");
            appendLog(`업로드 시작: ${file.name}`);

            try {
              await uploadToS3(it.putUrl, it.requiredHeaders, file);
              setItemStatus(uiId, "DONE");
              doneCount += 1;
              appendLog(`✅ 완료: ${file.name}`);
            } catch (e: any) {
              setItemStatus(uiId, "ERROR");
              appendLog(`❌ 실패: ${file.name} (${e?.message || e})`);
            }
          })
        );

        appendLog(`배치 업로드 종료 (${g.label})`);

        if (doneCount === files.length) {
          toast.success("파일 등록 완료", {
            description: `${g.label} ${doneCount}개 업로드가 완료되었습니다.`,
            duration: 1200,
          });

          toast.loading("AI 형식 추출 중…", {
            id: "style-rules-loading",
            description: "문서 형식을 분석하고 있어요.",
            duration: Infinity,
          });
        }
      } catch (e: any) {
        appendLog(`❌ Presign 실패 (${g.label}): ${e?.message || e}`);
        setDocs((prev) =>
          prev.map((d) =>
            idOrder.includes(d.id) && d.status === "READY"
              ? { ...d, status: "ERROR" }
              : d
          )
        );
      }
    }

    if (!anyStarted) {
      alert(
        "업로드 가능한 항목이 없습니다. (READY 상태이면서 10개 이상인 유형)"
      );
    }
  };

  return (
    <div className="mx-auto w-full max-w-6xl p-6 xl:max-w-[1280px] 2xl:max-w-[1400px]">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_360px]">
        {/* LEFT */}
        <div className="space-y-6">
          <FileUploadCard
            onFileUpload={handleFilesUpload}
            onCompanyChange={handleCompanyChange}
          />

          {/* 툴바: READY 카운트 + 업로드 버튼 */}
          <div className="flex items-center justify-between rounded-lg border bg-white p-3">
            <div className="text-sm text-gray-600">
              READY — 보고서: {readyCounts["보고서"]}개
            </div>
            <button
              onClick={handleUploadAll}
              className="rounded-lg bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-black"
            >
              업로드 시작
            </button>
          </div>

          <UploadList items={docs} onRemove={removeOne} />
        </div>

        {/* RIGHT */}
        <aside className="lg:sticky lg:top-6">
          {showStylePreview && (
            <FileStylePreview
              data={styleData}
              onRegisterClick={handleRegisterRule}
            />
          )}
        </aside>
      </div>

      {/* SSE 로그 확인용 */}
      <pre className="mt-4 whitespace-pre-wrap text-xs text-gray-500">
        {log}
      </pre>
    </div>
  );
}
