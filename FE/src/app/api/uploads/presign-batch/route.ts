// src/app/api/uploads/presign-batch/route.ts
import { NextRequest, NextResponse } from "next/server";

// ----- 프록시 모드 토글 -----
const TARGET = process.env.BE_PRESIGN_TARGET?.replace(/\/$/, ""); // 끝 슬래시 제거
// route.ts 최상단 근처
console.log("[presign] TARGET =", process.env.BE_PRESIGN_TARGET);

// Next의 Edge 런타임은 AWS SDK v3 presign에서 제약이 있으니 Node 런타임 고정 권장
export const runtime = "nodejs";

// ======================= 프록시 모드 =======================
// BE_PRESIGN_TARGET 이 설정되면, 동일 경로를 외부 서버로 프록시
async function handleProxy(req: NextRequest) {
  const bodyText = await req.text();
  const idempotency =
    req.headers.get("Idempotency-Key") ?? `dev-${crypto.randomUUID()}`;

  const res = await fetch(`${TARGET}/api/uploads/presign-batch`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotency,
      // 필요한 경우 Authorization 등 추가 복사
      // Authorization: req.headers.get("Authorization") ?? "",
    },
    body: bodyText,
    // 서버사이드 요청이라 CORS 영향 없음
  });

  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("Content-Type") || "application/json",
    },
  });
}

// ======================= 로컬 presign 모드 =======================
// 아래는 기존에 주신 presign 생성 코드 (약간 정리 + 하이픈 정규식 보정)
import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

const BUCKET = process.env.S3_BUCKET as string;
const REGION = process.env.S3_REGION || "ap-northeast-2";
const EXPIRES = 900; // 15min

const s3 = new S3Client({
  region: REGION,
  credentials: {
    accessKeyId: process.env.S3_ACCESS_KEY_ID as string,
    secretAccessKey: process.env.S3_SECRET_ACCESS_KEY as string,
  },
});

const DOCX_MIME =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

function sanitizeCompany(company: string) {
  return company.replace(/[\\/]/g, "-").trim();
}
function ensureDocx(filename: string) {
  return /\.docx$/i.test(filename);
}
function toSlug(s: string) {
  return (
    s
      .normalize("NFKD")
      // 하이픈 위치 보정
      .replace(/[^\w\s가-힣-]/g, "")
      .trim()
      .replace(/\s+/g, "-")
  );
}

async function handleLocalPresign(req: NextRequest) {
  try {
    const idempotencyKey = req.headers.get("Idempotency-Key") || undefined;
    // TODO: idempotencyKey 중복 방지 저장 로직(Optional)

    const body = await req.json();
    const { company, type, jobName, files } = body || {};

    // ── 검증
    if (!company) {
      return NextResponse.json(
        { code: "COMPANY_REQUIRED", message: "회사명(company)은 필수입니다." },
        { status: 400 }
      );
    }
    if (!["report", "news"].includes(type)) {
      return NextResponse.json(
        {
          code: "TYPE_INVALID",
          message: "파일유형(type)은 report 또는 news만 허용합니다.",
        },
        { status: 400 }
      );
    }
    if (!Array.isArray(files) || files.length < 10) {
      return NextResponse.json(
        {
          code: "MIN_FILES_10",
          message: "파일은 최소 10개 이상이어야 합니다.",
        },
        { status: 400 }
      );
    }

    // 용량 정책(예시)
    const singleMax = 50 * 1024 * 1024; // 50MB
    const totalMax = 1 * 1024 * 1024 * 1024; // 1GB
    let total = 0;

    for (const f of files) {
      if (!ensureDocx(f.filename)) {
        return NextResponse.json(
          {
            code: "INVALID_EXTENSION",
            message: "허용되지 않는 확장자입니다(.docx만 허용).",
            detail: f.filename,
          },
          { status: 400 }
        );
      }
      if (typeof f.size !== "number" || f.size <= 0 || f.size > singleMax) {
        return NextResponse.json(
          {
            code: "FILE_TOO_LARGE",
            message: "단일 파일 크기 제한을 초과했습니다(≤ 50MB).",
            detail: f.filename,
          },
          { status: 400 }
        );
      }
      total += f.size;
    }
    if (total > totalMax) {
      return NextResponse.json(
        {
          code: "TOTAL_TOO_LARGE",
          message: "총합 용량(≤ 1GB)을 초과했습니다.",
        },
        { status: 400 }
      );
    }

    // ── presign 생성
    const jobId = crypto.randomUUID();
    const companySlug = toSlug(sanitizeCompany(company)) || "company";
    const basePrefix = `raw/${type}/${companySlug}/${jobId}`;

    const items = await Promise.all(
      files.map(async (f: any) => {
        const fileId = crypto.randomUUID();
        const key = `${basePrefix}/${fileId}`;

        const command = new PutObjectCommand({
          Bucket: BUCKET,
          Key: key,
          // ContentType: DOCX_MIME,
          Metadata: {
            "job-id": jobId,
            "file-id": fileId,
          },
          // ServerSideEncryption / SSEKMSKeyId 필요 시 주석 해제
          // ServerSideEncryption: "aws:kms",
          // SSEKMSKeyId: process.env.S3_KMS_KEY_ID,
        });

        const putUrl = await getSignedUrl(s3, command, { expiresIn: EXPIRES });

        const requiredHeaders: Record<string, string> = {
          // "Content-Type": DOCX_MIME,
          "x-amz-meta-job-id": jobId,
          "x-amz-meta-file-id": fileId,
        };

        return { fileId, key, putUrl, requiredHeaders };
      })
    );

    return NextResponse.json(
      { jobId, expiresInSec: EXPIRES, items },
      { status: 200 }
    );
  } catch (e: any) {
    console.error(e);
    return NextResponse.json(
      { code: "INTERNAL_ERROR", message: "서버 오류가 발생했습니다." },
      { status: 500 }
    );
  }
}

// ======================= 엔트리 =======================
export async function POST(req: NextRequest) {
  // 대상이 지정되어 있으면 프록시, 아니면 로컬 presign
  if (TARGET) {
    return handleProxy(req);
  }
  return handleLocalPresign(req);
}
