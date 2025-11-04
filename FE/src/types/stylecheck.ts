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
  fontFamily: string;
  fontSize: number | "";
  indent: number | "";
  lineHeight: number | "";
  listStyle: string;
  dateFormat: string;
};
