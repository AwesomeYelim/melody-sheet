"""
실제 보컬 평가셋 준비 (vocadito: 무반주 보컬 40곡 + 사람이 단 음표 정답, CC BY 4.0)

Zenodo에서 받아 eval/dataset_real/ 에 (vocadito_N.wav, vocadito_N.gt.mid) 쌍으로 푼다.
정답은 주석자 A1의 음표(시작, Hz, 길이)를 가장 가까운 반음으로 반올림한 것.

출처: https://zenodo.org/records/5578807

실행:
    venv\\Scripts\\python.exe eval\\fetch_vocadito.py
    venv\\Scripts\\python.exe eval\\evaluate.py --dataset eval\\dataset_real
"""
import csv
import io
import os
import sys
import urllib.request
import zipfile

import pretty_midi

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

URL = "https://zenodo.org/api/records/5578807/files/vocadito.zip/content"
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset_real")
ANNOTATOR = "A1"


def _notes_to_midi(rows: list, out_path: str) -> int:
    """(시작초, Hz, 길이초) 행들을 정답 MIDI로 저장하고 음표 수를 반환한다."""
    pm = pretty_midi.PrettyMIDI()
    inst = pretty_midi.Instrument(program=0)
    for start, hz, dur in rows:
        pitch = int(round(pretty_midi.hz_to_note_number(hz)))
        inst.notes.append(pretty_midi.Note(velocity=100, pitch=pitch, start=start, end=start + dur))
    pm.instruments.append(inst)
    pm.write(out_path)
    return len(inst.notes)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    print("vocadito 내려받는 중 (약 58MB)...")
    with urllib.request.urlopen(URL) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))

    count = 0
    for name in sorted(archive.namelist()):
        base = os.path.basename(name)
        if name.startswith("Audio/") and base.endswith(".wav"):
            with open(os.path.join(OUT_DIR, base), "wb") as f:
                f.write(archive.read(name))
        elif name.startswith("Annotations/Notes/") and base.endswith(f"_notes{ANNOTATOR}.csv"):
            text = archive.read(name).decode("utf-8")
            rows = [tuple(float(v) for v in r[:3]) for r in csv.reader(io.StringIO(text)) if r]
            track = base.replace(f"_notes{ANNOTATOR}.csv", "")
            n = _notes_to_midi(rows, os.path.join(OUT_DIR, f"{track}.gt.mid"))
            print(f"  ✓ {track}: {n}음")
            count += 1
    print(f"완료: {count}곡 → {OUT_DIR}")


if __name__ == "__main__":
    main()
