import { create } from 'zustand';
import { DraftState, DraftActions } from '@/types';

type StoreState = DraftState & DraftActions;

export const useDraftStore = create<StoreState>((set, get) => ({
  // === 1. State ===
  jobId: null, // ⬅️ "현재" 작업 세션의 ID
  viewMode: 'drafting',
  docType: '공문',
  company: '회사 A',
  team: '팀 A',
  personalStyle: '개인 기본',
  recipient: '',
  sender: '',
  title: '',
  draft: ``,
  uploadedFileName: null,
  fileUrl: null,
  documentKey: null, // OnlyOffice 고유 문서 키
  score: 0,
  summary: '(AI 검토 결과)',
  rules: '(AI 적용 규칙)',
  diff: { input: '(원본 예시)', output: '(수정 예시)' },
  finalResult: '(최종 AI 코멘트)',
  previewDate: '',
  isAutoCorrect: false,
  isScriptLoaded: false, // 스크립트 로드 상태
  docEditor: null, // OnlyOffice 에디터 인스턴스

  // === 2. Actions (단순 상태 변경) ===
  setViewMode: (mode) => set({ viewMode: mode }),
  setDocType: (type) => set({ docType: type }),
  setCompany: (company) => set({ company }),
  setTeam: (team) => set({ team }),
  setPersonalStyle: (style) => set({ personalStyle: style }),
  setRecipient: (recipient) => set({ recipient }),
  setSender: (sender) => set({ sender }),
  setTitle: (title) => set({ title }),
  setDraft: (draft) => set({ draft }),
  setIsAutoCorrect: (toggle) => set({ isAutoCorrect: toggle }),
  setScriptLoaded: (isLoaded) => set({ isScriptLoaded: isLoaded }),
  setDocEditor: (editor) => set({ docEditor: editor }),

  /** (수정) jobId만 업데이트합니다. 다른 데이터는 절대 건드리지 않습니다. */
  setJobId: (jobId: string) => {
    set({ jobId: jobId });
  },

  // === 3. Actions (비즈니스 로직) ===

  /** (이름 변경) '완전히 새로 작성하기' 버튼 전용 리셋 함수 */
  startNewDraftSession: () => {
    set({
      // 사용자 설정(company, team 등)은 남기고,
      // 문서 내용과 jobId만 초기화합니다.
      jobId: null, // ⬅ 어차피 /review 가면 새로 받음
      title: '',
      recipient: '',
      draft: ``,
      fileUrl: null,
      documentKey: null,
      // ... (AI 결과 등 초기화) ...
    });
  },

  /** AI 결과 UI 업데이트 (시뮬레이션) */
  updateAiResults: () => {
    const randomScore = Math.floor(Math.random() * (98 - 85 + 1)) + 85;
    set({
      previewDate: `시행일: ${new Date().toLocaleDateString('ko-KR')}`,
      score: randomScore,
      summary: `... (AI 형식 요약 결과) ...`,
      rules: `... (AI 적용 규칙 설명) ...`,
      diff: { input: '<del>교체</del>', output: '<ins>교체(완료)</ins>' },
      finalResult: `<p>AI 검토 완료 (Score: ${randomScore}%)</p>`,
    });
  },

  /** 백엔드로부터 받은 파일 정보로 상태를 업데이트하고, 검토 모드로 전환합니다. */
  setUploadedFileInfo: (data: { fileUrl: string; key: string; title: string }) => {
    // 이전 파일 정보가 있다면 정리
    get().cleanupFileUrl();

    set({
      fileUrl: data.fileUrl,
      documentKey: data.key,
      uploadedFileName: data.title,
      viewMode: 'reviewing',
    });
  },

  /** 파일 관련 상태를 초기화합니다. */
  cleanupFileUrl: () => {
    set({
      fileUrl: null,
      documentKey: null,
      uploadedFileName: null,
    });
  },
}));
