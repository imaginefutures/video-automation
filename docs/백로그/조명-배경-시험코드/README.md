# 조명·배경 시험 코드 보관

설계는 [`../조명-배경.md`](../조명-배경.md). 이 폴더는 **12-09~10 10초 시험에 쓴 코드를 그대로 보관**한 것이다. 서비스 코드가 아니다 — V1에서 `scripts/`로 이식할 때 이 파일들을 읽고 다시 짠다. 세션 임시 폴더에 있던 것이라 그대로 두면 사라져서 옮겼다.

## 그대로 돌리려면 알아둘 것

- 경로가 시험 때의 임시 폴더 기준이다(`clip10.mp4`, `set/`, `out2/`, `out6/`, `rvm/`, `tofu/`). 돌릴 때 그 구조를 만들거나 경로를 고친다. 원본 영상은 저장소에 없다
- 파이썬 환경: numpy, opencv-python-headless, requests, torch(MPS), pyobjc(Vision은 구 방식만). `uv pip install`로 설치
- RVM 가중치는 저장소에 넣지 않았다. 받는 곳: `https://github.com/PeterL1n/RobustVideoMatting/releases/tag/v1.0.0` (`rvm_resnet50_fp32.torchscript` 약 100MB, `rvm_mobilenetv3_fp32.torchscript` 약 15MB). **GPL-3.0일 수 있어 배포 전 라이선스 확인 필요**
- Gemini 키는 `scripts/common.py`의 `load_env()`로 읽는다(코드에 키 없음)
- 환경 변수: `YEDGE=1.5`(책상·가림 로직 끔, BS145 최종), `FLAT=1`(균일 조명, 집 영상), `RVM_MODEL`, `RVM_DS`(RVM 입력 배율 0.5/0.35/0.25), `HW=0`(소프트웨어 인코딩), `BITRATE`

## 실행 예

```bash
# BS145 최종(GPU 경로, 가벼운 모델)
RVM_MODEL=rvm/rvm_mobilenetv3_fp32.torchscript RVM_DS=0.25 YEDGE=1.5 python relight_fast.py set/deep1.jpg out6/결과 2.5
# 마스크 따로 만들기(범용 합성기에 넣을 때)
python run_rvm.py tofu/clip.mp4 tofu/mattes_rvm.npy 0.5
FLAT=1 python composite11.py tofu/clip.mp4 tofu/plate1.jpg tofu/mattes_rvm.npy tofu/결과 7
```

## 파일

| 파일 | 내용 |
|---|---|
| `relight_fast.py` | 최종: GPU 한 경로(디코드→RVM→합성→하드웨어 인코딩). BS145용(마이크·노트북 하드코딩). composite6r3.py 앞부분 + fast_tail.py를 mk_fast.py로 이어 만든 파일 |
| `composite6r3.py` | BS145 CPU 기준본(마이크·노트북 오려 얹기, 손 밝기 보정, RVM 마스크 파일 입력). relight_fast.py의 고정 부분 원본 |
| `fast_tail.py` | GPU 프레임 루프 부분(relight_fast.py의 뒷부분) |
| `mk_fast.py` | composite6r3.py + fast_tail.py → relight_fast.py 조립 |
| `composite11.py` | 범용(사람+배경판만) + 이어폰 줄 구제 + 가이디드 필터. 두부릴스2용. 마스크 파일 입력. FLAT=1로 균일 조명 |
| `run_rvm.py` | RVM으로 마스크 npy 만들기(torch MPS) |
| `gen_set.py` | 배경판 1단계: 원본 프레임에서 세트 생성 |
| `gen_clean.py` | 배경판 2단계: 사람·마이크·노트북 지우기 |
| `gen_wall.py` | 배경판 3단계: 책상 없애고 선반이 맨 아래까지(평면 벽 — 깊이감 없음) |
| `gen_deep.py` | 깊이감 있는 배경판 생성(레퍼런스 사진을 스타일 참조로, 앞·중간·먼 층, 원근) |
| `gen_plate_t.py` | 세로(3:4) 배경판 예시(두부릴스2) |
| `matte_only.py` | (구) Vision 마스크 계산 — 참고용 |

## 이 코드에서 일반화가 필요한 곳

- `relight_fast.py`/`composite6r3.py`: 마이크 상자(`x<0.315, 0.26<y<0.78`), 노트북 상자(`x 0.333~0.705`, 윗선 y=907), 노트북 위쪽 보정이 BS145 픽셀 기준으로 박혀 있다
- 어깨 윗선 계산은 `composite11.py`의 줄 구제에만 있다(`relight_fast.py`에는 줄 구제가 없다 — BS145에는 이어폰이 없어서). 이어폰이 있는 영상용 GPU 경로는 아직 없다
