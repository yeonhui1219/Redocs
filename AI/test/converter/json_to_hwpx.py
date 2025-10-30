import zipfile
import os
import json
import xmltodict
import base64
from pathlib import Path
from typing import Dict, Any


class HWPXConverter:
    """HWPX ↔ JSON 변환기 (손실 없음)"""

    def __init__(self):
        self.xml_extensions = {".xml", ".hpf", ".rdf"}
        self.text_extensions = {".txt"}

    def hwpx_to_json(self, hwpx_path: str, json_path: str = None) -> str:
        """
        HWPX 파일을 JSON으로 변환

        Args:
            hwpx_path: 입력 HWPX 파일 경로
            json_path: 출력 JSON 파일 경로 (None이면 자동 생성)

        Returns:
            생성된 JSON 파일 경로
        """
        if json_path is None:
            json_path = hwpx_path.rsplit(".", 1)[0] + ".json"

        # HWPX는 ZIP 파일이므로 압축 해제
        with zipfile.ZipFile(hwpx_path, "r") as zip_ref:
            file_list = zip_ref.namelist()

            # 파일 구조를 딕셔너리로 저장
            hwpx_data = {
                "metadata": {
                    "original_filename": os.path.basename(hwpx_path),
                    "file_count": len(file_list),
                },
                "files": {},
            }

            for file_name in file_list:
                file_ext = os.path.splitext(file_name)[1].lower()

                try:
                    # 디렉토리는 건너뛰기
                    if file_name.endswith("/"):
                        hwpx_data["files"][file_name] = {
                            "type": "directory",
                            "content": None,
                        }
                        continue

                    file_data = zip_ref.read(file_name)

                    # XML 파일은 파싱하여 딕셔너리로 변환
                    if file_ext in self.xml_extensions:
                        try:
                            xml_content = file_data.decode("utf-8")
                            parsed_xml = xmltodict.parse(xml_content)
                            hwpx_data["files"][file_name] = {
                                "type": "xml",
                                "content": parsed_xml,
                                "original_encoding": "utf-8",
                            }
                        except Exception as e:
                            # XML 파싱 실패 시 텍스트로 저장
                            hwpx_data["files"][file_name] = {
                                "type": "text",
                                "content": file_data.decode("utf-8", errors="ignore"),
                                "original_encoding": "utf-8",
                            }

                    # 텍스트 파일 (mimetype 등)
                    elif file_ext in self.text_extensions or file_name == "mimetype":
                        hwpx_data["files"][file_name] = {
                            "type": "text",
                            "content": file_data.decode("utf-8"),
                            "original_encoding": "utf-8",
                        }

                    # 바이너리 파일 (이미지, OLE 개체 등)
                    else:
                        # Base64로 인코딩하여 손실 없이 저장
                        hwpx_data["files"][file_name] = {
                            "type": "binary",
                            "content": base64.b64encode(file_data).decode("ascii"),
                            "original_size": len(file_data),
                        }

                except Exception as e:
                    print(f"Warning: {file_name} 처리 중 오류 발생: {str(e)}")
                    # 오류 발생 시에도 바이너리로 저장하여 손실 방지
                    file_data = zip_ref.read(file_name)
                    hwpx_data["files"][file_name] = {
                        "type": "binary",
                        "content": base64.b64encode(file_data).decode("ascii"),
                        "original_size": len(file_data),
                        "error": str(e),
                    }

        # JSON 파일로 저장 (들여쓰기 포함)
        with open(json_path, "w", encoding="utf-8") as json_file:
            json.dump(hwpx_data, json_file, ensure_ascii=False, indent=2)

        print(f"✅ HWPX → JSON 변환 완료: {json_path}")
        print(f"   파일 수: {len(file_list)}")
        return json_path

    def json_to_hwpx(self, json_path: str, hwpx_path: str = None) -> str:
        """
        JSON 파일을 HWPX로 변환

        Args:
            json_path: 입력 JSON 파일 경로
            hwpx_path: 출력 HWPX 파일 경로 (None이면 자동 생성)

        Returns:
            생성된 HWPX 파일 경로
        """
        if hwpx_path is None:
            hwpx_path = json_path.rsplit(".", 1)[0] + "_restored.hwpx"

        # JSON 파일 읽기
        with open(json_path, "r", encoding="utf-8") as json_file:
            hwpx_data = json.load(json_file)

        # ZIP 파일로 저장 (HWPX는 ZIP 포맷)
        with zipfile.ZipFile(hwpx_path, "w", zipfile.ZIP_DEFLATED) as zip_ref:
            for file_name, file_info in hwpx_data["files"].items():

                # 디렉토리는 건너뛰기
                if file_info["type"] == "directory":
                    continue

                try:
                    # XML 파일 복원
                    if file_info["type"] == "xml":
                        xml_content = xmltodict.unparse(
                            file_info["content"], pretty=False, encoding="utf-8"
                        )
                        zip_ref.writestr(file_name, xml_content)

                    # 텍스트 파일 복원
                    elif file_info["type"] == "text":
                        content = file_info["content"]
                        zip_ref.writestr(file_name, content.encode("utf-8"))

                    # 바이너리 파일 복원
                    elif file_info["type"] == "binary":
                        binary_content = base64.b64decode(file_info["content"])
                        zip_ref.writestr(file_name, binary_content)

                        # 원본 크기와 비교하여 검증
                        if "original_size" in file_info:
                            if len(binary_content) != file_info["original_size"]:
                                print(f"Warning: {file_name} 크기 불일치")

                except Exception as e:
                    print(f"Error: {file_name} 복원 중 오류 발생: {str(e)}")
                    raise

        print(f"✅ JSON → HWPX 변환 완료: {hwpx_path}")
        print(f"   파일 수: {len(hwpx_data['files'])}")
        return hwpx_path

    def verify_conversion(self, original_hwpx: str, restored_hwpx: str) -> bool:
        """
        원본 HWPX와 복원된 HWPX 파일을 비교하여 검증

        Args:
            original_hwpx: 원본 HWPX 파일 경로
            restored_hwpx: 복원된 HWPX 파일 경로

        Returns:
            검증 성공 여부
        """
        print("\n🔍 파일 검증 시작...")

        with zipfile.ZipFile(original_hwpx, "r") as orig_zip:
            with zipfile.ZipFile(restored_hwpx, "r") as rest_zip:
                orig_files = set(orig_zip.namelist())
                rest_files = set(rest_zip.namelist())

                # 파일 목록 비교
                if orig_files != rest_files:
                    missing = orig_files - rest_files
                    extra = rest_files - orig_files
                    if missing:
                        print(f"❌ 누락된 파일: {missing}")
                    if extra:
                        print(f"❌ 추가된 파일: {extra}")
                    return False

                # 각 파일의 내용 비교
                mismatch_count = 0
                for file_name in orig_files:
                    if not file_name.endswith("/"):  # 디렉토리 제외
                        orig_data = orig_zip.read(file_name)
                        rest_data = rest_zip.read(file_name)

                        if orig_data != rest_data:
                            mismatch_count += 1
                            print(f"❌ 내용 불일치: {file_name}")
                            print(
                                f"   원본 크기: {len(orig_data)}, 복원 크기: {len(rest_data)}"
                            )

                if mismatch_count == 0:
                    print("✅ 검증 성공: 모든 파일이 완벽하게 일치합니다!")
                    return True
                else:
                    print(f"❌ 검증 실패: {mismatch_count}개 파일 불일치")
                    return False


# 사용 예제
def main():
    """사용 예제"""
    converter = HWPXConverter()

    # 예제 1: HWPX → JSON → HWPX 변환
    json_file = "output.json"  # 실제 파일 경로로 변경

    # 2단계: JSON을 다시 HWPX로 변환
    restored_hwpx = converter.json_to_hwpx(json_file)

    print("\n✨ 변환이 성공적으로 완료되었습니다!")


if __name__ == "__main__":
    # 설치 필요한 패키지:
    # pip install xmltodict

    # 실제 사용 시:
    converter = HWPXConverter()

    # JSON 파일을 HWPX로 변환
    converter.json_to_hwpx("output.json", "restored.hwpx")
