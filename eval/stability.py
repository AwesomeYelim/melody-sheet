"""
흔들림 측정기 (정답 없이 매기는 점수)

폴더 안의 오디오마다 입력을 조금씩 바꿔(볼륨, 잡음, 앞 자르기, 앞 절반) 다시 변환하고,
원본 결과와 음높이 열이 얼마나 같은지 본다. 1.00 이면 완전히 같음.

  seq     — 변형 4종의 음열 일치율 평균 (difflib 비율)
  half    — "앞 절반만" 넣었을 때 같은 구간의 음열 일치율
  key=    — 변형 4종 중 곡 전체 조성이 원본과 같은 수
  bpm=    — 변형 4종 중 BPM이 원본과 같은(±1) 수

실행:
    venv\\Scripts\\python.exe eval\\stability.py eval\\dataset_wild
    venv\\Scripts\\python.exe eval\\stability.py eval\\dataset_real --limit 10
"""
import argparse
import contextlib
import difflib
import glob
import io
import json
import os
import sys
import tempfile
import time

import librosa
import numpy as np
import pretty_midi
import soundfile as sf

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.audio_to_midi import convert_audio_to_midi, _ensure_wav  # noqa: E402

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
SR = 22050
MAX_SEC = 90.0        # 긴 파일은 앞부분만 사용
NOISE_STD = 0.002     # 약한 잡음 세기
TRIM_SEC = 1.0        # 앞 자르기 길이
AUDIO_EXTS = (".wav", ".m4a", ".mp3", ".webm", ".opus")


def _transcribe(y: np.ndarray, tmp_dir: str, tag: str) -> dict:
    """파형을 임시 WAV로 써서 변환하고 음열·조성·BPM을 돌려준다."""
    path = os.path.join(tmp_dir, f"{tag}.wav")
    sf.write(path, y, SR)
    with contextlib.redirect_stdout(io.StringIO()):
        midi_path, _offset, bpm = convert_audio_to_midi(path)
    pm = pretty_midi.PrettyMIDI(midi_path)
    notes = sorted(pm.instruments[0].notes, key=lambda n: n.start) if pm.instruments else []
    key = pm.key_signature_changes[0].key_number if pm.key_signature_changes else -1
    return {"seq": [n.pitch for n in notes], "starts": [n.start for n in notes], "key": key, "bpm": float(bpm)}


def _ratio(a: list, b: list) -> float:
    """두 음열의 일치율 (둘 다 비면 1.0)."""
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def measure(audio_path: str) -> dict:
    """오디오 1개의 흔들림을 잰다."""
    wav = _ensure_wav(audio_path)
    try:
        y, _ = librosa.load(wav, sr=SR, duration=MAX_SEC)
    finally:
        if wav != audio_path:
            os.unlink(wav)
    rng = np.random.default_rng(0)
    half_sec = len(y) / SR / 2
    variants = {
        "volume": y * 0.7,
        "noise": y + rng.normal(0, NOISE_STD, len(y)).astype(y.dtype),
        "trim": y[int(TRIM_SEC * SR):],
        "half": y[: len(y) // 2],
    }
    with tempfile.TemporaryDirectory() as tmp:
        base = _transcribe(y, tmp, "base")
        ratios, key_same, bpm_same = {}, 0, 0
        for name, yy in variants.items():
            out = _transcribe(yy, tmp, name)
            ref = base["seq"]
            if name == "half":  # 원본에서 앞 절반에 시작한 음만 비교
                ref = [p for p, s in zip(base["seq"], base["starts"]) if s < half_sec]
            ratios[name] = _ratio(ref, out["seq"])
            key_same += int(out["key"] == base["key"])
            bpm_same += int(abs(out["bpm"] - base["bpm"]) <= 1.0)
    return {
        "name": os.path.splitext(os.path.basename(audio_path))[0],
        "sec": round(len(y) / SR, 1),
        "n_notes": len(base["seq"]),
        "seq": float(np.mean(list(ratios.values()))),
        "half": ratios["half"],
        "key_same": key_same,
        "bpm_same": bpm_same,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="전사 결과 흔들림 측정 (정답 불필요)")
    parser.add_argument("folder", help="오디오 폴더")
    parser.add_argument("--limit", type=int, default=None, help="앞에서부터 N개만")
    args = parser.parse_args()

    files = sorted(f for f in glob.glob(os.path.join(args.folder, "*")) if f.lower().endswith(AUDIO_EXTS))
    if args.limit:
        files = files[: args.limit]
    if not files:
        print(f"오디오가 없습니다: {args.folder}")
        sys.exit(1)

    rows = []
    for f in files:
        try:
            rows.append(measure(f))
        except Exception as e:  # noqa: BLE001 — 한 파일 실패가 전체를 막지 않도록
            print(f"  ✗ 실패 {os.path.basename(f)}: {e}")

    print("=" * 66)
    print(f"{'file':<24}{'sec':>6}{'notes':>7}{'seq':>7}{'half':>7}{'key=':>7}{'bpm=':>7}")
    print("-" * 66)
    for r in rows:
        print(f"{r['name'][:23]:<24}{r['sec']:>6.1f}{r['n_notes']:>7}{r['seq']:>7.2f}{r['half']:>7.2f}"
              f"{r['key_same']:>5}/4{r['bpm_same']:>5}/4")
    print("-" * 66)
    summary = {"folder": args.folder, "n": len(rows), "rows": rows}
    if rows:
        summary["mean_seq"] = float(np.mean([r["seq"] for r in rows]))
        summary["mean_half"] = float(np.mean([r["half"] for r in rows]))
        summary["key_same"] = float(np.mean([r["key_same"] for r in rows]) / 4)
        summary["bpm_same"] = float(np.mean([r["bpm_same"] for r in rows]) / 4)
        print(f"{'MEAN':<24}{'':>6}{'':>7}{summary['mean_seq']:>7.2f}{summary['mean_half']:>7.2f}"
              f"{summary['key_same']:>7.2f}{summary['bpm_same']:>7.2f}")
    print("=" * 66)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    out = os.path.join(RESULTS_DIR, f"stability_{time.strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\n결과 저장: {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    main()
