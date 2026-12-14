"""
유튜브 허밍·무반주 노래 수집 (흔들림 측정용, 정답 없음)

검색어로 찾은 최신 업로드 영상의 앞부분 소리만 eval/dataset_wild/ 에 받는다. 이미 받은 영상은 건너뛴다.
(관련도순 검색은 매번 같은 영상이 나와 새 파일이 안 쌓이므로 업로드 날짜순으로 찾는다)
받은 파일은 로컬 측정에만 쓰고 저장소에 올리지 않는다 (.gitignore 의 *.m4a).
yt-dlp 와 ffmpeg 가 PATH 에 있어야 한다.

실행:
    venv\\Scripts\\python.exe eval\\fetch_youtube.py "humming melody no music" --count 5
    venv\\Scripts\\python.exe eval\\stability.py eval\\dataset_wild
"""
import argparse
import os
import subprocess
import sys
import urllib.parse

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset_wild")
CLIP_SEC = 60          # 영상마다 앞에서부터 받을 길이 (초)
MAX_VIDEO_SEC = 600    # 이보다 긴 영상은 건너뜀
SORT_BY_DATE = "CAI%3D"  # 유튜브 검색 결과 정렬: 업로드 날짜순


def main() -> None:
    parser = argparse.ArgumentParser(description="유튜브 허밍 수집")
    parser.add_argument("query", help="검색어")
    parser.add_argument("--count", type=int, default=5, help="받을 영상 수")
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(args.query)}&sp={SORT_BY_DATE}"
    cmd = [
        "yt-dlp", search_url, "--max-downloads", str(args.count),
        "-f", "bestaudio", "-x", "--audio-format", "m4a",
        "--download-sections", f"*0-{CLIP_SEC}",
        "--match-filter", f"duration < {MAX_VIDEO_SEC} & !is_live",
        "--download-archive", os.path.join(OUT_DIR, "archive.txt"),
        "--restrict-filenames", "--quiet", "--no-warnings",
        "-o", os.path.join(OUT_DIR, "%(id)s.%(ext)s"),
    ]
    result = subprocess.run(cmd, check=False)
    files = [f for f in os.listdir(OUT_DIR) if f.endswith(".m4a")]
    print(f"[Eval] dataset_wild 에 {len(files)}개 (yt-dlp 종료 코드 {result.returncode})")


if __name__ == "__main__":
    main()
