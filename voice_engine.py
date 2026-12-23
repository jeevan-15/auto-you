"""Local Kokoro narration, word timings, captions, ambient music and loudness mastering."""
import json
import re
import subprocess

import numpy as np
import soundfile as sf

import config

SR = 24000


class Voice:
    def __init__(self):
        from kokoro_onnx import Kokoro
        model = config.MODEL_DIR / "kokoro-v1.0.onnx"
        voices = config.MODEL_DIR / "voices-v1.0.bin"
        if not model.exists() or not voices.exists():
            raise SystemExit(f"Voice model missing in {config.MODEL_DIR}. Run: python download_models.py")
        self.kokoro = Kokoro(str(model), str(voices))
        self.cache = {}

    def sentence(self, text: str, speed: float) -> np.ndarray:
        key = (text, round(speed, 3))
        if key not in self.cache:
            for attempt in range(3):
                try:
                    audio, rate = self.kokoro.create(text, voice=config.VOICE, speed=speed, lang=config.VOICE_LANG)
                    if rate != SR or len(audio) == 0:
                        raise RuntimeError("unexpected TTS output")
                    break
                except Exception as exc:
                    if attempt == 2:
                        raise RuntimeError(f"TTS failed on: {text[:80]!r}: {exc}") from exc
            self.cache[key] = np.asarray(audio, dtype=np.float32)
        return self.cache[key]


def split_sentences(text: str) -> list:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    out = []
    for part in parts:  # keep chunks short: better prosody and tighter caption sync
        words = part.split()
        while len(words) > 34:
            cut = next((i + 1 for i in range(30, 12, -1) if words[i].endswith((",", ";", ":"))), 26)
            out.append(" ".join(words[:cut]))
            words = words[cut:]
        out.append(" ".join(words))
    return out


def _word_weight(word: str) -> float:
    letters = len(re.sub(r"[^A-Za-z0-9]", "", word))
    digits = len(re.findall(r"\d", word))
    pause = 3.0 if word.endswith((",", ";", ":", "\u2014")) else 0.0
    return 2.0 + letters + 3.0 * digits + pause


def narrate(voice: Voice, narrations: list, speed: float) -> tuple:
    """Returns (audio, scene_spans[(start, end)], words[(start, end, text)])."""
    chunks, spans, words, position = [], [], [], 0
    for narration in narrations:
        scene_start = position / SR
        sentences = split_sentences(narration)
        for i, sentence in enumerate(sentences):
            audio = voice.sentence(sentence, speed)
            start, duration = position / SR, len(audio) / SR
            tokens = sentence.split()
            weights = np.array([_word_weight(t) for t in tokens])
            edges = start + duration * np.concatenate([[0], np.cumsum(weights) / weights.sum()])
            words.extend((float(edges[j]), float(edges[j + 1]), t) for j, t in enumerate(tokens))
            gap = config.SCENE_PAUSE if i == len(sentences) - 1 else config.SENTENCE_PAUSE
            silence = np.zeros(int(gap * SR), dtype=np.float32)
            chunks.extend([audio, silence])
            position += len(audio) + len(silence)
        spans.append((scene_start, position / SR))
    return np.concatenate(chunks), spans, words


# ------------------------------------------------------------------ captions
def _stamp(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _safe(word: str) -> str:
    return word.replace("\\", "/").replace("{", "(").replace("}", ")")


def write_ass(words: list, path) -> None:
    """Kinetic captions: small word groups, the spoken word pops in colour."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.WIDTH}
PlayResY: {config.HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{config.CAPTION_FONT},56,&H00FFF2EE,&H00FFFFFF,&H00160A07,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,120,120,66,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups, current = [], []
    for word in words:
        if current and (len(current) >= 5 or sum(len(w[2]) + 1 for w in current) + len(word[2]) > 32
                        or current[-1][2].endswith((".", "?", "!")) or word[0] - current[-1][1] > 0.2):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)
    lines = []
    for g, group in enumerate(groups):
        group_end = group[-1][1] + 0.12
        if g + 1 < len(groups):
            group_end = min(group_end, groups[g + 1][0][0])
        for i, (start, _, _) in enumerate(group):
            end = group[i + 1][0] if i + 1 < len(group) else group_end
            text = " ".join(
                (r"{\c&HFFD646&\fscx108\fscy108}" + _safe(w[2]) + r"{\r}") if j == i else _safe(w[2])
                for j, w in enumerate(group))
            lines.append(f"Dialogue: 0,{_stamp(start)},{_stamp(end)},Cap,,0,0,0,,{text}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ music
def ambient_track(seconds: float, seed: int, chapter_times: list) -> np.ndarray:
    """Original procedural pad plus soft chapter impacts, so there is no licensed music at all."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out = np.zeros(n, dtype=np.float32)
    root = 55.0 * 2 ** (int(rng.integers(0, 7)) / 12)
    progressions = [[0, -4, -7, -2], [0, 3, -2, -5], [0, -5, -3, -7], [0, 5, 3, -2]]
    progression = progressions[int(rng.integers(len(progressions)))]
    chord_len = 8.0
    for k in range(int(seconds / chord_len) + 1):
        start = int(k * chord_len * SR)
        end = min(n, start + int((chord_len + 2.0) * SR))
        if end <= start:
            break
        t = np.arange(end - start) / SR
        envelope = np.clip(t / 2.5, 0, 1) * np.clip((t[-1] - t) / 2.5, 0, 1)
        base = root * 2 ** (progression[k % len(progression)] / 12)
        for ratio, gain in ((1, 0.5), (1.5, 0.28), (2, 0.2), (2.378, 0.14), (3, 0.08)):
            freq = base * ratio
            tone = np.sin(2 * np.pi * freq * t) + np.sin(2 * np.pi * freq * 1.004 * t + 1.3)
            lfo = 0.75 + 0.25 * np.sin(2 * np.pi * rng.uniform(0.05, 0.2) * t + rng.uniform(0, 6))
            out[start:end] += (tone * lfo * envelope * gain * 0.5).astype(np.float32)
    for moment in chapter_times:
        start = int(moment * SR)
        length = min(int(1.6 * SR), n - start)
        if length > 0:
            t = np.arange(length) / SR
            boom = np.sin(2 * np.pi * (70 * t - 14 * t * t)) * np.exp(-3.2 * t)
            shimmer = rng.standard_normal(length) * np.exp(-9 * t) * 0.15
            out[start:start + length] += ((boom + shimmer) * 0.9).astype(np.float32)
    fade = np.clip(np.minimum(np.arange(n) / (2 * SR), (n - np.arange(n)) / (4 * SR)), 0, 1)
    out *= fade.astype(np.float32)
    return out / (np.abs(out).max() + 1e-9)


def _run(cmd: list) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-2000:]}")
    return result.stderr


def master(voice_audio: np.ndarray, music: np.ndarray, work) -> str:
    """Duck music under the voice, then two-pass loudness normalise to -14 LUFS."""
    sf.write(work / "voice.wav", voice_audio, SR)
    sf.write(work / "music.wav", music * 0.16, SR)
    _run(["ffmpeg", "-y", "-i", str(work / "voice.wav"), "-i", str(work / "music.wav"), "-filter_complex",
          "[0:a]highpass=f=60,acompressor=threshold=-18dB:ratio=2.5:attack=8:release=180,asplit=2[v][key];"
          "[1:a][key]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=600[m];"
          "[v][m]amix=inputs=2:duration=first:normalize=0[out]",
          "-map", "[out]", "-ar", "48000", str(work / "mix.wav")])
    target = "loudnorm=I=-14:TP=-1.5:LRA=11"
    log = _run(["ffmpeg", "-hide_banner", "-i", str(work / "mix.wav"), "-af", target + ":print_format=json",
                "-f", "null", "-"])
    stats = json.loads(log[log.rindex("{"):log.rindex("}") + 1])
    second = (f"{target}:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
              f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
              f"offset={stats['target_offset']}:linear=true")
    _run(["ffmpeg", "-y", "-i", str(work / "mix.wav"), "-af", second, "-ar", "48000", "-ac", "2",
          str(work / "normalised.wav")])
    # loudnorm can land a little off target; trim the remainder with a peak-limited gain
    log = _run(["ffmpeg", "-hide_banner", "-i", str(work / "normalised.wav"), "-af", "ebur128", "-f", "null", "-"])
    measured = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
    gain = max(-6.0, min(6.0, -14.0 - measured))
    _run(["ffmpeg", "-y", "-i", str(work / "normalised.wav"), "-af",
          f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-ar", "48000", str(work / "final_audio.wav")])
    return str(work / "final_audio.wav")
