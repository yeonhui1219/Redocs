// (SSE의 OnlyOfficeReadyData 타입을 재사용합니다)
import { OnlyOfficeReadyData } from './onlyofficeStream'; 

const POLLING_INTERVAL_MS = 2000; // 2초마다 질문
const MAX_ATTEMPTS = 30; // 30번 시도 (총 1분 대기)

// Polling 함수에 전달할 콜백
interface PollCallbacks {
  onReady: (data: OnlyOfficeReadyData) => void;
  onError: (error: Error) => void;
  onTimeout: () => void;
}

/**
 * BE 서버의 /api/onlyoffice/result 엔드포인트를
 * 작업이 완료될 때까지 주기적으로 Polling합니다.
 * @param jobId - BE에 전달할 작업 ID
 * @param callbacks - onReady(성공), onError(실패), onTimeout(시간 초과)
 * @returns 연결을 닫을 수 있는 'close' 함수
 */
export function startPollingForResult(jobId: string, callbacks: PollCallbacks) {
  let attempts = 0;
  let isStopped = false;

  const poll = async () => {
    if (isStopped) return; // 중단 신호가 오면 정지
    attempts++;

    // 1. 최대 시도 횟수 초과 (타임아웃)
    if (attempts > MAX_ATTEMPTS) {
      callbacks.onTimeout();
      return;
    }

    try {
      // 2. BE의 /result API 호출
      // (gemini.md의 Nginx 프록시 설정을 가정하고 상대 경로 사용)
      const response = await fetch(`/api/onlyoffice/result?jobId=${jobId}`);

      if (response.status === 202) {
        // 3. "아직 처리 중" (202 Accepted)
        // -> 2초 후 다시 시도
        console.log(`[Polling] Job ${jobId} not ready... (Attempt ${attempts})`);
        setTimeout(poll, POLLING_INTERVAL_MS);

      } else if (response.status === 200) {
        // 4. "성공" (200 OK)
        // -> BE가 보낸 "재료"(s3Url, docKey, token)를 파싱
        const data: OnlyOfficeReadyData = await response.json();
        console.log('[Polling] ✅ Job ready! Data received.');
        callbacks.onReady(data); // 성공 콜백 호출

      } else {
        // 5. "실패" (404, 500 등)
        throw new Error(`Invalid response status: ${response.status}`);
      }
    } catch (error) {
      console.error('[Polling] ❌ Error:', error);
      callbacks.onError(error instanceof Error ? error : new Error(String(error)));
    }
  };

  poll(); // 첫 번째 Polling 시작

  // 7. 클린업(Cleanup) 함수 반환
  return () => {
    isStopped = true;
  };
}