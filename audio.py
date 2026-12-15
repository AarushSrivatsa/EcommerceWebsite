from pathlib import Path
import gc
import re
import wave
import numpy as np
from config import PHONON_MODEL_PATH, PHONON_QUANT, PHONON_VOICE

_TTS = None
RATE = 24000
WINDOW_CHARS = 180

def _tts():
    global _TTS
    if _TTS is None:
        import ptts
        _TTS = ptts.TTS(PHONON_MODEL_PATH, lang="en", quant=PHONON_QUANT)
        if int(_TTS.sample_rate) != RATE:
            raise RuntimeError(f"Phonon sample-rate mismatch: {getattr(_TTS,'sample_rate',None)}")
    return _TTS

def _windows(text: str):
    remaining = " ".join(text.split())
    while len(remaining) > WINDOW_CHARS:
        sample = remaining[:WINDOW_CHARS]
        cut = max(sample.rfind(mark) for mark in (".", "?", "!", ",", ";", ":"))
        if cut < WINDOW_CHARS // 2:
            cut = sample.rfind(" ")
        if cut < 1:
            cut = WINDOW_CHARS - 1
        yield remaining[:cut + 1].strip()
        remaining = remaining[cut + 1:].strip()
    if remaining:
        yield remaining

def synthesize(text: str, output: Path, voice: str | None = None):
    """Write speech a short phrase at a time; never build a script-sized audio array."""
    model = _tts()
    selected_voice = voice or PHONON_VOICE
    frames = 0
    gap = np.zeros(int(RATE * 0.12), dtype=np.int16).tobytes()
    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
            if not sentence:
                continue
            for piece in _windows(sentence):
                model.set_conditions({"duration_delta": 0.0})
                audio = np.asarray(model.synth(piece, voice=selected_voice), dtype=np.float32)
                if audio.ndim != 1 or not audio.size:
                    raise RuntimeError("Phonon returned invalid audio")
                pcm = (np.clip(audio, -0.98, 0.98) * 32767).astype(np.int16)
                wav.writeframes(pcm.tobytes())
                frames += pcm.size
            wav.writeframes(gap)
            frames += len(gap) // 2
    return frames / RATE

def release():
    global _TTS
    _TTS = None
    gc.collect()

def make_ambient_loop(output: Path, seconds=60, sleep=True):
    """Generate a small, licence-free ambience loop; keep it separate from narration."""
    rate = 24000
    count = rate * seconds
    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        block = rate * 5
        for start in range(0, count, block):
            size = min(block, count - start)
            t = (np.arange(start, start + size, dtype=np.float32) / rate)
            if sleep:
                base = (
                    0.50 * np.sin(2 * np.pi * 110.0 * t)
                    + 0.32 * np.sin(2 * np.pi * 164.81 * t + 0.2)
                    + 0.18 * np.sin(2 * np.pi * 220.0 * t + 0.4)
                )
                breath = 0.88 + 0.12 * np.sin(2 * np.pi * t / 31.0)
                signal = base * breath * 0.025
            else:
                signal = (
                    0.55 * np.sin(2 * np.pi * 82.41 * t)
                    + 0.30 * np.sin(2 * np.pi * 123.47 * t + 0.3)
                    + 0.15 * np.sin(2 * np.pi * 164.81 * t + 0.6)
                ) * 0.012
            pcm = np.clip(signal, -0.95, 0.95)
            stereo = np.column_stack((pcm, pcm * 0.985))
            wav.writeframes((stereo * 32767).astype(np.int16).tobytes())

def srt_time(seconds: float):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def caption_entries(scene_rows):
    entries, cursor, number = [], 0.0, 1
    for scene in scene_rows:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", scene.narration) if s.strip()]
        weights = [max(1, len(s.split())) for s in sentences]
        total = sum(weights) or 1
        start = cursor
        for sentence, weight in zip(sentences, weights):
            duration = scene.duration * weight / total
            entries.append((number, start, start + duration, sentence))
            start += duration
            number += 1
        cursor += scene.duration
    return "\n\n".join(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{line}" for n,a,b,line in entries) + "\n"
