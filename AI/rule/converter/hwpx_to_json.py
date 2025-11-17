"""HWPX 파일을 JSON으로 변환"""
import os, sys, json, zipfile, re, hashlib
from typing import Any, Dict
from ..config import ATTR_PREFIX, TEXT_KEY, COMMON_LIST_TAGS, REF_KEYS_SUFFIXES

try:
    import xmltodict
except ImportError:
    print("[ERROR] 'xmltodict'가 필요합니다. 설치: pip install xmltodict")
    sys.exit(1)


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def read_xml(zipf: zipfile.ZipFile, name: str) -> Dict[str, Any]:
    xml_bytes = zipf.read(name)
    return xmltodict.parse(
        xml_bytes,
        attr_prefix=ATTR_PREFIX,
        cdata_key=TEXT_KEY,
        force_list=COMMON_LIST_TAGS
    )


def section_index(s: str) -> int:
    m = re.findall(r"section(\d+)\.xml$", s)
    return int(m[0]) if m else 999999


def convert_hwpx_to_json(hwpx_path: str, out_dir: str) -> Dict[str, Any]:
    """
    HWPX 파일을 JSON으로 변환
    
    Args:
        hwpx_path: HWPX 파일 경로
        out_dir: 출력 디렉토리
        
    Returns:
        변환된 JSON 데이터와 이미지 정보를 포함한 딕셔너리
    """
    ensure_dir(out_dir)
    bin_out = os.path.join(out_dir, "binary")
    ensure_dir(bin_out)

    with zipfile.ZipFile(hwpx_path, "r") as z:
        names = z.namelist()

        # 1) BinData 추출(이미지 등)
        images = []
        for name in names:
            low = name.lower()
            if low.startswith("bindata/") and not low.endswith("/"):
                data = z.read(name)
                h = sha1(data)
                base = os.path.basename(name)
                _, ext = os.path.splitext(base)
                out_name = f"{h}{ext}"
                out_path = os.path.join(bin_out, out_name)
                with open(out_path, "wb") as f:
                    f.write(data)
                images.append({"zip_path": name, "sha1": h, "filename": out_name, "size": len(data)})

        # 2) 모든 XML → JSON
        xml_json_map: Dict[str, Any] = {}
        for name in names:
            if name.lower().endswith(".xml"):
                try:
                    xml_json_map[name] = read_xml(z, name)
                except Exception as e:
                    xml_json_map[name] = {"__error__": str(e)}

        # 3) 원본 전체를 그대로 저장
        merged_path = os.path.join(out_dir, "merged_json.json")
        with open(merged_path, "w", encoding="utf-8") as f:
            json.dump(xml_json_map, f, ensure_ascii=False, indent=2)

        # 4) 보기 쉬운 통합 구조
        flattened = {
            "meta": xml_json_map.get("META-INF/manifest.xml", {}),
            "settings": xml_json_map.get("Settings.xml", {}),
            "docInfo": xml_json_map.get("DocInfo.xml", {}),
            "fonts": xml_json_map.get("Fonts.xml", {}),
            "styles": xml_json_map.get("Styles.xml", {}),
            "masterPages": xml_json_map.get("MasterPages.xml", {}),
            "sections": []
        }

        section_names = sorted(
            [n for n in xml_json_map.keys() if n.startswith("Contents/section")],
            key=section_index
        )
        for sec_name in section_names:
            flattened["sections"].append({
                "name": sec_name,
                "content": xml_json_map[sec_name]
            })

        # 5) 저장
        flat_path = os.path.join(out_dir, "flattened_document.json")
        index_path = os.path.join(out_dir, "index.json")
        
        with open(flat_path, "w", encoding="utf-8") as f:
            json.dump(flattened, f, ensure_ascii=False, indent=2)
            
        index = {
            "sections": [s["name"] for s in flattened["sections"]],
            "images_count": len(images),
            "images": images,
        }
        
        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)

        print(f"[HWPX 변환 완료]")
        print(f"   - 통합 JSON: {flat_path}")
        print(f"   - 원본 XML: {merged_path}")
        print(f"   - 이미지: {bin_out}")
        
        # 전체 데이터 반환 (merged + flattened)
        return {
            'flattened': flattened,
            'merged': xml_json_map
        }


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("사용법: python hwpx_to_json.py <입력.hwpx> <출력디렉토리>")
        sys.exit(1)
    convert_hwpx_to_json(sys.argv[1], sys.argv[2])
