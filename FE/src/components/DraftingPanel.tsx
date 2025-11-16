// src/components/DraftingPanel.tsx
"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation"; // 1. useRouter 임포트
import { useDraftStore } from "@/store/draftStore";
import { markJobReady } from "@/utils/api";

const QUICK_URL = `/api/fastapi/quick-process`; // 이건 그대로, 프록시 라우트 있음
const NEWS_URL = `/api/fastapi/news`; // ✅ Next 프록시 → FastAPI /fastapi/news

export default function DraftingPanel() {
  const router = useRouter(); // 2. useRouter 인스턴스 생성
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(false);
  const [companyOptions, setCompanyOptions] = useState<
    { id: string; displayName: string }[]
  >([]);
  const [companyListLoading, setCompanyListLoading] = useState(false);
  const [companyListError, setCompanyListError] = useState<string | null>(null);
  const [showCompanyDropdown, setShowCompanyDropdown] = useState(false);

  // 🔹 보도자료(news)용 추가 필드 상태
  const [newsForm, setNewsForm] = useState({
    department: "",
    chief_name: "",
    chief_rank: "",
    chief_number: "",
    staff_main_name: "",
    staff_main_rank: "",
    staff_main_number: "",
    staff_sub_name: "",
    staff_sub_rank: "",
    staff_sub_number: "",
    release_date: "", // YYYY-MM-DD
    press_time: "",
  });

  // Zustand 상태 불러오기
  const {
    jobId,
    docType,
    setDocType,
    company,
    setCompany,
    recipient,
    setRecipient,
    sender,
    setSender,
    title,
    setTitle,
    draft,
    setDraft,
    uploadedFileName,
    setJobId, // 3. setJobId 추가
  } = useDraftStore();

  const mapDocTypeForBackend = (v: string) => {
    if (v === "공문") return "official";
    if (v === "보도자료") return "news";
    if (v === "보고서") return "report";
    return "unknown";
  };

  const resolveCompanySlugForBackend = () => {
    if (docType === "보고서") {
      // 보고서는 회사 input 쓰고, 비어 있으면 기본값
      return (company && company.trim()) || "기본회사";
    }
    if (docType === "공문") return "공문_기본";
    if (docType === "보도자료") return "보도자료_기본";
    return "기본조직";
  };

  const loadCompanyList = async () => {
    // 이미 로딩 중이면 중복 호출 방지
    if (companyListLoading) return;

    // 이미 한 번 불러온 적 있으면 그냥 드롭다운만 열기
    if (companyOptions.length > 0) {
      setShowCompanyDropdown(true);
      return;
    }

    setCompanyListLoading(true);
    setCompanyListError(null);

    try {
      const res = await fetch("/api/company/list");
      if (!res.ok) {
        throw new Error(`Company list failed: ${res.status}`);
      }
      const data = (await res.json()) as { id: string; displayName: string }[];
      setCompanyOptions(data);
      setShowCompanyDropdown(true);
    } catch (e) {
      console.error("❌ 회사 목록 조회 오류:", e);
      setCompanyListError("회사 목록을 불러오지 못했어요.");
    } finally {
      setCompanyListLoading(false);
    }
  };

  // === FastAPI 호출 ===
  const handleStartClick = async () => {
    if (!draft && !uploadedFileName)
      return alert("초안 또는 파일을 입력해주세요.");
    if (!jobId)
      return alert("jobId가 없습니다. /review 진입 시 생성 로직 확인해주세요.");

    setLoading(true);

    const backendDocType = mapDocTypeForBackend(docType);
    const companySlug = resolveCompanySlugForBackend();

    try {
      // 🔹 1) 보도자료인 경우: /fastapi/news (application/x-www-form-urlencoded)
      if (docType === "보도자료") {
        // 필수값 검증
        if (
          !newsForm.chief_name ||
          !newsForm.chief_rank ||
          !newsForm.chief_number ||
          !newsForm.staff_main_name ||
          !newsForm.staff_main_rank ||
          !newsForm.staff_main_number ||
          !newsForm.release_date ||
          !newsForm.press_time ||
          !title ||
          !draft
        ) {
          alert("보도자료 필수 항목을 모두 입력해주세요.");
          setLoading(false);
          return;
        }

        const params = new URLSearchParams();

        params.append("jobId", jobId);
        params.append("doc_type", "news");
        params.append("companySlug", companySlug);

        params.append("department", newsForm.department || "");
        params.append("chief_name", newsForm.chief_name);
        params.append("chief_rank", newsForm.chief_rank);
        params.append("chief_number", newsForm.chief_number);

        params.append("staff_main_name", newsForm.staff_main_name);
        params.append("staff_main_rank", newsForm.staff_main_rank);
        params.append("staff_main_number", newsForm.staff_main_number);

        params.append("staff_sub_name", newsForm.staff_sub_name || "");
        params.append("staff_sub_rank", newsForm.staff_sub_rank || "");
        params.append("staff_sub_number", newsForm.staff_sub_number || "");

        params.append("title", title); // 보도자료 제목
        params.append("body", draft); // 초안 내용 그대로
        params.append("release_date", newsForm.release_date); // YYYY-MM-DD
        params.append("press_time", newsForm.press_time);
        params.append("want_presigned", "false");

        const res = await fetch(NEWS_URL, {
          method: "POST",
          headers: {
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
          },
          body: params.toString(),
        });

        if (!res.ok) {
          const errText = await res.text();
          console.error("❌ /fastapi/news 응답 원문:", errText);
          throw new Error(`news 요청 실패 (${res.status}): ${errText}`);
        }

        const data = await res.json();
        console.log("✅ /fastapi/news 응답:", data);

        const draftId = data.jobId || jobId;
        setJobId(draftId);

        await markJobReady(draftId, companySlug, "news");
        console.log("✅ Job Ready (news) 완료");

        router.push(`/edit/${draftId}`);
        return;
      }

      // 🔹 2) 그 외(공문/보고서): 기존 quick-process 그대로 유지
      const formData = new FormData();

      // ✅ 필수
      formData.append("jobId", jobId);
      formData.append("companySlug", companySlug);
      formData.append("doc_type", backendDocType);
      formData.append("subject", title || "");
      formData.append("receiver", recipient || "");
      formData.append("sender", sender || "");
      formData.append("body", draft || "");

      // 선택값
      formData.append("final_base_key", "final/base_public_v5.json");
      formData.append("want_presigned", "false");

      const file = fileInputRef.current?.files?.[0];
      if (file) formData.append("draft_file", file);

      const res = await fetch(QUICK_URL, { method: "POST", body: formData });

      if (!res.ok) {
        const errText = await res.text();
        console.error("❌ FastAPI 응답 원문:", errText);
        throw new Error(`FastAPI 요청 실패 (${res.status}): ${errText}`);
      }

      const data = await res.json();
      console.log("✅ FastAPI 응답:", data);

      const draftId = data.jobId || jobId;
      setJobId(draftId);

      await markJobReady(
        draftId,
        companySlug,
        backendDocType as "official" | "news" | "report"
      );
      console.log("✅ Job Ready API 호출 완료");

      router.push(`/edit/${draftId}`);
    } catch (e) {
      console.error("❌ FastAPI 오류:", e);
      alert("초안 생성 중 오류가 발생했습니다.");
    } finally {
      setLoading(false);
    }
  };

  // 파일 업로드 핸들러
  const handleFileUploadClick = () => fileInputRef.current?.click();
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      // 파일 이름만 상태에 반영 (파일 자체는 handleStartClick에서 전송)
      useDraftStore.setState({ uploadedFileName: file.name });
      console.log("📄 선택된 파일:", file.name);
    }
  };

  // === 렌더 ===
  return (
    <div className="lg:col-span-12 flex flex-col h-full bg-white rounded-lg shadow-lg">
      <div className="p-5 border-b border-gray-200">
        <h2 className="text-xl font-bold text-gray-800">새 문서 시작하기</h2>
      </div>

      <div className="flex-1 overflow-y-auto p-5 grid grid-cols-1 md:grid-cols-10 gap-6">
        {/* 왼쪽 폼 */}
        <div className="space-y-5 md:col-span-3">
          {/* 문서 유형 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              문서 유형
            </label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:ring-2 focus:ring-blue-500"
            >
              <option>공문</option>
              <option>보도자료</option>
              <option>보고서</option>
            </select>
          </div>

          {/* 조직 (보고서일 때만) */}
          {docType === "보고서" && (
            <div className="relative">
              <label className="block text-sm font-medium text-gray-700 mb-1">
                회사
              </label>
              <div className="flex flex-col space-y-1">
                <input
                  type="text"
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  onFocus={loadCompanyList} // 클릭/포커스 시 회사 목록 로딩 + 드롭다운 오픈
                  onClick={loadCompanyList}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  placeholder="회사명"
                />

                {/* 로딩 / 에러 메시지 (선택) */}
                {companyListLoading && (
                  <p className="text-xs text-gray-400">
                    회사 목록 불러오는 중...
                  </p>
                )}
                {companyListError && (
                  <p className="text-xs text-red-500">{companyListError}</p>
                )}
              </div>

              {/* 드롭다운 리스트 */}
              {showCompanyDropdown && companyOptions.length > 0 && (
                <ul className="absolute z-20 mt-1 w-full max-h-48 overflow-auto bg-white border border-gray-200 rounded-md shadow-lg text-sm">
                  {companyOptions.map((c) => (
                    <li
                      key={c.id}
                      className="px-3 py-2 hover:bg-gray-100 cursor-pointer"
                      onMouseDown={(e) => {
                        // onBlur 전에 선택되도록 mousedown 사용
                        e.preventDefault();
                        setCompany(c.displayName);
                        setShowCompanyDropdown(false);
                      }}
                    >
                      {c.displayName}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* 🔹 보도자료 전용 입력 폼 */}
          {docType === "보도자료" && (
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-gray-800">
                보도자료 정보
              </h3>

              <input
                className="w-full px-3 py-2 border rounded-md text-sm"
                placeholder="담당 부서"
                value={newsForm.department}
                onChange={(e) =>
                  setNewsForm((prev) => ({
                    ...prev,
                    department: e.target.value,
                  }))
                }
              />

              {/* 책임자 */}
              <div className="grid grid-cols-3 gap-2">
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="책임자 이름 *"
                  value={newsForm.chief_name}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      chief_name: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="책임자 직위 *"
                  value={newsForm.chief_rank}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      chief_rank: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="책임자 연락처 *"
                  value={newsForm.chief_number}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      chief_number: e.target.value,
                    }))
                  }
                />
              </div>

              {/* 담당자1 */}
              <div className="grid grid-cols-3 gap-2">
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자1 이름 *"
                  value={newsForm.staff_main_name}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_main_name: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자1 직위 *"
                  value={newsForm.staff_main_rank}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_main_rank: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자1 연락처 *"
                  value={newsForm.staff_main_number}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_main_number: e.target.value,
                    }))
                  }
                />
              </div>

              {/* 담당자2 (선택) */}
              <div className="grid grid-cols-3 gap-2">
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자2 이름"
                  value={newsForm.staff_sub_name}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_sub_name: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자2 직위"
                  value={newsForm.staff_sub_rank}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_sub_rank: e.target.value,
                    }))
                  }
                />
                <input
                  className="px-3 py-2 border rounded-md text-sm"
                  placeholder="담당자2 연락처"
                  value={newsForm.staff_sub_number}
                  onChange={(e) =>
                    setNewsForm((prev) => ({
                      ...prev,
                      staff_sub_number: e.target.value,
                    }))
                  }
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <span className="block text-xs text-gray-600 mb-1">
                    배포 날짜 *
                  </span>
                  <input
                    type="date"
                    className="w-full px-3 py-2 border rounded-md text-sm"
                    value={newsForm.release_date}
                    onChange={(e) =>
                      setNewsForm((prev) => ({
                        ...prev,
                        release_date: e.target.value,
                      }))
                    }
                  />
                </div>
                <div>
                  <span className="block text-xs text-gray-600 mb-1">
                    보도 시점 / 보도 가능 시점 *
                  </span>
                  <input
                    className="w-full px-3 py-2 border rounded-md text-sm"
                    placeholder="예: 즉시 보도 가능"
                    value={newsForm.press_time}
                    onChange={(e) =>
                      setNewsForm((prev) => ({
                        ...prev,
                        press_time: e.target.value,
                      }))
                    }
                  />
                </div>
              </div>
            </div>
          )}

          {/* 수신/발신 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              수신
            </label>
            <input
              type="text"
              value={recipient}
              onChange={(e) => setRecipient(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="예: △△기관 귀중"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              발신
            </label>
            <input
              type="text"
              value={sender}
              onChange={(e) => setSender(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="예: OO기관 OO부서"
            />
          </div>

          {/* 파일 업로드 */}
          <div className="flex flex-col items-center justify-center space-y-4">
            <div
              onClick={handleFileUploadClick}
              className="w-full p-8 border-2 border-dashed border-gray-300 rounded-lg text-center cursor-pointer hover:border-blue-500 bg-gray-50"
            >
              <p className="mt-1 text-sm text-gray-600">
                파일을 끌어다 놓거나 클릭하여 업로드
              </p>
              <p className="text-xs text-gray-500">DOCX, HWPX, HWP 지원</p>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                accept=".docx,.hwpx,.hwp"
                className="hidden"
              />
            </div>
            {uploadedFileName && (
              <p className="text-sm text-gray-600">
                선택된 파일: {uploadedFileName}
              </p>
            )}
          </div>
        </div>

        {/* 오른쪽: 초안 입력 */}
        <div className="space-y-5 md:col-span-7">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              제목
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="제목을 입력하세요."
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              초안 내용
            </label>
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={16}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="초안 내용을 입력하세요."
            />
          </div>
        </div>
      </div>

      {/* 하단 버튼 */}
      <div className="p-5 border-t border-gray-200 bg-gray-50 rounded-b-lg">
        <button
          onClick={handleStartClick}
          disabled={loading || (!draft && !uploadedFileName)}
          className="w-full px-4 py-2.5 bg-blue-600 text-white font-bold rounded-md shadow-sm hover:bg-blue-700 focus:ring-2 focus:ring-blue-500 disabled:opacity-50"
        >
          {loading ? "AI 초안 생성 중..." : "초안 AI 검토 시작하기"}
        </button>
      </div>
    </div>
  );
}
