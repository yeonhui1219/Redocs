"""
규칙 집계/통계/합의 산출 모듈 (D~E 단계)
- 지원도(support), 빈도(weight) 계산
- 합의 규칙 산출
"""
import json
from typing import Dict, Any, List, Optional, Tuple
from collections import Counter, defaultdict
from pathlib import Path


class RulesAggregator:
    """규칙 집계 및 합의 산출 클래스"""
    
    def __init__(self, strict_mode: bool = False):
        """
        Args:
            strict_mode: True면 엄격형(공문), False면 유연형(보고서/보도자료)
        """
        self.strict_mode = strict_mode
        self.support_threshold = 0.7 if strict_mode else 0.5
        self.docs_count = 0
        self.rules_by_doc = []
    
    def load_candidates(self, candidates_dir: str) -> List[Dict[str, Any]]:
        """
        candidates_*.json 파일들을 로드
        """
        candidates_path = Path(candidates_dir)
        if not candidates_path.exists():
            raise ValueError(f"Candidates 디렉토리가 존재하지 않습니다: {candidates_dir}")
        
        candidate_files = sorted(candidates_path.glob("candidates_*.json"))
        if not candidate_files:
            raise ValueError(f"Candidates 파일을 찾을 수 없습니다: {candidates_dir}")
        
        rules_list = []
        for file_path in candidate_files:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    rule_dict = json.load(f)
                    rules_list.append(rule_dict)
                    self.rules_by_doc.append(rule_dict)
            except Exception as e:
                print(f"[경고] {file_path} 로드 실패: {e}")
        
        self.docs_count = len(rules_list)
        print(f"[집계] {self.docs_count}개 문서의 규칙 로드 완료")
        
        return rules_list
    
    def calculate_support(self, value: Any, all_values: List[Any]) -> float:
        """
        지원도 계산: 해당 값이 몇 개 문서에서 관측되었는가
        """
        count = sum(1 for v in all_values if v == value)
        return count / len(all_values) if all_values else 0.0
    
    def calculate_weight(self, value: Any, all_values: List[Any], doc_counts: Optional[List[int]] = None) -> float:
        """
        빈도 가중치 계산: 문서 내에서도 얼마나 많이 쓰였나
        doc_counts: 각 문서에서 해당 값이 몇 번 나타났는지 (선택사항)
        """
        if doc_counts:
            # 문서별 빈도 합계
            total_freq = sum(doc_counts)
            return total_freq / len(all_values) if all_values else 0.0
        else:
            # 단순 빈도
            count = sum(1 for v in all_values if v == value)
            return count / len(all_values) if all_values else 0.0
    
    def calculate_consensus_score(self, value: Any, all_values: List[Any], 
                                 doc_counts: Optional[List[int]] = None) -> float:
        """
        합의 스코어 = 지원도 × 빈도 가중
        """
        support = self.calculate_support(value, all_values)
        weight = self.calculate_weight(value, all_values, doc_counts)
        return support * weight
    
    def aggregate_font_distribution(self) -> List[Dict[str, Any]]:
        """
        폰트 분포 집계
        정규화 전후 구조 모두 지원
        """
        font_counts = Counter()
        
        for rule_dict in self.rules_by_doc:
            font_name = None
            
            # 정규화 후 구조: typography.body.name
            if 'typography' in rule_dict and isinstance(rule_dict['typography'], dict):
                body = rule_dict['typography'].get('body', {})
                if isinstance(body, dict):
                    font_name = body.get('name')
            
            # 정규화 전 구조: font.name (하위 호환성)
            if not font_name and 'font' in rule_dict and isinstance(rule_dict['font'], dict):
                font_name = rule_dict['font'].get('name')
            
            if font_name:
                font_counts[font_name] += 1
        
        total = sum(font_counts.values())
        if total == 0:
            return []
        
        distribution = []
        for font_name, count in font_counts.most_common():
            ratio = count / total
            distribution.append({
                'font': font_name,
                'ratio': round(ratio, 4),
                'support': count / self.docs_count
            })
        
        return distribution
    
    def aggregate_date_formats(self) -> Dict[str, Any]:
        """
        날짜 형식 집계 (primary + alternates)
        """
        date_formats = []
        date_tokens_by_group = defaultdict(list)
        
        for rule_dict in self.rules_by_doc:
            if 'format' in rule_dict and isinstance(rule_dict['format'], dict):
                date_info = rule_dict['format'].get('date', {})
                if date_info:
                    primary = date_info.get('primary', '')
                    tokens = date_info.get('tokens', [])
                    group = date_info.get('group', 'dot')
                    
                    if primary:
                        date_formats.append(primary)
                        date_tokens_by_group[group].extend(tokens)
        
        if not date_formats:
            return {
                'primary': 'YYYY. M. D.',
                'alternates': [],
                'support': 0.0,
                'consensus_score': 0.0
            }
        
        # 그룹별로 가장 많이 사용된 형식 선택
        group_scores = {}
        for group, tokens in date_tokens_by_group.items():
            token_counter = Counter(tokens)
            if token_counter:
                most_common_token, count = token_counter.most_common(1)[0]
                
                support = count / self.docs_count
                weight = count / len(tokens) if tokens else 0.0
                consensus_score = support * weight
                
                # alternates 추출 (상위 2개)
                alternates = []
                for token, alt_count in token_counter.most_common(3)[1:]:  # primary 제외
                    if token != most_common_token and alt_count >= 2:  # 최소 2개 문서에서 사용
                        alternates.append(token)
                
                group_scores[group] = {
                    'primary': most_common_token,
                    'alternates': alternates[:2],  # 최대 2개
                    'support': round(support, 3),
                    'weight': round(weight, 3),
                    'consensus_score': round(consensus_score, 3)
                }
        
        # 합의 스코어가 가장 높은 그룹 선택
        if group_scores:
            best_group = max(group_scores.items(), key=lambda x: x[1]['consensus_score'])
            return best_group[1]
        
        # 폴백
        primary_format = Counter(date_formats).most_common(1)[0][0]
        return {
            'primary': primary_format,
            'alternates': [],
            'support': 1.0,
            'consensus_score': 1.0
        }
    
    def aggregate_numbering_levels(self) -> Dict[str, Any]:
        """
        번호 체계 레벨별 스타일 집계 (levels + examples)
        """
        level_styles = defaultdict(Counter)
        level_examples = defaultdict(list)
        
        for rule_dict in self.rules_by_doc:
            if 'numbering' in rule_dict and isinstance(rule_dict['numbering'], dict):
                levels = rule_dict['numbering'].get('levels', {})
                examples = rule_dict['numbering'].get('examples', [])
                
                for level, style in levels.items():
                    level_styles[level][style] += 1
                    if examples:
                        level_examples[level].extend(examples[:3])  # 레벨당 최대 3개
        
        result_levels = {}
        result_examples = []
        
        for level, style_counter in level_styles.items():
            if style_counter:
                most_common_style, count = style_counter.most_common(1)[0]
                support = count / self.docs_count
                if support >= self.support_threshold:
                    result_levels[level] = most_common_style
                    # 해당 레벨의 예시 추가
                    if level in level_examples:
                        result_examples.extend(level_examples[level][:2])
        
        return {
            'levels': result_levels,
            'examples': list(set(result_examples))[:10]  # 중복 제거, 최대 10개
        }
    
    def generate_corpus_stats(self) -> Dict[str, Any]:
        """
        corpus_stats.json 생성 (지원도·빈도·합의 스코어 포함)
        """
        date_formats_result = self.aggregate_date_formats()
        numbering_result = self.aggregate_numbering_levels()
        font_distribution = self.aggregate_font_distribution()
        
        # 디버깅: 폰트 분포가 비어있으면 로그 출력
        if not font_distribution:
            print(f"   [경고] 폰트 분포가 비어있습니다. rules_by_doc 구조 확인:")
            for idx, rule_dict in enumerate(self.rules_by_doc[:3]):
                print(f"      문서 {idx+1}: typography={rule_dict.get('typography')}, font={rule_dict.get('font')}")
        
        stats = {
            'docs': self.docs_count,
            'font_distribution': font_distribution,
            'date_formats': date_formats_result,
            'numbering_levels': numbering_result.get('levels', {}),
            'numbering_examples': numbering_result.get('examples', []),
        }
        
        return stats
    
    def calculate_confidence(self, corpus_stats: Dict[str, Any]) -> float:
        """
        전체 규칙의 신뢰도 계산
        각 규칙의 합의 스코어 평균
        """
        scores = []
        
        # 날짜 형식 신뢰도
        date_formats = corpus_stats.get('date_formats', {})
        if isinstance(date_formats, dict):
            consensus_score = date_formats.get('consensus_score', 0.0)
            if consensus_score > 0:
                scores.append(consensus_score)
        
        # 폰트 분포 신뢰도
        font_dist = corpus_stats.get('font_distribution', [])
        if font_dist:
            # 가장 많이 사용된 폰트의 지원도 사용
            primary_font_support = font_dist[0].get('support', 0.0)
            scores.append(primary_font_support)
        
        # 번호 체계 신뢰도
        numbering_levels = corpus_stats.get('numbering_levels', {})
        if numbering_levels:
            scores.append(0.8)  # 기본값
        
        # 점수가 하나도 없으면 기본값 0.5 반환
        if not scores:
            return 0.5
        
        # 평균 계산 (최소 2개 이상의 점수가 있으면 더 신뢰할 수 있음)
        avg_score = sum(scores) / len(scores)
        
        # 폰트와 날짜 둘 다 있으면 가중 평균 (폰트 40%, 날짜 40%, 번호 20%)
        if len(scores) >= 2:
            if font_dist and date_formats:
                font_support = font_dist[0].get('support', 0.0)
                date_consensus = date_formats.get('consensus_score', 0.0)
                avg_score = (font_support * 0.4 + date_consensus * 0.4 + (0.8 if numbering_levels else 0.5) * 0.2)
        
        return round(avg_score, 2)
    
    def collect_evidence_samples(self) -> List[str]:
        """
        증거 샘플 수집 (문서에서 실제 사용된 예시)
        """
        evidence = []
        
        for rule_dict in self.rules_by_doc[:5]:  # 최대 5개 문서
            # 날짜 예시
            if 'format' in rule_dict and 'date' in rule_dict['format']:
                tokens = rule_dict['format']['date'].get('tokens', [])
                if tokens:
                    evidence.append(f"날짜: {tokens[0]}")
            
            # 번호 체계 예시
            if 'numbering' in rule_dict and 'examples' in rule_dict['numbering']:
                examples = rule_dict['numbering'].get('examples', [])
                if examples:
                    evidence.append(f"번호: {examples[0]}")
        
        return evidence[:10]  # 최대 10개
    
    def generate_company_rules(self, corpus_stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        company_rules.json 생성 (primary + alternates + confidence + evidence)
        """
        # 폰트 분포에서 가장 많이 사용된 폰트 선택
        font_dist = corpus_stats.get('font_distribution', [])
        primary_font = font_dist[0]['font'] if font_dist else '휴먼명조'
        
        # 날짜 형식 (primary + alternates)
        date_formats = corpus_stats.get('date_formats', {})
        if isinstance(date_formats, dict):
            primary_date_format = date_formats.get('primary', 'YYYY. M. D.')
            alternate_date_formats = date_formats.get('alternates', [])
        else:
            primary_date_format = 'YYYY. M. D.'
            alternate_date_formats = []
        
        # 번호 체계
        numbering_levels = corpus_stats.get('numbering_levels', {})
        numbering_examples = corpus_stats.get('numbering_examples', [])
        
        # 숫자 포맷 집계
        thousand_separator = ','
        percent_space = False
        for rule_dict in self.rules_by_doc:
            if 'format' in rule_dict and 'number' in rule_dict['format']:
                num_fmt = rule_dict['format']['number']
                thousand_separator = num_fmt.get('thousand_separator', ',')
                percent_space = num_fmt.get('percent', {}).get('space', False)
                break
        
        # 통화 포맷 집계
        currency_info = {'symbol': '원', 'position': 'suffix', 'space': False, 'examples': []}
        for rule_dict in self.rules_by_doc:
            if 'format' in rule_dict and 'currency' in rule_dict['format']:
                currency_info = rule_dict['format']['currency']
                break
        
        # 신뢰도 계산
        confidence = self.calculate_confidence(corpus_stats)
        
        # 증거 샘플 수집
        evidence_samples = self.collect_evidence_samples()
        
        company_rules = {
            'context': {
                'organization': 'ACME',  # 실제로는 입력에서 받아야 함
                'document_types': ['official', 'report', 'press'],
            },
            'typography': {
                'body': {
                    'name': primary_font,
                    'size': 11.0,
                    'line_spacing': 160,
                },
                'heading': {
                    'h1': {
                        'name': primary_font,
                        'size': 16.0,
                        'bold': True,
                    }
                }
            },
            'numbering': {
                'levels': numbering_levels,
                'examples': numbering_examples if numbering_examples else ['Ⅰ. 개요', '1. 배경', '가. 목적'],
            },
            'format': {
                'date': {
                    'primary': primary_date_format,
                    'alternates': alternate_date_formats,
                },
                'number': {
                    'thousand_separator': thousand_separator,
                    'percent': {'space': percent_space},
                },
                'currency': currency_info,
            },
            'writing': {
                'tone': '격식체',
                'ending': [],  # LLM 결과로 채워짐
            },
            'font_policy': {
                'mode': 'single_with_exceptions',
                'allowed_secondary_roles': ['heading', 'tables.header', 'caption'],
                'normalize_misc_to_body': True,
                'secondary_threshold_pct': 0.15,
            },
            'report': {
                'confidence': confidence,
                'evidence_samples': evidence_samples,
            }
        }
        
        return company_rules

