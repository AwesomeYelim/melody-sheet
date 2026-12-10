# melody-sheet

멜로디(노래 녹음이나 오디오 파일)를 넣으면 악보를 만들어주고, 악보를 다양한 키로 변조해주는 앱. FastAPI 백엔드와 Expo(React Native) 앱으로 이루어져 있고, 빌드한 웹 앱은 백엔드가 같이 서빙한다.

![오디오 파일을 올려 악보를 만들고 재생하는 화면](docs/readme/audio-to-sheet.gif)

![MIDI 파일을 G 키로 변조하는 화면](docs/readme/transpose.gif)

## 주요 기능

- **악보 변환**: 마이크로 녹음하거나 오디오 파일(M4A/MP3/WAV)을 올리면 음표·코드·가사·조성·BPM 을 뽑아 오선보로 보여준다. 웹에서는 녹음 중 현재 음 높이를 실시간으로 표시한다.
- **키 지정**: 자동 감지 대신 조성을 직접 고를 수 있다 (`자동` + 장조 12개 + 단조 8개).
- **재생 / 내보내기**: 악보를 Web Audio 로 재생하며 지금 음표를 강조하고, PNG 이미지와 MIDI 파일로 내려받는다.
- **키 변조**: MIDI 파일을 올리고 목표 키를 고르면 원래 키, 반음 차이, 변조된 악보를 보여준다.

오선보 렌더링·재생·PNG 는 웹 전용이고, 모바일(Expo Go)에서는 음표 카드 목록으로 보여준다.

## 기술 스택

| 영역 | 기술 |
|------|------|
| 백엔드 | Python FastAPI |
| 피치 추출 | Basic Pitch (Spotify) + librosa (RMS 필터, 템포 추정) |
| 가사 추출 | WhisperX (medium, 한국어, 강제정렬) — 미설치 시 가사 없이 동작 |
| 코드 감지 | autochord (Bi-LSTM-CRF) 우선, 실패·미설치 시 Krumhansl-Schmuckler 조성 + 다이아토닉 코드 배정 |
| 악보 처리 | music21, pretty_midi |
| 악보 렌더링 | VexFlow 5 (Bravura SMuFL) |
| 앱 | React Native (Expo), react-native-web |
| 정확도 평가 | mir_eval (`eval/`) |

## 프로젝트 구조

```
melody-sheet/
├── main.py                  # FastAPI 서버 진입점 (API + 빌드된 웹 앱 서빙)
├── requirements.txt         # 패키지 목록
├── Makefile                 # install / build / serve / run / eval (macOS zsh 기준)
├── test.py                  # API 테스트 스크립트
├── patch_index.py           # 웹 빌드 index.html 에 VexFlow 스크립트 삽입 (선택)
├── core/
│   ├── audio_to_midi.py     # Basic Pitch 기반 AMT: 오디오 → MIDI, Whisper 갭 보정
│   ├── midi_to_sheet.py     # MIDI → 음표 JSON (Chord 객체 지원)
│   ├── chord_detector.py    # autochord 코드 감지 + 다이아토닉 폴백
│   ├── lyrics.py            # WhisperX 가사 추출 + 음표 매핑
│   └── transposer.py        # 키 변조
├── eval/                    # 전사 정확도 평가 (합성 정답셋 + mir_eval)
├── app/                     # React Native (Expo) 앱
├── uploads/                 # 업로드 파일 임시 저장 (실행 시 생성)
└── output/                  # 변환된 MIDI 저장 (실행 시 생성)
```

## 설치 및 실행

필요한 것: Python (3.9 에서 동작 확인), Node.js, npm

```bash
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .venv\Scripts\activate   # Windows

# PyTorch 설치 (GPU 지원 포함)
# macOS (MPS):
pip install torch torchvision torchaudio
# CPU only:
# pip install torch --index-url https://download.pytorch.org/whl/cpu

# 나머지 패키지 (Basic Pitch, WhisperX, autochord 포함)
pip install -r requirements.txt

# 웹 앱 빌드 → app/dist
cd app && npm install && npx expo export --platform web && cd ..

# 서버 실행 — API 와 웹 앱을 같이 서빙
uvicorn main:app --host 0.0.0.0 --port 8000
# 브라우저에서 http://localhost:8000
```

macOS(zsh)에서는 `make install` → `make run`(빌드 + 백그라운드 서버) 또는 `make serve` 로 같은 일을 한다. `make stop` 으로 서버를 끈다.

- `whisperx` 나 `autochord` 가 설치되지 않았거나 실패하면 가사 없이, 다이아토닉 코드 감지로 동작한다.
- 앱이 부르는 API 주소는 `app/config.js` 의 `EXPO_PUBLIC_API_URL` 환경변수로 바꾼다 (기본 `http://127.0.0.1:8000`, 웹 빌드 시점에 들어간다).
- 정확도 평가: `python eval/gen_synthetic.py` 로 합성 정답셋을 만들고 `python eval/evaluate.py` 로 측정한다 (`make eval-gen`, `make eval`). 자세한 내용은 `eval/README.md`.

## AMT 파이프라인

`core/audio_to_midi.py` 의 `convert_audio_to_midi()` 와 `main.py` 의 `/api/audio-to-sheet` 순서 그대로다.

```
오디오 입력 (M4A/MP3/WAV)
  ↓
① WAV 변환         — imageio-ffmpeg으로 비-WAV 파일 변환
  ↓
② Basic Pitch      — 음표(onset·길이·피치) 추출 + RMS 음량 필터로 저음량 음표 제거
  ↓
③ 옥타브 중복 제거 — 배음/하모닉스 필터링
  ↓
④ 동일음 병합      — 인접 동일 피치 병합
                     (붙어 있는 음표는 보존, gap > 0.02s만 병합)
  ↓
⑤ 짧은음 흡수      — 짧은 음표를 앞 음표에 흡수 (피치 차이 2반음 이내)
  ↓
⑥ 조성 감지 + 보정 — Krumhansl-Schmuckler 프로파일, 조성 밖 음을 ±1 반음 스냅 (점수 0.3 이상일 때)
  ↓
⑦ 재병합           — 보정 후 다시 동일음 병합
  ↓
⑧ 템포 감지 + 양자화 — librosa beat_track (60~180 BPM), 16분음표 그리드, 겹침 해소
  ↓
⑨ 시작 오프셋 제거 — 원본 오프셋은 가사 매핑용으로 보존
  ↓
⑩ 음역대 정제      — 중앙값 기준 옥타브 보정 + 이상치 제거 (중앙값 ± max(7반음, 1.5*IQR))
  ↓
⑪ 로그             — 최종 음표 수·음고 분포 출력
  ↓
⑫ pretty_midi      — MIDI 출력 (조성 정보 포함)
  ↓
⑬ MIDI → 음표 JSON — music21, 플랫 키에서 D# → Eb, A# → Bb 등 이명동음 보정
  ↓
⑭ 코드 감지        — autochord, 실패 시 다이아토닉 폴백
  ↓
⑮ WhisperX 가사 추출 — 음절 단위 한국어 가사
  ↓
⑯ Whisper 갭 보정  — 가사 있는데 음표 없는 구간을 noisereduce + pYIN으로 채움
  ↓
⑰ 가사-음표 매핑   — 타임스탬프 기반 정렬 (오디오 오프셋 보정)
```

## API 엔드포인트

### GET /health
서버 상태 확인

### POST /api/audio-to-sheet
오디오 파일(M4A/MP3/WAV)을 업로드하면 음표 + 코드 + 가사를 반환

**Request:** `multipart/form-data`
- `file`: 오디오 파일
- `key`: (선택) 조성 강제 지정 (예: `C`, `Am`)

**Response:**
```json
{
  "notes": [
    {"pitch": "C4", "duration": "quarter", "start_time": 0.0},
    {"pitch": "D4", "duration": "quarter", "start_time": 1.0}
  ],
  "chords": [
    {"chord": "C", "start_time": 0.0, "end_time": 4.0}
  ],
  "lyrics": ["하", "늘", "", "보", "다"],
  "detected_key": "C",
  "midi_file": "song.mid",
  "bpm": 120.0
}
```

### POST /api/transpose
MIDI 파일을 원하는 키로 변조

**Request:** `multipart/form-data`
- `file`: MIDI 파일
- `target_key`: 변조할 키 (예: `G`, `Bb`, `F#`)

**Response:**
```json
{
  "original_key": "C",
  "target_key": "G",
  "semitones": 7,
  "notes": [...],
  "midi_file": "song_G.mid"
}
```

### GET /api/download/{filename}
변환된 MIDI 파일 다운로드

## 지원하는 키

`C` `C#` `Db` `D` `D#` `Eb` `E` `F` `F#` `Gb` `G` `G#` `Ab` `A` `A#` `Bb` `B`

단조도 받는다 (`/api/transpose`): `Cm` `C#m` `Dbm` `Dm` `D#m` `Ebm` `Em` `Fm` `F#m` `Gbm` `Gm` `G#m` `Abm` `Am` `A#m` `Bbm` `Bm`. 앱의 키 변조 화면은 위 장조 17개를 보여준다.

## 앱 프로젝트

`app/` 폴더에 React Native (Expo) 앱 존재. 하단 탭 두 개(악보 변환 / 키 변조)로 이루어져 있다.

```
app/
├── App.js                        # 헤더 + 하단 탭 네비게이션
├── config.js                     # API_URL 설정 (EXPO_PUBLIC_API_URL)
├── theme.js                      # 색상·간격·글꼴 테마
├── screens/
│   ├── AudioToSheetScreen.js     # 멜로디 → 악보 화면 (마이크 녹음 + 실시간 피치 + 파일 업로드)
│   └── TransposeScreen.js        # 키 변조 화면
└── components/
    ├── SheetMusic.web.js         # VexFlow 악보 렌더링 + 재생 하이라이트 + 가사 표시 + PNG/MIDI 다운로드
    ├── SheetMusic.js             # 모바일 폴백 (NoteList 로 위임)
    └── NoteList.js               # 음표 카드 목록
```

앱 개발 서버 실행 (백엔드는 따로 띄워 둔다):
```bash
cd app
npm install
npx expo start --web                          # PC 브라우저에서 테스트
npx expo start                                # 모바일 (Expo Go)
# 실제 기기에서는 PC 의 로컬 IP 를 EXPO_PUBLIC_API_URL 로 넘긴다
```

## 배포

`master` 에 push 하면 GitHub Actions(`.github/workflows/deploy.yml`)가 서버에 SSH 로 접속해 배포 스크립트를 실행한다. 접속 비밀번호는 저장소 시크릿 `SERVER_PASSWORD` 로 넣는다.

## 개발 현황

- [x] 백엔드 API 구축
- [x] 오디오 → MIDI 변환 (Basic Pitch 기반 파이프라인)
- [x] RMS 음량 기반 노이즈 필터링
- [x] 잡음 필터링 (옥타브 중복 제거 + 짧은음 흡수)
- [x] IQR 기반 음역대 정제 (이상치 음표 제거)
- [x] MIDI → 음표 JSON 변환
- [x] 이명동음 자동 보정 (플랫 키에서 D# → Eb, A# → Bb 등)
- [x] 키 변조 기능
- [x] 코드 감지 (autochord 우선 + Krumhansl-Schmuckler 조성 감지·다이아토닉 코드 배정 폴백)
- [x] WhisperX medium 한국어 가사 추출 (음절 단위, CUDA 있으면 GPU)
- [x] Whisper 갭 보정 (가사 있는 구간에 음표 없으면 noisereduce + pYIN으로 채움)
- [x] 전사 정확도 평가 하베스트 (`eval/`, mir_eval)
- [x] 가사-음표 타임스탬프 정렬 (MIDI 오프셋 보정)
- [x] React Native 앱 기본 구조
- [x] 오디오 파일 업로드 화면
- [x] 키 변조 화면
- [x] 앱에서 마이크 녹음
- [x] 수동 키 선택 UI (21개 키 옵션)
- [x] 앱에서 악보 렌더링 (VexFlow) — 웹 전용, 모바일은 음표 카드 폴백
- [x] VexFlow 악보에 가사 렌더링 (Annotation BOTTOM)
- [x] VexFlow 악보에 코드 심볼 표시 (Annotation TOP)
- [x] 악보 재생 기능 (Web Audio API, triangle wave) + 재생 중 음표 하이라이트
- [x] 노래 제목 입력란 — 악보 상단 표시 + 파일명 사용
- [x] PNG 다운로드 (Bravura 폰트 embed → canvas 변환)
- [x] MIDI 다운로드
- [x] M4A 등 다양한 오디오 포맷 지원 (imageio-ffmpeg)
- [x] Oracle Cloud 서버 배포 (Ubuntu 24.04)
- [x] GitHub Actions 자동 배포

## 다음 할 일

- [ ] 도돌이표 (반복 구간) 자동 감지
- [ ] 모바일 앱 빌드 및 배포 (Expo EAS Build)
- [ ] 코드 감지 정확도 개선
