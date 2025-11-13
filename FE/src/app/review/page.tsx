"use client";

import { useEffect } from 'react';
import { useDraftStore } from '@/store/draftStore';
// import DraftForm from '@/components/DraftForm'; // Assuming this component exists

export default function ReviewPage() {
  // 스토어에서 jobId를 설정하는 액션만 가져옵니다.
  const setJobId = useDraftStore((state) => state.setJobId);
  const startNewDraftSession = useDraftStore((state) => state.startNewDraftSession);

  useEffect(() => {
    // (중요) 페이지가 로드될 때마다 '무조건' 새 jobId를 받습니다.
    console.log("새로운 문서 작업을 위해 새 jobId를 발급받습니다.");

    const fetchNewJobId = async () => {
      try {
        // 백엔드에서 새 ID를 받아옵니다.
        const response = await fetch('/api/jobs/new', {
          method: 'POST',
          headers: {
            'accept': '*/*',
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({ jobName: "New Draft" })
        });
        const data = await response.json(); // { jobId: 'new-abc-456' }

        // (중요) 스토어의 다른 값(draft, title)은 건드리지 않고
        // jobId만 새 값으로 덮어씌웁니다.
        setJobId(data.jobId);
        console.log("New jobId issued:", data.jobId);

      } catch (error) {
        console.error("Failed to fetch new jobId:", error);
      }
    };

    fetchNewJobId();
    
  }, [setJobId]); // ⬅️ 마운트 시 1회만 실행

  return (
    <div>
      <h1>초안 작성 (Review)</h1>
      
      {/* 이 폼은 스토어의 title, draft 등을 사용합니다.
        페이지가 리로드되어도 jobId만 바뀌고 이 값들은 유지됩니다.
      */}
      {/* <DraftForm /> */}
      <p>Draft form placeholder. The draft content is preserved across new jobs.</p>
      
      {/* 이 버튼을 눌렀을 때만 폼 내용이 리셋됨 */}
      <button onClick={startNewDraftSession} className="mt-4 p-2 bg-red-500 text-white rounded">
        완전히 새로 작성하기 (내용 지우기)
      </button>
    </div>
  );
}