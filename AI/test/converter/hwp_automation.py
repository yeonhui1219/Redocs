"""한글 Automation API를 사용한 HWPX 파일 생성"""
import win32com.client
import json
import re
from pathlib import Path
from typing import Dict, Any


def create_hwpx_with_automation(json_data: Dict[str, Any], output_path: str, rules: Dict[str, Any] = None):
    """
    JSON 데이터를 한글 Automation API로 HWPX 파일 생성
    
    Args:
        json_data: 변환할 JSON 데이터
        output_path: 출력 HWPX 파일 경로
        rules: 규칙 데이터 (폰트, 여백 등)
    """
    try:
        # 한글 오브젝트 생성
        hwp = win32com.client.gencache.EnsureDispatch("HWPFrame.HwpObject")
        
        # 보안 모듈 등록
        try:
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModuleExample")
        except:
            pass  # 보안 모듈이 없어도 계속 진행
        
        # 새 문서 생성
        hwp.XHwpDocuments.Add()
        
        # 규칙에서 여백 설정 적용
        if rules and 'layout' in rules:
            layout = rules['layout']
            if layout:
                # 여백 설정 (mm 단위)
                margin_top = layout.get('margin_top', 15) * 100  # 0.01mm 단위
                margin_bottom = layout.get('margin_bottom', 15) * 100
                margin_left = layout.get('margin_left', 20) * 100
                margin_right = layout.get('margin_right', 20) * 100
                
                # 여백 설정
                hwp.HAction.GetDefault("PageSetup", hwp.HParameterSet.HPageSetup.HSet)
                hwp.HParameterSet.HPageSetup.MarginLeft = margin_left
                hwp.HParameterSet.HPageSetup.MarginRight = margin_right
                hwp.HParameterSet.HPageSetup.MarginTop = margin_top
                hwp.HParameterSet.HPageSetup.MarginBottom = margin_bottom
                hwp.HAction.Execute("PageSetup", hwp.HParameterSet.HPageSetup.HSet)
        
        # 섹션에서 텍스트 추출
        sections = json_data.get('sections', [])
        if sections:
            first_section = sections[0]
            content = first_section.get('content', {})
            hs_sec = content.get('hs:sec', {})
            hp_p_list = hs_sec.get('hp:p', [])
            
            # 각 문단 처리
            for para in hp_p_list:
                if not isinstance(para, dict):
                    continue
                
                # hp:run에서 텍스트 추출
                hp_run_list = para.get('hp:run', [])
                for run in hp_run_list:
                    if isinstance(run, dict):
                        # hp:t 텍스트 추출
                        text = run.get('hp:t', '')
                        if text:
                            # 제목 판단 (paraPrIDRef로)
                            para_pr_id_ref = para.get('@paraPrIDRef', '0')
                            
                            # 제목 스타일 적용
                            if para_pr_id_ref == '1':
                                # 제목 1
                                hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                                hwp.HParameterSet.HStyleApply.StyleName = "제목 1"
                                hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                            elif para_pr_id_ref == '2':
                                # 제목 2
                                hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                                hwp.HParameterSet.HStyleApply.StyleName = "제목 2"
                                hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                            elif para_pr_id_ref == '3':
                                # 제목 3
                                hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                                hwp.HParameterSet.HStyleApply.StyleName = "제목 3"
                                hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                            
                            # 텍스트 삽입
                            hwp.HAction.GetDefault("InsertText", hwp.HParameterSet.HInsertText.HSet)
                            hwp.HParameterSet.HInsertText.Text = text
                            hwp.HAction.Execute("InsertText", hwp.HParameterSet.HInsertText.HSet)
                            
                            # 본문 스타일로 되돌림
                            if para_pr_id_ref in ['1', '2', '3']:
                                hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                                hwp.HParameterSet.HStyleApply.StyleName = "본문"
                                hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                            
                            # 줄바꿈 추가
                            hwp.HAction.GetDefault("InsertBreak", hwp.HParameterSet.HInsertBreak.HSet)
                            hwp.HParameterSet.HInsertBreak.Style = 0  # 구분값(줄바꿈)
                            hwp.HAction.Execute("InsertBreak", hwp.HParameterSet.HInsertBreak.HSet)
        
        # HWPX 파일로 저장
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        
        hwp.SaveAs(str(output), "HWPX")
        
        # 종료
        hwp.Quit()
        
        print(f"✅ 한글 문서가 성공적으로 저장되었습니다: {output_path}")
        
    except Exception as e:
        print(f"❌ 한글 Automation API 오류: {e}")
        try:
            hwp.Quit()
        except:
            pass
        raise


def create_hwpx_from_text(text: str, output_path: str, rules: Dict[str, Any] = None):
    """
    텍스트를 한글 Automation API로 HWPX 파일 생성
    
    Args:
        text: 입력 텍스트
        output_path: 출력 HWPX 파일 경로
        rules: 규칙 데이터
    """
    try:
        # 한글 오브젝트 생성
        hwp = win32com.client.gencache.EnsureDispatch("HWPFrame.HwpObject")
        
        # 보안 모듈 등록
        try:
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModuleExample")
        except:
            pass
        
        # 새 문서 생성
        hwp.XHwpDocuments.Add()
        
        # 규칙에서 여백 설정
        if rules and 'layout' in rules:
            layout = rules['layout']
            if layout:
                margin_top = layout.get('margin_top', 15) * 100
                margin_bottom = layout.get('margin_bottom', 15) * 100
                margin_left = layout.get('margin_left', 20) * 100
                margin_right = layout.get('margin_right', 20) * 100
                
                hwp.HAction.GetDefault("PageSetup", hwp.HParameterSet.HPageSetup.HSet)
                hwp.HParameterSet.HPageSetup.MarginLeft = margin_left
                hwp.HParameterSet.HPageSetup.MarginRight = margin_right
                hwp.HParameterSet.HPageSetup.MarginTop = margin_top
                hwp.HParameterSet.HPageSetup.MarginBottom = margin_bottom
                hwp.HAction.Execute("PageSetup", hwp.HParameterSet.HPageSetup.HSet)
        
        # 텍스트를 줄 단위로 처리
        lines = text.split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # 제목 판단
            is_heading = line.startswith('# ') or re.match(r'^\d+\.\s', line)
            
            if is_heading:
                # 제목 스타일 적용
                if line.startswith('# '):
                    hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                    hwp.HParameterSet.HStyleApply.StyleName = "제목 1"
                    hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                elif re.match(r'^\d+\.\s', line):
                    hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                    hwp.HParameterSet.HStyleApply.StyleName = "제목 2"
                    hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
            
            # 텍스트 삽입
            clean_line = line.lstrip('# ').strip()
            hwp.HAction.GetDefault("InsertText", hwp.HParameterSet.HInsertText.HSet)
            hwp.HParameterSet.HInsertText.Text = clean_line
            hwp.HAction.Execute("InsertText", hwp.HParameterSet.HInsertText.HSet)
            
            # 본문 스타일로 되돌림
            if is_heading:
                hwp.HAction.GetDefault("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
                hwp.HParameterSet.HStyleApply.StyleName = "본문"
                hwp.HAction.Execute("StyleApply", hwp.HParameterSet.HStyleApply.HSet)
            
            # 줄바꿈
            hwp.HAction.GetDefault("InsertBreak", hwp.HParameterSet.HInsertBreak.HSet)
            hwp.HParameterSet.HInsertBreak.Style = 0
            hwp.HAction.Execute("InsertBreak", hwp.HParameterSet.HInsertBreak.HSet)
        
        # HWPX 파일로 저장
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        
        hwp.SaveAs(str(output), "HWPX")
        
        # 종료
        hwp.Quit()
        
        print(f"✅ 한글 문서가 성공적으로 저장되었습니다: {output_path}")
        
    except Exception as e:
        print(f"❌ 한글 Automation API 오류: {e}")
        try:
            hwp.Quit()
        except:
            pass
        raise

