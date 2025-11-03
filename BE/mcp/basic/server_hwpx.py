import sys
import io
import os
import zipfile
import html
from typing import Dict
from fastmcp import FastMCP

print("[boot] start server_hwpx", file=sys.stderr)
app = FastMCP("hwpx-mcp")

@app.tool()
def ping() -> str:
    """연결 확인용 핑"""
    print("[tool] ping called", file=sys.stderr)
    return "pong"

DOCINFO_PATH = "DocInfo/docInfo.xml"

def _find_sections(zf: zipfile.ZipFile):
    """Contents 폴더의 section*.xml 자동 탐지"""
    return [n for n in zf.namelist() if n.startswith("Contents/section") and n.endswith(".xml")]

def _replace_in_zip_bytes(src_hwpx_path: str, replacements: Dict[str, str]) -> bytes:
    """HWPX(zip) 내부 XML 문자열 치환 + mimetype 무압축 처리"""
    out = io.BytesIO()
    with zipfile.ZipFile(src_hwpx_path, "r") as zin, \
         zipfile.ZipFile(out, "w") as zout:

        names = zin.namelist()
        # 1️⃣ mimetype을 먼저, 무압축으로
        if "mimetype" in names:
            mi = zin.getinfo("mimetype")
            data = zin.read("mimetype")
            zi = zipfile.ZipInfo("mimetype", date_time=mi.date_time)
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = mi.external_attr
            zout.writestr(zi, data)
            print("[zip] wrote mimetype (stored)", file=sys.stderr)

        # 2️⃣ 나머지 파일들
        sections = _find_sections(zin)
        print(f"[zip] sections: {sections}", file=sys.stderr)

        for name in names:
            if name == "mimetype":
                continue
            info = zin.getinfo(name)
            data = zin.read(name)

            if name in sections or name == DOCINFO_PATH:
                try:
                    text = data.decode("utf-8")
                    for k, v in replacements.items():
                        text = text.replace(k, v)
                    data = text.encode("utf-8")
                    print(f"[zip] replaced: {name}", file=sys.stderr)
                except UnicodeDecodeError:
                    print(f"[zip] skip binary: {name}", file=sys.stderr)

            zi = zipfile.ZipInfo(name, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)

    return out.getvalue()

@app.tool()
def create_hwpx(template_path: str, out_path: str, title: str, body: str) -> str:
    """HWPX 템플릿의 {{TITLE}}, {{BODY}}를 치환하여 새 파일 생성"""
    print("[tool] create_hwpx called", file=sys.stderr)
    if not os.path.isabs(template_path):
        return f"실패: template_path는 절대경로여야 합니다: {template_path}"
    if not os.path.exists(template_path):
        return f"실패: 템플릿이 존재하지 않습니다: {template_path}"
    if not out_path.lower().endswith(".hwpx"):
        return f"실패: out_path는 .hwpx 확장자를 권장합니다: {out_path}"

    # XML 안전하게 이스케이프
    safe_title = html.escape(title, quote=False)
    safe_body = html.escape(body.replace("\r\n", "\n"), quote=False)
    replacements = {"{{TITLE}}": safe_title, "{{BODY}}": safe_body}

    try:
        new_bytes = _replace_in_zip_bytes(template_path, replacements)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(new_bytes)
    except Exception as e:
        print(f"[tool] exception: {e!r}", file=sys.stderr)
        return f"생성 실패: {e!r}"

    print(f"[tool] 생성 완료 → {out_path}", file=sys.stderr)
    return f"생성 완료: {out_path}"

if __name__ == "__main__":
    print("[boot] run()", file=sys.stderr)
    try:
        app.run()
    except Exception as e:
        print(f"[boot] crashed: {e!r}", file=sys.stderr)
        raise
