"""이 PC 에서 서버를 콘솔 없이 띄운다 (예약 작업 MelodySheetServer 가 pythonw 로 실행).

콘솔 창에 묶여 있으면 창이 닫힐 때 서버도 같이 꺼지므로, 콘솔 없이 돌리고
출력은 uploads/server.log 에 남긴다.

실행: venv\\Scripts\\pythonw.exe serve_local.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(ROOT, "uploads", "server.log")
HOST = "127.0.0.1"  # 이 PC 안에서만 받는다 (밖에서는 tailscale serve 가 넘겨줌)
PORT = 8000


def _hide_child_windows() -> None:
    """ffmpeg 같은 하위 프로세스가 검은 창을 띄우지 않게 한다."""
    original_init = subprocess.Popen.__init__

    def patched_init(self, *args, **kwargs) -> None:
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        original_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = patched_init


def main() -> None:
    """로그 파일로 출력을 돌리고 uvicorn 을 실행한다."""
    os.chdir(ROOT)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    log = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log
    _hide_child_windows()

    import uvicorn

    uvicorn.run("main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    main()
