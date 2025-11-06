#!/usr/bin/env bash
set -euo pipefail

# === 설정값 (필요시 수정) =========================================
PROJECT_DIR="/workspace"          # 작업 폴더
VENV_DIR="$PROJECT_DIR/.venv"     # 가상환경 위치
KERNEL_NAME="runpod_venv"         # 주피터 커널 이름
KERNEL_DISPLAY="Python (RunPod)"  # 주피터 커널 표시명
TORCH_CUDA="cu121"                # PyTorch CUDA 빌드 (cu121 / cu118 / cpu)
REQ_TXT="$PROJECT_DIR/requirements.txt"  # 있으면 자동 설치
# =================================================================

echo "➡️  nvidia-smi"
command -v nvidia-smi >/dev/null && nvidia-smi || echo "No nvidia-smi (CPU or driver not exposed)"

echo "➡️  Python / pip 버전"
python3 --version || true
python3 -m pip --version || true

mkdir -p "$PROJECT_DIR"
cd "$PROJECT_DIR"

# 1) 가상환경
if [ ! -d "$VENV_DIR" ]; then
  echo "➡️  가상환경 생성: $VENV_DIR"
  python3 -m venv "$VENV_DIR"
else
  echo "ℹ️  가상환경 존재: $VENV_DIR"
fi
# shellcheck disable=SC1090
source "$VENV_DIR/bin/activate"

echo "➡️  pip 업그레이드"
python -m pip install -U pip wheel setuptools

# 2) 코어 툴
echo "➡️  Jupyter / ipykernel"
pip install -U jupyterlab ipykernel

# 3) PyTorch (CUDA 버전에 맞춰 설치)
if [[ "$TORCH_CUDA" == "cpu" ]]; then
  echo "➡️  PyTorch (CPU)"
  pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
else
  echo "➡️  PyTorch ($TORCH_CUDA)"
  pip install --index-url "https://download.pytorch.org/whl/$TORCH_CUDA" torch torchvision torchaudio
fi

# 4) 자주 쓰는 라이브러리 + LLM
echo "➡️  Common / LLM 패키지"
pip install -U numpy pandas scikit-learn matplotlib tqdm seaborn requests pillow
pip install -U transformers accelerate bitsandbytes safetensors

# 5) requirements.txt 있으면 추가 설치
if [ -f "$REQ_TXT" ]; then
  echo "➡️  requirements.txt 설치"
  pip install -r "$REQ_TXT" || true
fi

# 6) 주피터 커널 등록(중복 등록 시 에러 무시)
echo "➡️  Jupyter 커널 등록: $KERNEL_DISPLAY"
python -m ipykernel install --user --name "$KERNEL_NAME" --display-name "$KERNEL_DISPLAY" || true

# 7) 품질-of-life: venv 자동 활성화 alias
BASHRC="$HOME/.bashrc"
if ! grep -q "alias workon_runpod" "$BASHRC" 2>/dev/null; then
  echo "➡️  ~/.bashrc alias 추가"
  {
    echo ""
    echo "# RunPod helper"
    echo "alias workon_runpod='source $VENV_DIR/bin/activate && cd $PROJECT_DIR'"
  } >> "$BASHRC"
fi

echo ""
echo "✅ 세팅 완료!"
echo "   • 커널: $KERNEL_DISPLAY"
echo "   • 가상환경: $VENV_DIR"
echo "   • 폴더: $PROJECT_DIR"
echo "   다음 단계:"
echo "   1) VSCode 노트북 우상단 Select Kernel → \"$KERNEL_DISPLAY\" 선택"
echo "   2) 셀에서 '!nvidia-smi' 실행해 GPU 확인"
