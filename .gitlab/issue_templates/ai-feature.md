/label ~AI ~feature 
/assign @rlawodb2405 @qkralswns924

## 🗂️ 실험 작업 카테고리
**수행하고자 하는 LLM 실험의 카테고리를 선택하세요.**

- [ ] 🎓 **모델 학습(Training)** - 사전학습, 지속학습, 전이학습
- [ ] 🔧 **파인튜닝(Fine-tuning)** - Full Fine-tuning, PEFT(LoRA, QLoRA, Adapter)
- [ ] ⚡ **추론 최적화(Inference)** - 양자화(4bit/8bit), 프루닝, 지식 증류
- [ ] 💬 **프롬프트 엔지니어링** - Zero-shot, Few-shot, Chain-of-Thought
- [ ] 📚 **RAG (Retrieval-Augmented Generation)** - 벡터 DB 연동, 임베딩 최적화
- [ ] 🔌 API화 및 서빙 - FastAPI 서버, 엔드포인트 설계, 스트리밍 응답
- [ ] 🎯 **모델 평가(Evaluation)** - Perplexity, BLEU, ROUGE, Human Eval
- [ ] 🔬 **하이퍼파라미터 튜닝** - Learning Rate, Batch Size, Epoch 최적화
- [ ] 📊 **벤치마크 테스트** - MMLU, HellaSwag, TruthfulQA, HumanEval
- [ ] 🛡️ **모델 안전성** - Alignment, RLHF, Constitutional AI
- [ ] 🚀 **배포 및 모니터링** - MLOps, LLMOps, A/B 테스트

***

## 📝 실험 개요
**수행하려는 실험에 대해 구체적으로 설명해주세요.**

```
예시:
- GPT-2 모델에 LoRA 적용하여 한국어 감성분석 태스크 파인튜닝
- LLaMA 3.1-8B 모델을 4bit 양자화하여 추론 속도 및 메모리 최적화
- RAG 파이프라인 구축: ChromaDB + OpenAI Embedding으로 기술문서 QA 시스템
- Few-shot Learning으로 법률 문서 분류 성능 개선 (0-shot vs 5-shot 비교)
- Instruction Tuning: Alpaca 데이터셋으로 한국어 명령어 따르기 학습
- Prompt Engineering 실험: CoT vs ToT vs ReAct 기법 성능 비교
```

***

## 💡 실험 동기 및 목적
**이 실험을 수행하는 이유와 달성하고자 하는 목표를 작성해주세요.**

```
예시:
- Full Fine-tuning 대비 GPU 메모리 95% 절감 (LoRA 활용)
- 추론 시간 70% 단축 (4bit 양자화 적용)
- 도메인 특화 QA 정확도 향상 (일반 LLM 65% → RAG 적용 후 85%)
- Few-shot Learning으로 라벨링 비용 90% 절감
- 한정된 컴퓨팅 자원(단일 GPU)에서 7B 모델 학습 가능성 검증
- Hallucination 감소 (RAG를 통한 사실 기반 응답 생성)
- 프롬프트 최적화로 API 토큰 사용량 30% 절감
- 다국어 모델의 한국어 성능 개선 (PEFT 기법 비교)
```

***

## 🔍 현재 상태 및 베이스라인
**실험 전 현재 시스템 상태와 베이스라인 성능을 작성해주세요.**

```
예시:
- 기존 모델: GPT-2-medium (355M 파라미터), Full Fine-tuning 필요
- 하드웨어 제약: RTX 3090 24GB (단일 GPU), VRAM 부족으로 대형 모델 학습 불가
- 베이스라인 성능: F1 Score 0.72, Accuracy 68%, Perplexity 15.2
- 추론 시간: 평균 2.3초/샘플 (배치사이즈 1)
- 메모리 사용량: 학습 시 22GB, 추론 시 8GB
- 데이터셋: 10K 샘플 (라벨링 완료), 100K 샘플 (미라벨링)
- 현재 문제점: 도메인 특화 지식 부족, Hallucination 빈번 발생
```

***

## 🎯 선택한 기법 및 이론적 배경

### 주요 기법 설명

**LoRA (Low-Rank Adaptation)**[1][2][3]
- **핵심 원리**: 사전학습된 가중치 행렬을 고정하고, 저랭크 분해 행렬(A, B)만 학습하여 파라미터 효율성 극대화[1]
- **수식**: `W' = W + BA` (여기서 B∈ℝ^(d×r), A∈ℝ^(r×k), r<<min(d,k))
- **장점**: 학습 파라미터 1% 미만으로 Full Fine-tuning의 95% 성능 달성[4]
- **적용 사례**: Transformer의 Query, Value 행렬에 적용 시 최적 성능

**RAG (Retrieval-Augmented Generation)**[5][6]
- **핵심 원리**: 외부 지식 베이스에서 관련 문서를 검색 후, 이를 컨텍스트로 LLM에 제공하여 응답 생성[5]
- **파이프라인**: 문서 임베딩 → 벡터 DB 저장 → 쿼리 임베딩 → 유사도 검색 → 프롬프트 증강 → LLM 생성[6]
- **장점**: 모델 재학습 없이 최신 정보 반영, Hallucination 감소, 사실 기반 응답[5]
- **구성요소**: Embedding Model (e.g., OpenAI Ada-002), Vector DB (Chroma/FAISS), Retriever

**Few-Shot Prompting**[7][8]
- **핵심 원리**: 프롬프트 내에 2-5개의 입출력 예시를 포함하여 모델이 패턴을 학습하도록 유도[7]
- **In-Context Learning**: 모델 파라미터 업데이트 없이 예시만으로 태스크 적응[7]
- **구조**: `[Task Description] + [Example 1] + [Example 2] + ... + [Query]`
- **효과**: Fine-tuning 불가능한 상황에서 Zero-shot 대비 20-40% 성능 향상[8]

**양자화 (Quantization)**[9][10]
- **핵심 원리**: 모델 가중치와 활성화 값을 FP16/FP32에서 INT4/INT8로 변환하여 메모리 사용량 감소[9]
- **4bit 양자화**: 메모리 75% 절감, 추론 속도 최대 2-3배 향상 (하드웨어 지원 시)[10]
- **기법**: GPTQ, bitsandbytes, AWQ, QLoRA (4bit 양자화 + LoRA)
- **트레이드오프**: 3-4bit 양자화 시 1-3% 성능 저하 가능[10]

***

## ✅ 실험 작업 계획
**실험 수행을 위한 단계별 작업 체크리스트 (우선순위순)**

- [ ] 문헌 조사 및 관련 논문 리뷰 (arXiv, Hugging Face Papers)
- [ ] 실험 환경 구축 (Python 3.10+, PyTorch 2.0+, CUDA 설정)
- [ ] 데이터셋 수집 및 전처리 (토큰화, 정규화, 분할)
- [ ] 베이스라인 모델 선정 및 성능 측정
- [ ] 실험 설계서 작성 (가설, 변수, 평가지표 정의)
- [ ] 하이퍼파라미터 설정 (Learning Rate, Batch Size, Epochs)
- [ ] 모델 학습/파인튜닝 코드 구현
- [ ] 학습 실행 및 중간 체크포인트 저장
- [ ] WandB/TensorBoard를 통한 학습 모니터링
- [ ] 검증 세트에서 조기 종료(Early Stopping) 적용
- [ ] 테스트 세트 평가 (정량적 지표 측정)
- [ ] 정성적 평가 (샘플 출력 분석, Human Eval)
- [ ] 추론 속도 및 메모리 프로파일링
- [ ] 베이스라인 대비 성능 비교 분석
- [ ] Ablation Study (기법별 기여도 분석)
- [ ] 실패 케이스 분석 (Error Analysis)
- [ ] 결과 시각화 (Loss Curve, Confusion Matrix, t-SNE)
- [ ] 실험 보고서 작성 (방법론, 결과, 논의)
- [ ] 재현 가능성 확보 (코드, 설정, 시드 고정)
- [ ] 모델 및 체크포인트 아카이빙 (Hugging Face Hub 업로드)

***

## 📚 기술 스택 및 라이브러리

```python
# 코어 프레임워크
- Python 3.10+
- PyTorch 2.0+ / TensorFlow 2.x
- CUDA 12.1 / cuDNN 8.9

# LLM 관련
- transformers (Hugging Face) 4.35+
- peft (LoRA, QLoRA, Adapter)
- bitsandbytes (양자화)
- vllm / text-generation-inference (추론 가속)
- trl (Transformer Reinforcement Learning)

# RAG 관련
- langchain / llama-index
- chromadb / faiss-gpu / pinecone
- sentence-transformers (임베딩)
- openai / cohere (API)

# 데이터 처리
- datasets (Hugging Face)
- pandas / numpy
- tiktoken (토큰화)
- sentencepiece / tokenizers

# 실험 추적 및 평가
- wandb (Weights & Biases)
- tensorboard
- mlflow
- evaluate (Hugging Face)

# 평가 메트릭
- rouge-score
- sacrebleu
- bert-score
- torchmetrics

# 유틸리티
- accelerate (멀티 GPU 학습)
- deepspeed / fsdp (분산 학습)
- jupyter / jupyterlab
- pytest (테스트)
```

***

## 🧪 평가 계획 및 메트릭

### 정량적 평가 (Automatic Metrics)

- [ ] **Perplexity** - 언어 모델의 예측 불확실성 측정 (낮을수록 좋음)
- [ ] **BLEU Score** - 기계번역/생성 텍스트와 참조 텍스트 간 n-gram 일치도 (0-100)
- [ ] **ROUGE-L** - 요약/생성 태스크에서 최장 공통 부분수열 기반 평가
- [ ] **BERTScore** - 의미적 유사도 측정 (임베딩 기반)
- [ ] **Exact Match / F1 Score** - QA 태스크 정확도 측정
- [ ] **Accuracy / Precision / Recall** - 분류 태스크 성능
- [ ] **Inference Latency** - 샘플당 추론 시간 (ms/token)
- [ ] **Memory Usage** - GPU VRAM 사용량 (Peak Memory)
- [ ] **Throughput** - 초당 처리 토큰 수 (tokens/sec)

### 정성적 평가 (Human-Aligned Metrics)

- [ ] **Factuality** - 생성된 응답의 사실 정확성
- [ ] **Faithfulness** - RAG에서 검색된 문서와의 일관성
- [ ] **Toxicity** - 유해 콘텐츠 포함 여부
- [ ] **Hallucination Rate** - 사실과 다른 정보 생성 비율
- [ ] **Helpfulness** - 사용자 의도 충족도
- [ ] **Human Evaluation** - 전문가 평가 (5점 척도)

### 벤치마크 테스트

- [ ] **MMLU** (Massive Multitask Language Understanding) - 일반 지식 평가
- [ ] **HellaSwag** - 상식 추론
- [ ] **TruthfulQA** - 진실성 평가
- [ ] **HumanEval** - 코드 생성 능력 (Pass@K)
- [ ] **KLUE** - 한국어 언어 이해 벤치마크

***

## 🔬 실험 설계

### 실험 그룹 설정

| 실험 ID | 모델 | 기법 | 하이퍼파라미터 | 목적 |
|---------|------|------|----------------|------|
| EXP-001 | LLaMA-7B | Baseline | - | 성능 기준점 |
| EXP-002 | LLaMA-7B | LoRA (r=8) | lr=3e-4, epoch=3 | 파라미터 효율성 검증 |
| EXP-003 | LLaMA-7B | LoRA (r=16) | lr=3e-4, epoch=3 | Rank 크기 영향 분석 |
| EXP-004 | LLaMA-7B | QLoRA (4bit) | lr=2e-4, epoch=5 | 메모리 최적화 |
| EXP-005 | LLaMA-7B + RAG | ChromaDB | top_k=5 | 사실 정확도 개선 |

### 통제 변수
- 동일 데이터셋 (Train/Val/Test = 80/10/10)
- 동일 시드 고정 (seed=42)
- 동일 하드웨어 환경 (A100 40GB x 1)
- 동일 평가 메트릭

***

## 📈 예상 결과 및 성능 비교

### 성능 비교 (예시)

| 기법 | F1 Score | Perplexity | 학습시간 | 메모리 | 추론속도 |
|------|----------|------------|----------|--------|----------|
| Baseline (Full FT) | 0.82 | 12.3 | 8시간 | 40GB | 150ms |
| LoRA (r=8) | 0.80 | 13.1 | 3시간 | 18GB | 145ms |
| QLoRA (4bit) | 0.78 | 14.2 | 4시간 | 9GB | 180ms |
| RAG (No FT) | 0.75 | - | - | 12GB | 320ms |
| LoRA + RAG | 0.86 | 11.8 | 3.5시간 | 20GB | 340ms |

### 핵심 발견 (예시)
- LoRA는 학습 파라미터 0.3%로 Full Fine-tuning 대비 97% 성능 달성[4]
- QLoRA는 메모리 77% 절감하면서 5% 성능 저하 (실용적 트레이드오프)
- RAG 적용 시 Hallucination 60% 감소, 사실 정확도 25% 향상
- Few-shot (5-shot)은 Zero-shot 대비 F1 Score 18%p 향상

***

## 📊 영향 범위
**이 실험이 영향을 미치거나 적용 가능한 영역 (복수 선택 가능)**

- [ ] 🎯 **도메인 특화 모델** (의료, 법률, 금융)
- [ ] 💬 **대화형 AI** (챗봇, 가상 비서)
- [ ] 📝 **텍스트 생성** (요약, 번역, 작문)
- [ ] 🔍 **정보 검색** (QA, 문서 검색)
- [ ] 💻 **코드 생성** (GitHub Copilot 스타일)
- [ ] 🌐 **다국어 처리** (Cross-lingual Transfer)
- [ ] ⚡ **엣지 디바이스 배포** (모바일, IoT)
- [ ] 🔐 **기업용 프라이빗 LLM** (보안, 컴플라이언스)
- [ ] 📊 **데이터 분석** (자동 리포트 생성)

***

## 💾 데이터셋 정보

```
# 데이터셋 명세
- 이름: Korean Sentiment Analysis Dataset
- 크기: 50,000 샘플 (Train: 40K, Val: 5K, Test: 5K)
- 형식: JSON ({"text": "...", "label": 0/1/2})
- 라벨: 부정(0), 중립(1), 긍정(2)
- 출처: AI Hub / 자체 수집
- 라이센스: CC BY-SA 4.0

# 전처리
- 토큰화: SentencePiece (vocab_size=32,000)
- 최대 시퀀스 길이: 512 tokens
- 데이터 증강: Back-translation (영어 경유)
- 불균형 처리: Weighted Sampling (1:1:1)

# 벡터 DB (RAG용)
- 문서 수: 10,000개
- 임베딩 모델: sentence-transformers/paraphrase-multilingual-mpnet-base-v2
- 벡터 차원: 768
- 저장소: ChromaDB (persistent storage)
```

***

## 🔗 참고 자료 및 이론 링크

### 핵심 논문
- LoRA: [Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685)
- RAG: [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401)
- Few-Shot Learning: [Language Models are Few-Shot Learners (GPT-3)](https://arxiv.org/abs/2005.14165)
- Quantization: [LLM.int8(): 8-bit Matrix Multiplication](https://arxiv.org/abs/2208.07339)

### 공식 문서 및 튜토리얼
- Hugging Face PEFT: https://huggingface.co/docs/peft[14]
- LangChain RAG Guide: https://python.langchain.com/docs/tutorials/rag/[15]
- Few-Shot Prompting Guide: https://www.promptingguide.ai/techniques/fewshot[16]
- bitsandbytes Quantization: https://huggingface.co/blog/4bit-transformers-bitsandbytes[17]

### 벤치마크 리더보드
- Open LLM Leaderboard: https://huggingface.co/spaces/HuggingFaceH4/open_llm_leaderboard
- LMSYS Chatbot Arena: https://chat.lmsys.org/?leaderboard

***

## 💬 추가 논의 사항

**실험 중 고려할 이슈**
- **재현성**: Random seed 고정, 환경 명세(requirements.txt), 실험 로그 저장
- **윤리적 고려**: 편향성 평가, 프라이버시 보호(PII 제거), 라이센스 준수
- **비용 분석**: GPU 시간 비용, API 호출 비용 (RAG용 임베딩)
- **확장성**: 더 큰 모델(13B, 70B)로 확장 가능성 검토
- **배포 전략**: ONNX 변환, TensorRT 최적화, 서빙 프레임워크 선택

**첨부 자료**
- [ ] 실험 설계 다이어그램 (Mermaid/Draw.io)
- [ ] 학습 곡선 그래프 (Loss/Accuracy over Epochs)
- [ ] Confusion Matrix (분류 태스크)
- [ ] 샘플 출력 비교표 (Baseline vs 개선 모델)
- [ ] 프로파일링 결과 (cProfile, torch.profiler)

***

## 🔗 관련 이슈 및 참고 프로젝트

```
# GitHub Issues
/relate #1234 (LoRA 학습 OOM 에러 해결)
/copy_metadata #5678 (RAG 파이프라인 구축 사례)

# 참고 프로젝트
- Alpaca-LoRA: https://github.com/tloen/alpaca-lora
- LangChain: https://github.com/langchain-ai/langchain
- vLLM: https://github.com/vllm-project/vllm
- Axolotl (Fine-tuning Framework): https://github.com/OpenAccess-AI-Collective/axolotl
```

***

## 📋 실험 체크리스트 요약

**실험 전**
- [x] 문헌 조사 완료
- [x] 데이터셋 준비 완료
- [x] 실험 환경 구축 완료
- [ ] 베이스라인 성능 측정 완료

**실험 중**
- [ ] 학습 모니터링 (WandB/TensorBoard)
- [ ] 중간 체크포인트 저장
- [ ] 메모리/속도 프로파일링
- [ ] 실험 로그 기록

**실험 후**
- [ ] 정량적 평가 완료
- [ ] 정성적 평가 완료
- [ ] 결과 시각화 완료
- [ ] 실험 보고서 작성
- [ ] 코드 및 모델 아카이빙

***
