"""
순수 함수 회귀 테스트 (모델·오디오 불필요, 수 초 내 실행)

실행:
    venv\\Scripts\\python.exe -m unittest discover -s tests -v
    (pytest가 있으면 `pytest tests` 로도 동작)
"""
import os
import sys
import tempfile
import unittest

import pretty_midi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.audio_to_midi import (  # noqa: E402
    _fold_bpm, _remove_octave_duplicates, _snap_to_key_by_window, _tempo_from_onsets,
)
from core.chord_detector import _build_diatonic, detect_chords  # noqa: E402
from core.midi_to_sheet import _to_flat_name, midi_to_note_list  # noqa: E402
from core.transposer import _normalize_key_name, transpose_midi  # noqa: E402


def _note(midi: int, start: float, dur: float = 0.4) -> dict:
    return {"midi_note": midi, "start": start, "duration": dur, "velocity": 80}


class FlatNameTest(unittest.TestCase):
    def test_sharp_to_flat(self) -> None:
        self.assertEqual(_to_flat_name("D#4", True), "E-4")
        self.assertEqual(_to_flat_name("A#3", True), "B-3")

    def test_unchanged(self) -> None:
        self.assertEqual(_to_flat_name("D#4", False), "D#4")
        self.assertEqual(_to_flat_name("C4", True), "C4")


class NormalizeKeyTest(unittest.TestCase):
    def test_forms(self) -> None:
        cases = {"am": "Am", "C# minor": "C#m", "A Major": "A", "BM": "B", "g": "G", "Bb": "Bb"}
        for raw, expected in cases.items():
            self.assertEqual(_normalize_key_name(raw), expected, raw)

    def test_blank_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            _normalize_key_name("  ")


class DiatonicTest(unittest.TestCase):
    def test_major(self) -> None:
        names = [c["name"] for c in _build_diatonic(0, "major")]
        self.assertEqual(names, ["C", "Dm", "Em", "F", "G", "Am", "Bdim"])

    def test_minor_vii_is_major_triad(self) -> None:
        vii = _build_diatonic(0, "minor")[6]
        self.assertEqual(vii["name"], "Bb")
        self.assertEqual(vii["tones"], {10, 2, 5})


class ChordDetectTest(unittest.TestCase):
    NOTES = [{"pitch": "C4", "duration": "quarter", "start_time": float(i)} for i in range(8)]

    def test_forced_enharmonic_key(self) -> None:
        self.assertEqual(detect_chords(None, None, self.NOTES, forced_key="Db")[1], "C#")
        self.assertEqual(detect_chords(None, None, self.NOTES, forced_key="A#")[1], "Bb")

    def test_empty_notes(self) -> None:
        self.assertEqual(detect_chords(None, None, []), ([], None))

    def test_dotted_durations_keep_measure_boundary(self) -> None:
        notes = [
            {"pitch": "C4", "duration": "dotted quarter", "start_time": 0.0},
            {"pitch": "E4", "duration": "eighth", "start_time": 1.5},
            {"pitch": "G4", "duration": "half", "start_time": 2.0},
            {"pitch": "F4", "duration": "whole", "start_time": 4.0},
        ]
        chords, _ = detect_chords(None, None, notes, forced_key="C")
        self.assertEqual([(c["start_time"], c["end_time"]) for c in chords], [(0.0, 4.0), (4.0, 8.0)])


class TempoTest(unittest.TestCase):
    def test_fold(self) -> None:
        self.assertEqual(_fold_bpm(50.0), 100.0)
        self.assertEqual(_fold_bpm(240.0), 120.0)
        self.assertEqual(_fold_bpm(120.0), 120.0)

    def test_from_onsets(self) -> None:
        notes = [_note(60, i * 0.5) for i in range(8)]
        self.assertAlmostEqual(_tempo_from_onsets(notes), 120.0)
        self.assertEqual(_tempo_from_onsets([_note(60, 0.0)]), 0.0)


class OctaveFilterTest(unittest.TestCase):
    def test_isolated_leap_kept(self) -> None:
        notes = [_note(60, 0.0), _note(62, 0.5), _note(64, 1.0), _note(79, 1.5)]
        self.assertEqual(len(_remove_octave_duplicates(notes)), 4)

    def test_overlapping_harmonic_removed(self) -> None:
        notes = [_note(60, 0.0), _note(62, 0.5), _note(64, 1.0), _note(84, 1.0)]
        kept = [n["midi_note"] for n in _remove_octave_duplicates(notes)]
        self.assertEqual(kept, [60, 62, 64])


class KeyWindowTest(unittest.TestCase):
    def test_half_step_shift_between_windows_is_kept(self) -> None:
        c_major = [60, 62, 64, 65, 67, 69, 71, 72]
        notes = [_note(p, i * 0.5) for i, p in enumerate(c_major * 2)]
        notes += [_note(p + 1, 16.0 + i * 0.5) for i, p in enumerate(c_major * 2)]
        before = [n["midi_note"] for n in notes]
        self.assertEqual(_snap_to_key_by_window(notes), 0)
        self.assertEqual([n["midi_note"] for n in notes], before)


class TransposeKeyTest(unittest.TestCase):
    def test_embedded_key_signature_is_used(self) -> None:
        pm = pretty_midi.PrettyMIDI()
        pm.key_signature_changes.append(pretty_midi.KeySignature(7, 0.0))  # G major
        inst = pretty_midi.Instrument(program=0)
        for i, p in enumerate([60, 62, 64, 65, 67, 69, 71, 72]):  # 음만 보면 C major
            inst.notes.append(pretty_midi.Note(velocity=80, pitch=p, start=i * 0.5, end=i * 0.5 + 0.4))
        pm.instruments.append(inst)
        fd, path = tempfile.mkstemp(suffix=".mid")
        os.close(fd)
        try:
            pm.write(path)
            result = transpose_midi(path, "A")
            self.assertEqual((result["original_key"], result["semitones"]), ("G", 2))
            os.unlink(result["midi_path"])
        finally:
            os.unlink(path)


class EmptyMidiTest(unittest.TestCase):
    def test_empty_midi_returns_empty_list(self) -> None:
        pm = pretty_midi.PrettyMIDI()
        pm.instruments.append(pretty_midi.Instrument(program=0))
        fd, path = tempfile.mkstemp(suffix=".mid")
        os.close(fd)
        try:
            pm.write(path)
            self.assertEqual(midi_to_note_list(path), [])
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
