"""Small, deterministic procedural audio beds used by low-arousal video styles."""
from __future__ import annotations

import math
import wave
from pathlib import Path


def generate_sleep_ambient_bed(
    output_path: Path,
    duration_sec: float,
    *,
    sample_rate: int = 48_000,
) -> Path:
    """Write a quiet, slow-changing harmonic pad without external audio assets.

    Generation is chunked so a long sleep video does not require a full-duration
    waveform to be held in memory. The bed is intentionally non-rhythmic and has
    soft fades to avoid clicks or sudden starts/stops.
    """
    import numpy as np

    duration = max(8.0, float(duration_sec))
    total_frames = int(math.ceil(duration * sample_rate))
    chunk_frames = sample_rate * 4
    # Broad, stable sonorities with no percussion or sharp transients.
    chords = (
        (65.41, 98.00, 130.81),   # C
        (55.00, 82.41, 110.00),   # A minor
        (43.65, 65.41, 87.31),    # F
        (49.00, 73.42, 98.00),    # G
    )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(output_path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)

        for start in range(0, total_frames, chunk_frames):
            stop = min(total_frames, start + chunk_frames)
            indices = np.arange(start, stop, dtype=np.float64)
            seconds = indices / sample_rate
            chord_position = seconds / 32.0
            chord_index = np.floor(chord_position).astype(np.int64) % len(chords)
            within_chord = np.mod(seconds, 32.0)

            # Equal-power crossfade over the last 5 seconds of each 32-second chord.
            previous_index = (chord_index - 1) % len(chords)
            fade = np.clip((within_chord - 27.0) / 5.0, 0.0, 1.0)
            blend = (1.0 - np.cos(fade * np.pi)) * 0.5

            signal = np.zeros(stop - start, dtype=np.float64)
            for tone_index in range(3):
                current_frequency = np.take(
                    np.asarray([chord[tone_index] for chord in chords]), chord_index
                )
                previous_frequency = np.take(
                    np.asarray([chord[tone_index] for chord in chords]), previous_index
                )
                phase_current = 2.0 * np.pi * current_frequency * seconds
                phase_previous = 2.0 * np.pi * previous_frequency * seconds
                current_wave = np.sin(phase_current + tone_index * 0.17)
                previous_wave = np.sin(phase_previous + tone_index * 0.17)
                tone = previous_wave * (1.0 - blend) + current_wave * blend
                signal += tone * (0.34 / (tone_index + 1))

            # Very slow amplitude breathing. Keep the output safely below full scale.
            breathing = 0.84 + 0.08 * np.sin(2.0 * np.pi * seconds / 47.0)
            fade_in = np.clip(seconds / 8.0, 0.0, 1.0)
            fade_out = np.clip((duration - seconds) / 12.0, 0.0, 1.0)
            envelope = np.minimum(fade_in, fade_out)
            signal *= breathing * envelope * 0.055
            pcm = np.clip(signal, -0.95, 0.95)
            writer.writeframes((pcm * 32767).astype(np.int16).tobytes())

    return output_path
