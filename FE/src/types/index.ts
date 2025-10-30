// src/types/index.ts

export type ViewMode = 'drafting' | 'reviewing' | 'editing';

// AI 검토 결과 Diff 타입
export interface AiDiff {
  input: string;
  output: string;
}

// 스타일 관리 타입
export type PanelType = 'drafting' | 'editor' | 'correction';
export type PanelStyle = 'default' | 'card' | 'compact';
export type PanelStyles = {
  [key in PanelType]: PanelStyle;
};


// 스토어의 State 타입
export interface DraftState {
  viewMode: ViewMode;
  docType: string;
  company: string;
  team: string;
  personalStyle: string;
  recipient: string;
  sender: string;
  title: string;
  draft: string;
  uploadedFileName: string | null;
  fileUrl: string | null;
  documentKey: string | null; // 문서 고유 키 (OnlyOffice용)
  score: number;
  summary: string;
  rules: string;
  diff: AiDiff;
  finalResult: string;
  previewDate: string;
  isAutoCorrect: boolean;
  isScriptLoaded: boolean; // 스크립트 로드 상태

  // 패널 스타일
  panelStyles: PanelStyles;
}

// 스토어의 Actions 타입
export interface DraftActions {
  setViewMode: (mode: ViewMode) => void;
  setDocType: (type: string) => void;
  setCompany: (company: string) => void;
  setTeam: (team: string) => void;
  
  // ⬇️ 누락된 함수 4개 추가
  setPersonalStyle: (style: string) => void;
  setRecipient: (recipient: string) => void;
  setSender: (sender: string) => void;
  setTitle: (title: string) => void;
  
  setDraft: (draft: string) => void;
  setUploadedFileInfo: (data: { fileUrl: string; key: string; title: string }) => void; // 파일 업로드 정보 설정
  setIsAutoCorrect: (toggle: boolean) => void;

  // 스타일 액션
  setPanelStyle: (panel: PanelType, style: PanelStyle) => void;

  // 비즈니스 로직

  updateAiResults: () => void;
  cleanupFileUrl: () => void;
  setScriptLoaded: (isLoaded: boolean) => void;
}