/label ~AI ~bug 
/assign @rlawodb2405 @qkralswns924

## 🗂️ 버그 카테고리
**발생한 버그의 카테고리를 선택하세요.**

- [ ] 🎓 **모델 학습(Training)** - 학습 실패, 수렴 문제, 그래디언트 소실/폭발
- [ ] ⚡ **추론/예측(Inference)** - 잘못된 출력, 응답 생성 실패, 타임아웃
- [ ] 💾 **데이터 파이프라인** - 데이터 로딩 오류, 전처리 버그, 토큰화 문제
- [ ] 📊 **평가/메트릭** - 잘못된 점수 계산, 평가 지표 오류
- [ ] 🔌 **API/서빙** - 엔드포인트 오류, 응답 형식 불일치, 연결 실패
- [ ] 🧠 **모델 동작** - Hallucination, 편향된 출력, 부적절한 응답
- [ ] 💻 **리소스/메모리** - OOM(Out of Memory), GPU 오류, 메모리 누수
- [ ] 🔧 **하이퍼파라미터** - 학습률 문제, 배치 사이즈 관련 오류
- [ ] 📚 **RAG/임베딩** - 검색 실패, 벡터 DB 오류, 임베딩 불일치
- [ ] 🔐 **보안/안전성** - Prompt Injection, 데이터 유출, 유해 콘텐츠 생성

## 📝 버그 요약
**버그를 한 문장으로 요약해주세요.**

```
예시:
- Few-shot 프롬프트 적용 시 특정 입력에 대해 빈 응답 반환
- 4bit 양자화 모델 추론 시 CUDA out of memory 오류
- API 스트리밍 응답 중 중간에 연결 끊김 (SSE 오류)
- 모델이 특정 질문에 대해 반복된 텍스트만 생성 (Repetition Penalty 적용해도 지속)
```

## 🔍 버그 상세 설명
**버그가 발생한 상황과 현상을 구체적으로 설명해주세요.**

```
예시:
GPT-2 모델을 한국어 감성분석 데이터셋으로 LoRA 파인튜닝 중,
3 epoch 시작 직후 Training Loss가 NaN으로 변경되며 학습이 중단됩니다.
Validation Loss는 2 epoch까지 정상적으로 감소하다가(15.3 → 12.1)
갑자기 inf로 증가했습니다. WandB 로그를 확인한 결과
그래디언트 노름(gradient norm)이 2.8 epoch에서 10^8 이상으로 폭발했습니다.

에러 메시지:
RuntimeError: Function 'AddmmBackward0' returned nan values in its 0th output.

학습 중단 시점: Step 2,340 / Epoch 2.8 / 전체 진행률 93%
```

## 🔄 재현 단계
**버그를 재현할 수 있는 단계를 순서대로 작성해주세요.**

1. 환경 설정: `pip install transformers==4.35.0 peft==0.7.0 torch==2.0.1`
2. 데이터셋 로드: `datasets.load_dataset("nsmc")`
3. 모델 초기화: `GPT2LMHeadModel.from_pretrained("skt/kogpt2-base-v2")`
4. LoRA 설정: `LoraConfig(r=16, lora_alpha=32, target_modules=["c_attn"])`
5. 학습 실행: `trainer.train()` with learning_rate=3e-4, batch_size=16
6. 2-3 epoch 사이에 Loss가 NaN으로 발산 확인

**재현 환경**:
- [ ] 로컬(vscode)
- [ ] RunPod
- [ ] google colab
- [ ] EC2 배포 환경
- [ ] 특정 조건에서만 (조건 명시: _______)

## 🎯 예상 동작 vs 실제 동작

### 예상 동작 (Expected Behavior)
```
- Training Loss가 15.3 → 12.1 → 9.5로 안정적으로 감소
- 5 epoch까지 학습이 완료되어 최종 모델 체크포인트 생성
- Validation Accuracy가 70% 이상 달성
```

### 실제 동작 (Actual Behavior)
```
- Training Loss가 15.3 → 12.1 → NaN으로 발산
- 2.8 epoch에서 학습이 강제 종료됨
- RuntimeError 발생으로 체크포인트 저장 실패
- 그래디언트 폭발로 모델 파라미터가 손상됨
```

## 💻 환경 정보

### 모델 및 라이브러리
```python
# 모델
- 모델명: skt/kogpt2-base-v2
- 모델 크기: 125M parameters
- 파인튜닝 기법: LoRA (r=16, alpha=32)
- 학습 가능 파라미터: 0.84M (0.67%)

# Python 환경
- Python: 3.10.12
- PyTorch: 2.0.1+cu118
- Transformers: 4.35.0
- PEFT: 0.7.0
- Datasets: 2.14.5
- CUDA: 11.8

# 추가 라이브러리
- accelerate: 0.24.1
- wandb: 0.16.0
- bitsandbytes: 0.41.1
```

### 하드웨어
```
- GPU: NVIDIA RTX 3090 (24GB VRAM)
- CPU: AMD Ryzen 9 5900X
- RAM: 64GB DDR4
- 스토리지: NVMe SSD 1TB
- OS: Ubuntu 22.04 LTS
- CUDA Driver: 525.125.06
```

### 하이퍼파라미터
```yaml
learning_rate: 3e-4
batch_size: 16
gradient_accumulation_steps: 4
num_epochs: 5
warmup_steps: 100
weight_decay: 0.01
lr_scheduler_type: "cosine"
max_grad_norm: 1.0
fp16: true
logging_steps: 10
save_steps: 500
eval_steps: 500
```

### 데이터셋
```
- 이름: NSMC (Naver Sentiment Movie Corpus)
- Train: 150,000 samples
- Validation: 50,000 samples
- Max Sequence Length: 512
- Tokenizer: GPT2TokenizerFast
```

## 📋 에러 로그 및 트레이스백

### 콘솔 출력
```
Epoch 2/5: 100%|██████████| 9375/9375 [1:23:45<00:00, 1.87it/s, loss=12.134]
Epoch 3/5:  80%|████████  | 7500/9375 [1:07:23<00:16, 1.86it/s, loss=NaN]

Traceback (most recent call last):
  File "train.py", line 145, in <module>
    trainer.train()
  File "/usr/local/lib/python3.10/site-packages/transformers/trainer.py", line 1537, in train
    return inner_training_loop(
  File "/usr/local/lib/python3.10/site-packages/transformers/trainer.py", line 1787, in _inner_training_loop
    tr_loss_step = self.training_step(model, inputs)
  File "/usr/local/lib/python3.10/site-packages/transformers/trainer.py", line 2531, in training_step
    loss.backward()
RuntimeError: Function 'AddmmBackward0' returned nan values in its 0th output.
```

### WandB 로그 (주요 메트릭)
```
Step 2300: train_loss=12.341, grad_norm=2.3, lr=2.8e-4
Step 2320: train_loss=12.156, grad_norm=3.7, lr=2.7e-4
Step 2340: train_loss=NaN, grad_norm=1.2e+8, lr=2.7e-4
```

### GPU 메모리 사용량
```
+-----------------------------------------------------------------------------+
| NVIDIA-SMI 525.125.06   Driver Version: 525.125.06   CUDA Version: 12.0   |
|-------------------------------+----------------------+----------------------+
|   0  NVIDIA GeForce RTX 3090  On   | 00000000:01:00.0  Off |          N/A |
| 45%   68C    P2   350W / 350W |  22347MiB / 24576MiB |    98%      Default |
+-------------------------------+----------------------+----------------------+
```

## 🔬 추가 분석 및 시도한 해결 방법

### 디버깅 시도
- [ ] Learning Rate 낮춤 (3e-4 → 1e-4): 동일한 시점에 NaN 발생
- [ ] Batch Size 감소 (16 → 8): 동일 문제 지속
- [ ] Warmup Steps 증가: 미시도

### 관찰 사항
- 항상 2.7-2.9 epoch 사이에 발생 (재현성 100%)
- 특정 배치 데이터 문제로 추정 (해당 step의 데이터 확인 필요)
- LoRA 적용 레이어(`c_attn`)에서 그래디언트 폭발
- Full Fine-tuning 시에는 발생하지 않음 (LoRA 특정 문제로 추정)

### 의심 원인
1. **데이터 문제**: 특정 샘플에 이상값(outlier) 포함 가능성
2. **LoRA 설정**: `lora_alpha=32`가 너무 높아 그래디언트 불안정
3. **Learning Rate**: Cosine Scheduler 적용 시 특정 구간에서 LR 급변
4. **FP16 Precision**: Mixed Precision 학습 중 수치 불안정성

---

## 📊 관련 스크린샷 및 시각화

### WandB Loss Curve
```
[이미지 첨부: wandb_loss_curve.png]
- 2 epoch까지 정상 감소
- 2.8 epoch에서 급격한 NaN 발산
```

### Gradient Norm 추이
```
[이미지 첨부: gradient_norm_plot.png]
- Step 2340에서 10^8 이상으로 폭발
```

### GPU 메모리 프로파일
```
[이미지 첨부: gpu_memory_profile.png]
- 학습 중 메모리 사용량은 안정적 (22GB)
- OOM 아님
```

## 🔗 관련 이슈 및 참고 자료

### 관련 GitHub Issues
```
/relate #123 (LoRA 학습 불안정성 문제)
/relate #456 (GPT-2 한국어 파인튜닝 가이드)
/duplicate_of #789 (동일 증상 보고)
```

### 참고 자료
- Hugging Face Discussion: https://discuss.huggingface.co/t/lora-training-nan-loss/12345
- LoRA Paper: https://arxiv.org/abs/2106.09685
- PyTorch Mixed Precision: https://pytorch.org/docs/stable/amp.html
- Gradient Clipping Best Practices: [링크]

### Stack Overflow
- [LoRA fine-tuning results in NaN loss](https://stackoverflow.com/questions/...)
- [Gradient explosion in Transformer training](https://stackoverflow.com/questions/...)

## ✅ 완료 조건 (Definition of Done)

- [ ] 근본 원인 분석 완료 (데이터/하이퍼파라미터/코드)
- [ ] 5 epoch 전체 학습 성공적으로 완료
- [ ] 동일 조건에서 3회 연속 재현 없이 학습 완료 확인
- [ ] Validation Loss가 예상 범위(8-10) 내 수렴
- [ ] 해결 방법 문서화 및 Best Practice 가이드 작성
- [ ] 단위 테스트 추가 (그래디언트 폭발 감지)
- [ ] 모니터링 알림 설정 (Loss NaN 감지 시 자동 알림)


## 📝 추가 메모 및 논의 사항

```
2024-10-28 12:30: 초기 버그 발견, 3회 재현 확인
2024-10-28 14:15: Learning Rate 조정 시도 → 실패
2024-10-28 16:00: LoRA alpha 감소로 임시 해결 확인
2024-10-29 09:00: 팀 리뷰 예정 - 데이터 품질 점검 필요

논의 필요:
- 전체 데이터셋 품질 검증 파이프라인 구축
- LoRA 하이퍼파라미터 자동 튜닝 시스템 도입
- 학습 안정성 모니터링 대시보드 구축
```
