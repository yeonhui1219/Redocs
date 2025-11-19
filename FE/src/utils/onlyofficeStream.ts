// FE/src/utils/onlyofficeStream.ts

// SSE 이벤트(onlyoffice_ready)에서 받는 데이터의 타입 정의
export interface OnlyOfficeReadyData {
  docKey: string;
  s3Url: string;
  token: string;
  expiresInSec: number;
  tokenExpiresInSec: number;
  userId: string;
  userName: string;
  title?: string;
  fileType: string;
}

// 이 함수에 전달할 콜백 함수들의 타입 정의
export interface StreamCallbacks {
  onReady: (data: OnlyOfficeReadyData) => void;
  onError: (error: Event) => void;
  onPing?: () => void;
}

/**
 * BE 서버의 /api/onlyoffice/stream 엔드포인트에 접속하여
 * SSE(Server-Sent Events)를 구독합니다.
 * * @param jobId - BE에 전달할 작업 ID
 * @param callbacks - onReady(성공), onError(실패) 콜백 함수들
 * @returns 연결을 닫을 수 있는 'close' 함수
 */
export function subscribeToOnlyOfficeStream(jobId: string, callbacks: StreamCallbacks) {
  
  // gemini.md의 배포 가이드에 따라, 실제 서버에서는 상대 경로 사용
  // const streamUrl = `http://k13e109.p.ssafy.io/api/onlyoffice/stream?jobId=${jobId}`;
  
  // 로컬 테스트 환경에서는 BE 서버 주소를 명시해야 할 수 있습니다.
  // (Nginx 프록시가 설정되었다고 가정하고 상대 경로 사용)
  const streamUrl = `/api/onlyoffice/stream?jobId=${jobId}`;

  console.log(`[SSE] Connecting to: ${streamUrl}`);
  const eventSource = new EventSource(streamUrl);

  // 1. (성공) "onlyoffice_ready" 이벤트 수신
  eventSource.addEventListener('onlyoffice_ready', (event) => {
    console.log('[SSE] Received event: onlyoffice_ready');
    try {
      const data: OnlyOfficeReadyData = JSON.parse(event.data);
      callbacks.onReady(data); // 성공 콜백 호출
      eventSource.close(); // 목적 달성, 연결 종료
    } catch (error) {
      console.error('[SSE] Failed to parse onReady data:', error);
      callbacks.onError(new Event("Invalid data format"));
    }
  });

  // 2. (연결 유지) "ping" 이벤트 수신
  eventSource.addEventListener('ping', (event) => {
    console.log('[SSE] Ping received');
    if (callbacks.onPing) {
      callbacks.onPing();
    }
  });

  // 3. (실패) "error" 이벤트 수신
  eventSource.onerror = (error) => {
    console.error('[SSE] Connection error:', error);
    callbacks.onError(error);
    eventSource.close(); // 오류 발생 시 연결 종료
  };

  // 4. (정리) 컴포넌트가 unmount될 때 호출할 수 있도록
  // 연결 종료 함수를 반환합니다.
  return () => {
    console.log('[SSE] Closing connection.');
    eventSource.close();
  };
}
