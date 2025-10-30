"""유효한 HWPX 템플릿을 복사하고 section0.xml만 교체하는 안전한 방식"""
import zipfile
import json
from pathlib import Path
import shutil


def merge_template_with_text(template_hwpx_path: str, text: str, output_path: str):
    """
    템플릿 HWPX를 복사하고 section0.xml만 새 텍스트로 교체
    
    Args:
        template_hwpx_path: 유효한 HWPX 템플릿 파일
        text: 새로 넣을 텍스트
        output_path: 출력 경로
    """
    # 텍스트를 문단으로 분리
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    
    if not paragraphs:
        return
    
    # 임시 디렉토리에서 작업
    import tempfile
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # 1. 템플릿 HWPX를 임시 디렉토리에 압축 해제
        with zipfile.ZipFile(template_hwpx_path, 'r') as template_zip:
            template_zip.extractall(temp_path)
        
        # 2. JSON에서 첫 번째 섹션의 hp:p 구조 가져오기
        with open('output/flattened_document.json', 'r', encoding='utf-8') as f:
            template_json = json.load(f)
        
        first_para_template = template_json['sections'][0]['content']['hs:sec']['hp:p'][0]
        
        # 3. 새로운 hp:p 리스트 생성
        new_hp_p_list = []
        
        # 첫 번째 문단 (secPr 포함)
        new_first_para = json.loads(json.dumps(first_para_template))
        # secPr은 유지하고 텍스트만 첫 번째 문단으로
        if 'hp:run' in new_first_para:
            # hp:secPr이 있는 run만 남기고 나머지 제거
            cleaned_runs = []
            for run in new_first_para['hp:run']:
                if 'hp:secPr' in run:
                    cleaned_runs.append(run)
            
            # 첫 번째 텍스트 추가
            cleaned_runs.append({
                '@charPrIDRef': '30',
                'hp:t': paragraphs[0] if paragraphs else ''
            })
            new_first_para['hp:run'] = cleaned_runs
        
        new_hp_p_list.append(new_first_para)
        
        # 나머지 문단들
        for i, para_text in enumerate(paragraphs[1:], 1):
            new_para = {
                '@id': str(i),
                '@paraPrIDRef': '0',
                '@styleIDRef': '0',
                '@pageBreak': '0',
                '@columnBreak': '0',
                '@merged': '0',
                'hp:run': [{
                    '@charPrIDRef': '30',
                    'hp:t': para_text
                }],
                'hp:linesegarray': {
                    'hp:lineseg': {
                        '@textpos': '0',
                        '@vertpos': '0',
                        '@vertsize': '6026',
                        '@textheight': '6026',
                        '@baseline': '5122',
                        '@spacing': '-600',
                        '@horzpos': '0',
                        '@horzsize': '48188',
                        '@flags': '393216'
                    }
                }
            }
            new_hp_p_list.append(new_para)
        
        # 4. section0.xml 생성 (hs:sec 전체 구조 유지)
        hs_sec_template = template_json['sections'][0]['content']['hs:sec']
        hs_sec_template['hp:p'] = new_hp_p_list
        
        # XML로 변환
        from converter.json_to_hwpx import dict_to_xml
        
        section_xml = dict_to_xml({'hs:sec': hs_sec_template}, 'hs:sec')
        
        # 5. section0.xml 저장
        with open(temp_path / 'Contents' / 'section0.xml', 'wb') as f:
            f.write('<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'.encode('utf-8'))
            f.write(section_xml.encode('utf-8'))
        
        # 6. 새 HWPX 파일 생성
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=0) as zf:
            # mimetype 먼저 (압축하지 않음)
            if (temp_path / 'mimetype').exists():
                zf.write(temp_path / 'mimetype', 'mimetype', compress_type=zipfile.ZIP_STORED)
            
            # 나머지 모든 파일
            for file in temp_path.rglob('*'):
                if file.is_file():
                    rel_path = file.relative_to(temp_path)
                    zf.write(file, rel_path)
        
        print(f"[템플릿 병합 완료] {output_path}")


