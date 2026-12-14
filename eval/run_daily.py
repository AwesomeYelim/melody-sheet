"""
매일 한 번 도는 자동 채점 (작업 스케줄러용)

  1) 유튜브에서 허밍 영상을 새로 받는다 (검색어는 날마다 돌아가며 사용)
  2) 새로 받은 파일만 흔들림을 잰다 (stability.measure)
  3) 앱에서 직접 올린 녹음(uploads/) 중 아직 안 잰 것의 흔들림을 잰다
  4) 실제 보컬 40곡(eval/dataset_real)으로 정확도를 잰다 (evaluate.py)
  5) 그날 결과 한 줄을 eval/results/history.jsonl 에 덧붙인다

기록에는 git 커밋과 미커밋 변경 유무가 같이 남아, 점수 변화가 코드 탓인지 입력 탓인지 가를 수 있다.

실행:
    venv\\Scripts\\python.exe eval\\run_daily.py
    venv\\Scripts\\python.exe eval\\run_daily.py --count 2 --skip-real   (빠른 점검)
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EVAL_DIR)
os.chdir(ROOT)  # 파이프라인이 output/ 을 상대 경로로 쓴다
sys.path.insert(0, EVAL_DIR)
import stability  # noqa: E402

WILD_DIR = os.path.join(EVAL_DIR, "dataset_wild")
REAL_DIR = os.path.join(EVAL_DIR, "dataset_real")
RESULTS_DIR = os.path.join(EVAL_DIR, "results")
HISTORY = os.path.join(RESULTS_DIR, "history.jsonl")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
USER_MEASURED = os.path.join(RESULTS_DIR, "user_measured.txt")  # 이미 잰 업로드 파일 이름
QUERIES = [
    "humming a song no music",
    "허밍 무반주",
    "humming melody acapella",
    "콧노래 흥얼거리기",
    "singing acapella no instrument cover",
    "무반주 노래 커버",
    "humming tune guess the song",
]


def _git(*args: str) -> str:
    """git 명령의 출력을 돌려준다 (실패하면 빈 문자열)."""
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return result.stdout.strip()


def _audio_files(folder: str) -> set:
    """폴더의 오디오 파일 이름 집합."""
    if not os.path.isdir(folder):
        return set()
    return {f for f in os.listdir(folder) if f.lower().endswith(stability.AUDIO_EXTS)}


def _new_user_uploads() -> list:
    """앱에서 올린 녹음 중 아직 안 잰 것을 고르고, 잰 목록에 올린다."""
    done = set()
    if os.path.exists(USER_MEASURED):
        with open(USER_MEASURED, encoding="utf-8") as f:
            done = set(f.read().split())
    names = sorted(_audio_files(UPLOAD_DIR) - done)
    with open(USER_MEASURED, "a", encoding="utf-8") as f:
        f.writelines(name + "\n" for name in names)
    return names


def _measure_new(folder: str, names: list) -> dict:
    """새 파일들의 흔들림 평균을 낸다."""
    rows = []
    for name in names:
        try:
            rows.append(stability.measure(os.path.join(folder, name)))
        except Exception as e:  # noqa: BLE001 — 한 파일 실패가 전체를 막지 않도록
            print(f"[Eval] 흔들림 측정 실패 {name}: {e}")
    if not rows:
        return {"n": 0}
    return {
        "n": len(rows),
        "seq": float(np.mean([r["seq"] for r in rows])),
        "half": float(np.mean([r["half"] for r in rows])),
        "key_same": float(np.mean([r["key_same"] for r in rows]) / 4),
        "bpm_same": float(np.mean([r["bpm_same"] for r in rows]) / 4),
        "rows": rows,
    }


def _evaluate_real() -> dict:
    """실제 보컬 평가를 돌리고 평균 점수를 읽는다."""
    if not os.path.isdir(REAL_DIR):
        print("[Eval] eval/dataset_real 이 없습니다. fetch_vocadito.py 를 먼저 실행하세요.")
        return {}
    subprocess.run([sys.executable, "-B", os.path.join(EVAL_DIR, "evaluate.py"), "--dataset", REAL_DIR],
                   cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    with open(os.path.join(RESULTS_DIR, "latest.json"), encoding="utf-8") as f:
        latest = json.load(f)
    if latest.get("dataset") != os.path.basename(REAL_DIR):
        return {}
    return {k: latest[k] for k in ("mean_f_on", "mean_f_full", "mean_f_raw")}


def main() -> None:
    parser = argparse.ArgumentParser(description="매일 자동 채점")
    parser.add_argument("--count", type=int, default=4, help="새로 받을 유튜브 영상 수")
    parser.add_argument("--skip-real", action="store_true", help="실제 보컬 평가 생략")
    args = parser.parse_args()

    os.makedirs(RESULTS_DIR, exist_ok=True)
    query = QUERIES[int(time.time() // 86400) % len(QUERIES)]
    before = _audio_files(WILD_DIR)
    subprocess.run([sys.executable, "-B", os.path.join(EVAL_DIR, "fetch_youtube.py"), query,
                    "--count", str(args.count)], cwd=ROOT, check=False)
    new_files = sorted(_audio_files(WILD_DIR) - before)
    print(f"[Eval] 검색어 '{query}' → 새 파일 {len(new_files)}개")

    record = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
        "query": query,
        "wild": _measure_new(WILD_DIR, new_files),
        "user": _measure_new(UPLOAD_DIR, _new_user_uploads()),
        "real": {} if args.skip_real else _evaluate_real(),
    }
    with open(HISTORY, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    wild, user, real = record["wild"], record["user"], record["real"]
    print(f"[Eval] 기록: 유튜브 흔들림 {wild.get('seq', float('nan')):.2f} ({wild['n']}개), "
          f"내 녹음 흔들림 {user.get('seq', float('nan')):.2f} ({user['n']}개), "
          f"실제 보컬 F_on {real.get('mean_f_on', float('nan')):.3f}")


if __name__ == "__main__":
    main()
