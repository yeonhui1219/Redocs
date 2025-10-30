import { create } from 'zustand';
import { DraftState, DraftActions, PanelType, PanelStyle } from '@/types';

type StoreState = DraftState & DraftActions;

const initialState: DraftState = {
  viewMode: 'drafting',
  docType: '공문',
  company: '회사 A',
  team: '팀 A',
  personalStyle: '개인 기본',
  recipient: '△△기관 귀중',
  sender: 'OO기관 OO부서',
  title: '장비 교체 일정 통보에 관한 공문',
  draft: '1. 귀 기관의 무궁한 발전을 기원합니다.\n2. 금번 장비 정기 교체 일정이 도래하여...\n3. 교체 작업은...',
  uploadedFileName: null,
  fileUrl: null,
  score: 0,
  summary: '(AI 검토 결과)',
  rules: '(AI 적용 규칙)',
  diff: { input: '(원본 예시)', output: '(수정 예시)' },
  finalResult: '(최종 AI 코멘트)',
  previewDate: '',
  isAutoCorrect: false,
  isScriptLoaded: false, // 스크립트 로드 상태
  panelStyles: {
    drafting: 'default',
    editor: 'default',
    correction: 'default',
  },
};

export const useDraftStore = create<StoreState>((set, get) => ({
  ...initialState,

  // === 2. Actions (단순 상태 변경) ===
  setViewMode: (mode) => set({ viewMode: mode }),
  setDocType: (type) => set({ docType: type }),
  setCompany: (company) => set({ company: company }),
  setTeam: (team) => set({ team: team }),
  setPersonalStyle: (style) => set({ personalStyle: style }),
  setRecipient: (recipient) => set({ recipient: recipient }),
  setSender: (sender) => set({ sender: sender }),
  setTitle: (title) => set({ title: title }),
  setDraft: (draft) => set({ draft: draft }),
  setIsAutoCorrect: (toggle) => set({ isAutoCorrect: toggle }),
  setScriptLoaded: (isLoaded) => set({ isScriptLoaded: isLoaded }),

  // 패널 스타일 변경 액션
  setPanelStyle: (panel: PanelType, style: PanelStyle) => {
    set((state) => ({
      panelStyles: {
        ...state.panelStyles,
        [panel]: style,
      },
    }));
  },

  // === 3. Actions (비즈니스 로직) ===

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

  /** 파일 처리 (PDF URL 생성 및 상태 업데이트) */
  handleFile: (file: File) => {
    console.log("파일 선택됨:", file.name);

    // 이전 File URL이 있다면 해제
    get().cleanupFileUrl();

    // --- 테스트를 위한 임시 코드 ---
    // 실제로는 백엔드에서 받은 파일 URL을 사용해야 합니다.
    const testFileUrl = 'http://192.168.65.254:8000/sample.docx';
    console.log("임시 테스트 URL:", testFileUrl);

    set({
      uploadedFileName: 'sample.docx', // 임시 파일명
      fileUrl: testFileUrl,
    });
    // --- 테스트 코드 끝 ---

    // 파일 처리 후 바로 검토 단계로 이동
    // set({ viewMode: 'reviewing' }); // 사용자가 버튼을 누를 때 이동하도록 주석 처리
  },

  /** PDF URL 메모리 해제 */
  cleanupFileUrl: () => {
    const { fileUrl } = get();
    if (fileUrl) {
      URL.revokeObjectURL(fileUrl);
      set({ fileUrl: null });
    }
  },
}));
