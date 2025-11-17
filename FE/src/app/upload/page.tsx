// src/app/upload/page.tsx
"use client";

import { useMemo, useState } from "react";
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

export default function UploadPage() {
  const [docs, setDocs] = useState<UploadItem[]>([]);
  const [fileBlobs, setFileBlobs] = useState<Record<string, File>>({}); // id -> File
  const [company, setCompany] = useState<string>("우리회사");
  const [log, setLog] = useState("");
  const [showStylePreview, setShowStylePreview] = useState(false);
  const [styleJobId, setStyleJobId] = useState<string | null>(null);

  const appendLog = (m: string) => setLog((prev) => prev + m + "\n");

  const [styleData, setStyleData] = useState<StyleCheckFormProps>({
    company,
    titleFont: "맑은 고딕 Bold",
    bodyFont: "맑은 고딕",
    titleSizePt: [13, 14],
    bodySizePt: 11,
    indent: 2,
    lineHeight: 160,
    listStyle: "1. 가. 1)",
    dateFormat: "YYYY. M. D.",
  });

  const handleCompanyChange = (name: string) => {
    setCompany(name);
    setStyleData((prev) => ({ ...prev, company: name }));
  };

  // ───────────────────────────────── Presign API
  // 환경변수로 Presign 서버 Base URL을 받음
  const PRESIGN_BASE =
    process.env.NEXT_PUBLIC_PRESIGN_BASE ?? "http://localhost:8081";

  const FASTAPI_BASE =
    process.env.NEXT_PUBLIC_FASTAPI_BASE ?? "http://localhost:8001";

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
    // 1) presign이 준 헤더만 사용 (대소문자 보정)
    const headers = new Headers();
    Object.entries(requiredHeaders || {}).forEach(([k, v]) =>
      headers.set(k, v)
    );

    // 2) 디버깅 로그: 실제 보낼 헤더를 눈으로 확인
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

    // 3) PUT 요청
    const res = await fetch(putUrl, { method: "PUT", headers, body: file });

    if (!res.ok) {
      const text = await res.text().catch(() => "");
      throw new Error(`PUT ${res.status} ${text}`);
    }
  }

  const setItemStatus = (id: string, status: UploadItem["status"]) => {
    setDocs((prev) => prev.map((d) => (d.id === id ? { ...d, status } : d)));
  };

  // 파일 추가: 목록엔 그냥 쌓고, 파일 원본은 fileBlobs에 저장
  const handleFilesUpload = async (files: File[], meta: UploadFileInfo) => {
    if (!files?.length) return;

    const newDocs: UploadItem[] = files.map((f) => {
      const id = crypto.randomUUID();
      return {
        id,
        name: f.name,
        size: f.size,
        type: meta.docType, // '공문서' | '보고서' | '기타'
        uploadedAt: new Date().toISOString(),
        status: "READY",
        autoAnalyze: meta.autoAnalyze,
      };
    });

    // 파일 원본 저장
    setFileBlobs((prev) => {
      const next = { ...prev };
      newDocs.forEach((d, idx) => (next[d.id] = files[idx]));
      return next;
    });

    // 목록 갱신(최신이 위로 오게)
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

      // 1) final용 presign 발급
      const presignRes = await fetch(
        `${FASTAPI_BASE}/final/presign?jobId=${encodeURIComponent(styleJobId)}`,
        { method: "POST" }
      );

      if (!presignRes.ok) {
        const text = await presignRes.text().catch(() => "");
        throw new Error(`presign 발급 실패: ${presignRes.status} ${text}`);
      }

      const { putUrl } = await presignRes.json();

      // 2) 최종 규칙 JSON
      const finalRulesPayload = {
        jobId: styleJobId,
        company: data.company,
        rules: data,
      };

      const blob = new Blob([JSON.stringify(finalRulesPayload)], {
        type: "application/json",
      });

      // 3) PUT 업로드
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

  // 업로드 대기중(READY) 개수/유형 카운트
  const readyCounts = useMemo(() => {
    const counts: Record<DocType, number> = { 공문서: 0, 보고서: 0, 기타: 0 };
    docs.forEach((d) => d.status === "READY" && (counts[d.type] += 1));
    return counts;
  }, [docs]);

  // 업로드 실행 버튼: 유형별로 그룹핑해서 배치 업로드
  const handleUploadAll = async () => {
    toast.dismiss();
    setShowStylePreview(false);
    // 보고서/공문서 유형별로만 업로드(기타는 스킵 또는 정책 정의)
    const groups: { label: DocType; apiType: "report" }[] = [
      { label: "보고서", apiType: "report" },
    ];

    let anyStarted = false;

    for (const g of groups) {
      const batch = docs.filter(
        (d) => d.status === "READY" && d.type === g.label
      );
      if (batch.length === 0) continue;

      // 정책: 최소 10개 미만이면 알림만 띄우고 건너뜀
      if (batch.length < 10) {
        alert(
          `"${g.label}" 유형은 최소 10개 이상부터 업로드됩니다. (현재 ${batch.length}개)`
        );
        continue;
      }

      // 원본 File 배열 만들기(목록 순서 유지)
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
          // 1) 짧은 완료 토스트 (자동 사라짐)
          const SUCCESS_MS = 1200;

          toast.success("파일 등록 완료", {
            description: `${g.label} ${doneCount}개 업로드가 완료되었습니다.`,
            duration: SUCCESS_MS,
          });

          setTimeout(() => {
            const loadingId = `${g.apiType}-rules-loading`;
            toast.loading("AI 형식 추출 중…", {
              id: loadingId,
              description: "문서 형식을 분석하고 있어요.",
              duration: Infinity,
            });

            setTimeout(() => {
              setShowStylePreview(true);
              toast.success("규칙 추출 성공", {
                id: loadingId, // 로딩 → 성공으로 업데이트
                description:
                  "규칙 추출이 완료되었습니다. 확인 후 등록해주세요.",
                duration: 2000,
              });
            }, 4000);
          }, SUCCESS_MS + 100);
        }
      } catch (e: any) {
        appendLog(`❌ Presign 실패 (${g.label}): ${e?.message || e}`);
        // 이 그룹에 포함된 READY 항목들을 ERROR로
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
    </div>
  );
}
