import { StyleCheckFormProps } from "./stylecheck";
//  문서 유형
export type DocType = "공문서" | "보고서" | "기타";

//  업로드 파일 정보
export interface UploadFileInfo {
  company: string;
  docType: DocType;
  autoAnalyze: boolean;
  jobName?: string;
}

// 컴포넌트 Prop 타입
export interface FileUploadCardProps {
  company?: string;
  initialDocType?: DocType;
  defaultAutoAnalyze?: boolean;
  onFileUpload: (file: File[], meta: UploadFileInfo) => void;
  onCompanyChange?: (company: string) => void;
}

// 목록 전용
export type UploadStatus = "READY" | "UPLOADING" | "DONE" | "ERROR";

export interface UploadList {
  id: string;
  name: string;
  size: number;
  type: DocType;
  uploadedAt: string;
  status: UploadStatus;
  autoAnalyze: boolean;
}

export type FileStyleProps = {
  title?: string;
  data: StyleCheckFormProps;
  onRegisterClick?: (data: StyleCheckFormProps) => void;
  disabled?: boolean;
};

export type PresignItem = {
  fileId: string;
  key: string;
  putUrl: string;
  requiredHeaders: Record<string, string>;
};

export type PresignResponse = {
  jobId: string;
  expiresInSec: number;
  items: PresignItem[];
};
