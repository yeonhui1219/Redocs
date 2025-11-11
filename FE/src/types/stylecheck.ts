export type StyleCheckButtonProps = {
  onClick?: () => void;
  active?: boolean;
  className?: string;
};

export type StyleCheckPanelProps = {
  isOpen: boolean;
  onClose: () => void;
  children?: React.ReactNode;
};

export type StyleCheckFormProps = {
  company: string;
  titleFont: string;
  bodyFont: string;
  titleSizePt: number[] | "";
  bodySizePt: number | "";
  indent: number | "";
  lineHeight: number | "";
  listStyle: string;
  dateFormat: string;
};
