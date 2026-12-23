"""One command: topic -> script -> voice -> animation -> master -> checks -> package."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time

import animator
import config
import script_engine
import thumbnail_gen
import trend_finder
import voice_engine


def voice_with_duration_gate(board: dict) -> tuple:
    """Guarantee the narration clears MIN_SECONDS: pace first, then add material."""
    voice = voice_engine.Voice()
    speed = config.VOICE_SPEED
    lo, hi = config.SPEED_RANGE
    for attempt in range(5):
        audio, spans, words = voice_engine.narrate(voice, [s.narration for s in board["scenes"]], speed)
        seconds = len(audio) / voice_engine.SR
        print(f"Narration pass {attempt + 1}: {seconds:.1f}s at speed {speed:.3f}")
        if config.PREFERRED_MIN_SECONDS <= seconds <= config.MAX_SECONDS:
            return audio, spans, words
        new_speed = min(hi, max(lo, speed * seconds / config.TARGET_SECONDS))
        if abs(new_speed - speed) > 0.005:
            speed = new_speed
        elif seconds < config.PREFERRED_MIN_SECONDS and board.get("llm") and attempt < 4:
            total_words = script_engine.words_in(board["scenes"])
            extra = int((config.TARGET_SECONDS - seconds) * total_words / seconds) + 40
            before = total_words
            try:
                board["scenes"] = script_engine.expand(board["llm"], board["scenes"], extra, board["outline"].title)
            except RuntimeError as exc:
                print(f"  [expansion skipped] {exc}")
                break
            print(f"Expanded script: {before} -> {script_engine.words_in(board['scenes'])} words")
        else:
            break
    if seconds >= config.MIN_SECONDS:  # slightly long or slightly under target is fine
        return audio, spans, words
    raise RuntimeError(f"Narration is only {seconds:.0f}s; refusing to ship a video under {config.MIN_SECONDS}s")


def build_timeline(board: dict, spans: list, words: list, total: float) -> tuple:
    """Cut scenes into shots on word boundaries, with frame-exact durations."""
    fps = config.FPS
    cuts = []  # (time, shot dict)
    for s, (scene, (start, end)) in enumerate(zip(board["scenes"], spans)):
        length = end - start
        shots = [sh.model_dump() for sh in scene.shots][:max(1, min(4, int(length // 5)))]
        # never hold one screen longer than ~15s: revisit ideas in a new layout
        need = max(1, int(length // 15) + (1 if length % 15 > 4 else 0))
        spare = ["quote", "orbit", "evidence", "flow", "title"]
        sentences = voice_engine.split_sentences(scene.narration)
        k = 0
        while len(shots) < need:
            layout = spare[(s + k) % len(spare)]
            base = dict(shots[k % len(shots)])
            base["layout"] = layout
            if layout == "quote":
                base["quote"] = max(sentences, key=lambda x: -abs(len(x) - 80))
            shots.append(base)
            k += 1
        starts = [w[0] for w in words if start <= w[0] < end]
        for j, shot in enumerate(shots):
            ideal = start + length * j / len(shots)
            when = start if j == 0 else min(starts, key=lambda x: abs(x - ideal))
            if cuts and when - cuts[-1][0] < 2.0:
                continue
            cuts.append((when, shot))
    total_frames = int(total * fps + 0.999)
    frames = [round(t * fps) for t, _ in cuts] + [total_frames]
    frames[0] = 0
    shots, last_layout = [], None
    for i, (_, shot) in enumerate(cuts):
        if i == 0:
            shot["layout"] = "title"
            shot["headline"] = shot.get("headline") or board["outline"].title
        elif shot["layout"] == last_layout:
            shot["layout"] = "orbit" if last_layout != "orbit" else "evidence"
        last_layout = shot["layout"]
        count = frames[i + 1] - frames[i]
        shot.update(index=i, frame_start=frames[i], frames=count, start=frames[i] / fps,
                    duration=count / fps, accent=i % 5, variant=(i // 3) % 4)
        shots.append(shot)
    chapters = []
    for (start, _), name in zip(spans, board["chapters"]):
        if not chapters or (name != chapters[-1][1] and start - chapters[-1][0] >= 20):
            chapters.append((0.0 if not chapters else start, name))
    if len(chapters) < 3:  # YouTube needs at least three, each 10s or longer
        picks = [0, len(spans) // 3, 2 * len(spans) // 3]
        chapters = [(0.0 if i == 0 else spans[i][0], board["chapters"][i] if i else "The Hook") for i in picks]
        chapters[1] = (chapters[1][0], "Going Deeper")
        chapters[2] = (chapters[2][0], "The Open Question")
    return shots, chapters


def clock(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def write_metadata(board: dict, chapters: list, duration: float) -> None:
    outline = board["outline"]
    stamps = "\n".join(f"{clock(t)} {name}" for t, name in chapters)
    sources = "\n".join(dict.fromkeys(board["sources"])) or "(add your sources before publishing)"
    tags, used = [], 0
    for tag in outline.tags:  # YouTube allows 500 characters of tags
        clean = tag.replace(",", " ").strip()
        if clean and used + len(clean) + 3 <= 480:
            tags.append(clean)
            used += len(clean) + 3
    description = f"{outline.description.strip()}\n\n{stamps}\n\nFurther reading:\n{sources}"
    description = description.replace("<", "(").replace(">", ")")[:4900]
    alternatives = "\n".join(f"- {t[:100]}" for t in outline.title_alternatives[:3])
    (config.OUTPUT_DIR / "metadata.txt").write_text(
        f"TITLE\n{outline.title[:100]}\n\nALTERNATIVE TITLES\n{alternatives}\n\n"
        f"DESCRIPTION\n{description}\n\nTAGS\n{', '.join(tags)}\n", encoding="utf-8")

    order = {"doubtful": 0, "check": 1, "solid": 2}
    claims = sorted(board["claims"], key=lambda c: order[c.confidence])
    lines = [f"- [{c.confidence.upper()}] {c.claim} {c.note}".rstrip() for c in claims]
    (config.OUTPUT_DIR / "review_before_upload.md").write_text(
        f"# Review: {outline.title}\n\nDuration {clock(duration)} | structure: {board['framework']} | "
        f"hook: {board['hook_style']}\n\n"
        "## Before you upload (5 minutes)\n"
        "1. Check every DOUBTFUL and CHECK claim below. An AI marked these, so it can miss errors too.\n"
        "2. Watch the hook and skim the rest.\n"
        "3. In YouTube Studio, answer the altered or synthetic content question honestly.\n"
        "4. Add your own opinion as a pinned comment or in the description.\n\n"
        "## Claims\n" + ("\n".join(lines) or "(automatic check unavailable: verify facts by hand)") + "\n",
        encoding="utf-8")
    script = "\n\n".join(s.narration for s in board["scenes"])
    (config.OUTPUT_DIR / "script.txt").write_text(script, encoding="utf-8")


def probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,width,height,duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def verify(path) -> float:
    info = probe(path)
    duration = float(info["format"]["duration"])
    video = [s for s in info["streams"] if s["codec_type"] == "video"]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if not video or not audio:
        raise RuntimeError("Final file is missing a video or audio stream")
    if (video[0]["width"], video[0]["height"]) != (config.WIDTH, config.HEIGHT):
        raise RuntimeError("Final video has the wrong resolution")
    if min(float(video[0]["duration"]), float(audio[0]["duration"])) < config.MIN_SECONDS:
        raise RuntimeError(f"Final video is {duration:.1f}s, below the {config.MIN_SECONDS}s floor")
    return duration


def run(board: dict, history: dict, save_history: bool) -> None:
    started = time.time()
    shutil.rmtree(config.WORK_DIR, ignore_errors=True)
    config.WORK_DIR.mkdir(parents=True)
    config.OUTPUT_DIR.mkdir(exist_ok=True)

    audio, spans, words = voice_with_duration_gate(board)
    total = len(audio) / voice_engine.SR
    shots, chapters = build_timeline(board, spans, words, total)
    voice_engine.write_ass(words, config.WORK_DIR / "subs.ass")
    seed = int(hashlib.sha256(board["outline"].title.encode()).hexdigest()[:8], 16)
    music = voice_engine.ambient_track(total, seed, [t for t, _ in chapters])
    mixed = voice_engine.master(audio, music, config.WORK_DIR)
    silent = animator.render_video(shots, chapters, total, config.WORK_DIR)

    final = config.OUTPUT_DIR / "final_video.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", mixed, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)],
                   check=True)
    duration = verify(final)
    thumbnail_gen.make_thumbnail(board["outline"].thumbnail_text, board["outline"].thumbnail_accent_word,
                                 len(history["videos"]), seed, config.OUTPUT_DIR / "thumbnail.png")
    write_metadata(board, chapters, duration)
    if save_history:
        topic = board["topic"]
        trend_finder.add_to_history(history, {
            "title": board["outline"].title, "slug": trend_finder.slugify(topic.title),
            "core_subject": topic.core_subject, "angle": topic.angle,
            "framework": board["framework"], "hook_style": board["hook_style"],
            "duration_seconds": round(duration)})
    print(f"\nDONE: {final} ({clock(duration)}, {final.stat().st_size / 1e6:.0f} MB) "
          f"in {(time.time() - started) / 60:.1f} min")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default=os.environ.get("CUSTOM_TOPIC", ""))
    parser.add_argument("--tone", default=os.environ.get("TONE_OVERRIDE", ""))
    parser.add_argument("--take", default=os.environ.get("YOUR_TAKE", ""))
    parser.add_argument("--selftest", action="store_true", help="render a sample video without Gemini")
    args = parser.parse_args()
    history = trend_finder.load_history()
    if args.selftest:
        import selftest
        run(selftest.sample_board(), history, save_history=False)
    else:
        board = script_engine.build_storyboard(history, args.topic.strip(), args.tone.strip(), args.take.strip())
        run(board, history, save_history=True)


if __name__ == "__main__":
    main()
