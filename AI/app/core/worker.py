# app/core/worker.py
from pathlib import Path
from typing import Optional
import os, sys, subprocess
from .config import AIDC_HOME, WS_ROOT, WS_RULE_DIR, OUTPUT_DIR, PY

def run(cmd: list[str], cwd: Optional[Path] = None):
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    # 경로 전달
    env["AIDC_HOME"] = str(AIDC_HOME)
    env["WS_ROOT"] = str(WS_ROOT)
    env["RULE_DIR"] = str(WS_RULE_DIR)

    # GMS 키 전달(있으면)
    for key in ["GMS_URL", "GMS_KEY", "GMS_KEY_FILE"]:
        if os.getenv(key):
            env[key] = os.getenv(key)
            print(f"[DEBUG] passing {key} ->", (env[key][:6] + "...") if key == "GMS_KEY" else env[key])

    print(f">> Running command: {' '.join(cmd)}")
    if cwd:
        print(f">> Working directory: {cwd}")
    
    res = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    
    # --- 여기서 실제 에러/로그를 다 찍어줌 ---
    print(">> [run] STDOUT:")
    if res.stdout:
        print(res.stdout)
    else:
        print("(empty)")
    
    print(">> [run] STDERR (전체):")
    if res.stderr:
        print(res.stderr, file=sys.stderr)
        # 전체 stderr를 에러 메시지에도 포함
        stderr_full = res.stderr
    else:
        print("(empty)", file=sys.stderr)
        stderr_full = "(no stderr)"
    # -----------------------------------------
    
    if res.returncode != 0:
        # 전체 stderr를 에러 메시지에 포함
        raise RuntimeError(
            f"Command failed with exit code {res.returncode}\n"
            f"STDERR:\n{stderr_full}"
        )

def run_auto_fix(input_path: Path, org: str, out_dir: Path, rules_path: Optional[Path] = None):
    out_dir.mkdir(parents=True, exist_ok=True)
    run_py = AIDC_HOME / "checker" / "run_auto_fix.py"
    cmd = [
        PY, str(run_py),
        "--input", str(input_path),
        "--org", org,
        "--mode", "all",
        "--output-dir", str(out_dir),
        "--output-prefix", "문서",
    ]
    if rules_path and rules_path.exists():
        cmd.extend(["--rules", str(rules_path)])
    run(cmd, cwd=AIDC_HOME)

def collect_fixed_docx_bytes(out_dir: Path, fallback_input: Path) -> bytes:
    fixed_txt = next(out_dir.glob("문서_수정본_*.txt"), None)
    if fixed_txt and fixed_txt.exists():
        fixed_text = fixed_txt.read_text(encoding="utf-8")
        from .text_utils import txt_to_docx_bytes
        return txt_to_docx_bytes(fixed_text)
    if fallback_input.suffix.lower() == ".docx":
        return fallback_input.read_bytes()
    from .text_utils import txt_to_docx_bytes
    return txt_to_docx_bytes(fallback_input.read_text(encoding="utf-8"))

