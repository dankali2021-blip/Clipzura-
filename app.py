#!/usr/bin/env python3
"""ClipZura local clip maker. Binds only to localhost; media stays on this machine."""
from __future__ import annotations

import cgi
import errno
import hashlib
import secrets
import sys
import json
import os
import re
import random
import shutil
import subprocess
import threading
import uuid
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from selection import chapter_segments, scene_segments, moment_segments, rank_segments, choose_segments, preserve_payoff_tail
import automation
import studio_jobs
import local_ai
import reference_ai
import gemini_story
import claude_clips
from source_captions import public_caption_words
WORKSPACE = ROOT.parent
TOOLS = WORKSPACE / ".video-tools" / "bin"
PYTHON = Path(sys.executable)
_LEGACY_FFMPEG = WORKSPACE / "clipzure-2026-11-18" / "bin" / "ffmpeg"
FFMPEG = _LEGACY_FFMPEG if _LEGACY_FFMPEG.exists() else Path(shutil.which("ffmpeg") or "/missing/ffmpeg")
MODEL = WORKSPACE / "clipzure-2026-11-18" / "turbo-model"
YTDLP = ROOT / "yt-dlp_macos" if (ROOT / "yt-dlp_macos").exists() else Path(shutil.which("yt-dlp") or "/missing/yt-dlp")
DENO = ROOT / "deno" if (ROOT / "deno").exists() else Path(shutil.which("deno") or "/missing/deno")
JOBS = ROOT / "jobs"
JOBS.mkdir(exist_ok=True)
MAX_UPLOAD = 512 * 1024 * 1024
STATES: dict[str, dict] = {}
LOCK = threading.Lock()
AUTOMATION_NONCE = secrets.token_urlsafe(32)
GEMINI_SESSION_KEY = ''


def gemini_api_key():
    return GEMINI_SESSION_KEY or os.environ.get('GEMINI_API_KEY', '').strip()


def run(args, *, timeout=None, capture=True):
    return subprocess.run(args, check=True, timeout=timeout, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          stderr=subprocess.PIPE if capture else subprocess.DEVNULL)


def local_model():
    from faster_whisper import WhisperModel
    return WhisperModel(str(MODEL) if MODEL.exists() else "small", device="cpu", compute_type="int8", cpu_threads=6)


def stamp(t: float) -> str:
    ms = round(max(0, t) * 1000)
    h, ms = divmod(ms, 3_600_000); m, ms = divmod(ms, 60_000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def ass_stamp(t: float) -> str:
    cs = round(max(0, t) * 100)
    h, cs = divmod(cs, 360_000); m, cs = divmod(cs, 6_000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def escape_ass(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace(":", " ").replace("'", "’")


def make_captions(words, out: Path, style: str, hook: str, length: float):
    accent = "&H0000E7FF&" if style == "pop" else "&H00FFFFFF&"
    story_words = style == 'story'
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial Black,63,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,2,2,75,75,260,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows, srt = [], []
    if hook.strip():
        h = escape_ass(hook.strip().upper())[:56]
        rows.append(f"Dialogue: 2,0:00:00.00,{ass_stamp(min(3.2,length))},Caption,,0,0,0,,{{\\an8\\pos(540,235)\\fs58\\bord5\\1c{accent}}}{h}")
    groups, group = [], []
    for w in words:
        if group and (len(group) >= (1 if story_words else 5) or len(" ".join(x["text"] for x in group + [w])) > (15 if story_words else 28) or w["start"] - group[-1]["end"] > .52):
            groups.append(group); group = []
        group.append(w)
        if w["text"].endswith((".", "?", "!")):
            groups.append(group); group = []
    if group: groups.append(group)
    emphasis = {'shadow': '&H00FFD651&', 'shadows': '&H00FFD651&',
                'waved': '&H004AD5FF&', 'open': '&H004AD5FF&',
                'never': '&H005959FF&', 'nobody': '&H005959FF&'}
    for index, g in enumerate(groups):
        start = max(0, g[0]["start"]); end = min(length, max(g[-1]["end"], start + (.08 if story_words else .20)))
        if story_words and index + 1 < len(groups):
            end = min(end, groups[index + 1][0]["start"])
        if end <= start: continue
        line = " ".join(escape_ass(w["text"]).upper() for w in g)
        font_size = min(112, max(64, int(900 / max(1, len(line) * .68))))
        placement = rf'\an5\pos(540,1260)\fs{font_size}\bord8\shad3' if story_words else r'\an2\pos(540,1530)'
        ink = emphasis.get(re.sub(r'[^a-z]', '', line.lower()), accent) if story_words else accent
        if style == 'karaoke':
            for active, word in enumerate(g):
                stop = g[active+1]['start'] if active+1 < len(g) else end
                if stop <= word['start']: continue
                highlighted = ' '.join((r'{\1c&H0000E7FF&\fscx110\fscy110}' if j == active else r'{\1c&H00FFFFFF&\fscx100\fscy100}') + escape_ass(w['text']).upper() for j,w in enumerate(g))
                rows.append(f"Dialogue: 1,{ass_stamp(word['start'])},{ass_stamp(stop)},Caption,,0,0,0,,{{{placement}}}{highlighted}")
        if style != 'karaoke':
            rows.append(f"Dialogue: 1,{ass_stamp(start)},{ass_stamp(end)},Caption,,0,0,0,,{{{placement}\\1c{ink}}}{line}")
        srt.append(f"{len(srt)+1}\n{stamp(start)} --> {stamp(end)}\n" + " ".join(w["text"] for w in g) + "\n")
    assfile = out.with_suffix(".ass")
    assfile.write_text(header + "\n".join(rows), encoding="utf-8")
    out.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")
    return assfile


def picture_crop(media: Path, start: float = 0) -> str:
    """Detect stable existing black margins, preserving changing picture edges."""
    try:
        result = run([str(FFMPEG), "-hide_banner", "-ss", str(start), "-i", str(media), "-t", "8",
                      "-vf", "fps=1,cropdetect=24:2:0", "-an", "-f", "null", "-"], timeout=30)
        crops = re.findall(rb"crop=(\d+:\d+:\d+:\d+)", result.stderr)
        if crops:
            crop, n = Counter(crops).most_common(1)[0]
            if n >= 3 and n >= len(crops) * .6:
                return "crop=" + crop.decode() + ","
    except (subprocess.SubprocessError, OSError):
        pass
    return ""


def video_filter(assfile: Path | None = None, framing: str = "fill", crop: str = "") -> str:
    # Fill the vertical screen without stretching; fit preserves the source edges.
    # Sharpen only the picture, before margins and captions, to avoid text halos.
    sharpen = "unsharp=5:5:0.45:5:5:0"
    if framing == "black":
        base = (f"[0:v]{crop}scale=1080:1320:force_original_aspect_ratio=decrease:flags=lanczos,{sharpen},"
                "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")
    elif framing == "fill":
        base = f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,{sharpen},setsar=1"
    else:
        base = ("[0:v]split=2[bg][fg];"
            "[bg]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=16:4,eq=brightness=-0.26,scale=1080:1920[back];"
            f"[fg]scale=1080:1480:force_original_aspect_ratio=decrease:flags=lanczos,{sharpen}[front];"
            "[back][front]overlay=(W-w)/2:(H-h)/2,setsar=1")
    if assfile is not None:
        if framing != "black":
            base += ",drawbox=x=45:y=1462:w=990:h=154:color=black@0.62:t=fill"
        base += f",ass='{assfile}'"
    return base + "[v]"


def analyze_and_render(media: Path, target: Path, *, style: str, hook: str, length: int):
    model = local_model()
    segments, _ = model.transcribe(str(media), language="en", word_timestamps=True,
                                   vad_filter=True, beam_size=5, condition_on_previous_text=False)
    words = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text and w.end > w.start:
                words.append({"start": float(w.start), "end": float(w.end), "text": text})
    assfile = make_captions(words, target, style, hook, length)
    ff = str(FFMPEG)
    vf = video_filter(assfile if style != "none" else None)
    run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(media), "-t", str(length),
         "-filter_complex", vf, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast",
         "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(target)], timeout=600)
    assfile.unlink(missing_ok=True)
    return words


def validate_link(raw: str) -> str:
    try: u = urlparse(raw.strip())
    except Exception as err: raise ValueError("That link doesn't look valid yet.") from err
    host = (u.hostname or "").lower().rstrip(".")
    allowed = ("youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com", "twitch.tv", "www.twitch.tv",
               "m.twitch.tv", "clips.twitch.tv", "drive.google.com", "docs.google.com")
    if u.scheme != "https" or host not in allowed:
        raise ValueError("Use an HTTPS YouTube, Twitch, or public Google Drive video link.")
    parts = [part.lower() for part in u.path.split('/') if part]
    if host in ('twitch.tv', 'www.twitch.tv', 'm.twitch.tv') and len(parts) == 2 and parts[1] in ('clips', 'videos'):
        raise ValueError('That is a Twitch page listing clips or videos. Open one clip or past broadcast and copy its individual link instead.')
    if host.endswith("google.com") and not ("drive.google.com" in host or "docs.google.com" in host):
        raise ValueError("Only public Google Drive video links are supported from Google.")
    return raw.strip()


def yt_dlp_options(link: str, *, download: bool = False, **overrides) -> dict:
    """Build yt-dlp options, with a YouTube embedded-player fallback.

    YouTube's default player can return an UNPLAYABLE response even for public
    videos. The embedded web player often exposes the same public video when
    embedding is allowed. Keep Twitch and Drive on yt-dlp's normal clients.
    """
    options = {"quiet": True, "no_warnings": True, "noplaylist": True,
               "socket_timeout": 20 if not download else 30}
    if (urlparse(link).hostname or "").lower().removeprefix("www.") in ("youtube.com", "m.youtube.com", "youtu.be"):
        options["extractor_args"] = {"youtube": {"player_client": ["default", "web_embedded"]}}
    options.update(overrides)
    return options


def yt_dlp_command(link: str, *args: str) -> list[str]:
    command = [str(YTDLP), "--quiet", "--no-warnings", "--no-playlist", *args]
    if DENO.is_file():
        command.extend(("--js-runtimes", f"deno:{DENO}"))
    if (urlparse(link).hostname or "").lower().removeprefix("www.") in ("youtube.com", "m.youtube.com", "youtu.be"):
        command.extend(("--extractor-args", "youtube:player_client=default,web_embedded"))
    return command + [link]


def processing_error(error: Exception) -> str:
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "Your Mac is out of storage. Free some space, then try again."
    if isinstance(error, subprocess.CalledProcessError) and shutil.disk_usage(ROOT).free < 1024**3:
        return "Your Mac has less than 1 GB free, so video conversion may have failed from low storage. Free at least 5 GB, then retry."
    if isinstance(error, subprocess.TimeoutExpired):
        return "Processing took too long. Try again, or upload the video file from your computer."
    if isinstance(error, subprocess.CalledProcessError):
        detail = (error.stderr or b"")
        if isinstance(detail, bytes): detail = detail.decode("utf-8", "replace")
        detail = detail.lower()
        if "no space left on device" in detail or "disk full" in detail:
            return "Your Mac is out of storage. Free some space, then try again."
        if "confirm you’re not a bot" in detail or "confirm you're not a bot" in detail or "sign in to confirm you" in detail:
            return "YouTube asked for a sign-in to verify this download isn't automated. Upload the video file if you have permission, or try another link."
        if "not available" in detail or "unplayable" in detail or "requested format" in detail:
            return "YouTube couldn't provide a downloadable video for this link. It may still play in your browser. Try another link or upload the video file from your computer."
        if any(x in detail for x in ("sign in", "login", "private video", "age-restricted")):
            return "This video requires account access or has viewing restrictions. Use another public video or upload a video file you can access."
        if any(x in detail for x in ("timed out", "unable to download", "connection", "http error")):
            return "The video service couldn't be reached or refused the download. Try again, or upload the video file from your computer."
        return "The video couldn't be processed. Try another link or upload a video file. The technical details are saved in this batch's error log."
    return (str(error).strip() or "Something went wrong while making the clips.")[:500]


def extract_video_info(link: str) -> dict:
    result = subprocess.run(yt_dlp_command(link, "--dump-single-json", "--skip-download", "--socket-timeout", "25"),
                            check=True, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return json.loads(result.stdout.decode("utf-8", "replace"))


def download_video_section(link: str, job: Path, index: int, start: float, end: float) -> Path:
    prefix = f"source-{index:02}"
    template = str(job / f"{prefix}.%(ext)s")
    command = yt_dlp_command(link, "--format", "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best", "--download-sections",
        f"*{start:.3f}-{end:.3f}", "--force-keyframes-at-cuts", "--merge-output-format", "mp4",
        "--ffmpeg-location", str(FFMPEG), "--output", template, "--socket-timeout", "30", "--retries", "2")
    subprocess.run(command, check=True, timeout=1800, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    actual = [p for p in job.glob(f"{prefix}.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not actual:
        raise ValueError("The video link opened, but no video section could be downloaded. Try another public VOD or upload an MP4.")
    return actual[0]


def ffmpeg_duration(path: Path) -> float:
    p = subprocess.run([str(FFMPEG), "-hide_banner", "-i", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    found = re.search(rb"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
    if not found: raise ValueError("I couldn't read the video's duration.")
    h, m, s = found.groups(); return int(h)*3600 + int(m)*60 + float(s)


def setstate(job_id, **updates):
    with LOCK:
        current = STATES.setdefault(job_id, {})
        message = updates.get('message', '').lower()
        progress = updates.get('progress')
        if updates.get('status') == 'done': progress = 100
        elif 'checking the video' in message: progress = 3
        elif 'downloading a small' in message: progress = 8
        elif 'reading the full dialogue' in message: progress = 15
        elif 'scene transitions' in message: progress = 45
        elif 'saved full-video' in message: progress = 50
        elif 'claude is reviewing' in message: progress = 53
        elif 'preparing complete' in message: progress = 58
        elif 'gemini is checking' in message: progress = 96
        if progress is not None: updates['progress'] = max(current.get('progress', 0), progress)
        current.update(updates)
        (JOBS / job_id / "state.json").write_text(json.dumps(STATES[job_id], indent=2))


def suggest_post_copy(title: str, words: list, hook: str = "") -> dict:
    """Make local posting drafts from the actual clip speech and source title."""
    speech = " ".join(w["text"] for w in words).strip()
    sentences = re.split(r"(?<=[.!?])\s+", speech)
    excerpt = next((s for s in sentences if 12 <= len(s) <= 150), "")
    description = f'“{excerpt}”' if excerpt else "A moment from " + title[:120]
    if hook.strip():
        description = hook.strip() + "\n\n" + description
    tags = []
    # Creator and game tags require an explicit match in the source title.
    for pattern, tag in (
        (r"\b(jynxzi|jynxi)\b", "Jynxzi"), (r"\blacy\b", "Lacy"),
        (r"\b(stable\s*ronaldo|stableronaldo)\b", "StableRonaldo"),
        (r"\btypical\s*gamer\b", "TypicalGamer"),
        (r"\bjoe\s*bartolozzi\b", "JoeBartolozzi"),
        (r"\bbugs\s*bunny\b", "BugsBunny"),
        (r"\blooney\s*tunes\b", "LooneyTunes"),
        (r"\bclassic\s*(animated\s*)?cartoon", "ClassicCartoons"),
        (r"\bfortnite\b", "Fortnite"), (r"\bgta\s*(6|vi)\b", "GTA6"),
        (r"\bgta\b|grand theft auto", "GTA"),
        (r"\bminecraft\b", "Minecraft"), (r"\b(rainbow six|r6|siege)\b", "RainbowSixSiege"),
    ):
        if re.search(pattern, title, re.I):
            tags.append("#" + tag)
    tags.extend(("#Clips", "#Shorts"))
    return {"description": description, "hashtags": tags[:6]}


def with_post_copy(state: dict, job_id: str) -> dict:
    """Also support finished batches made before posting drafts were added."""
    result = dict(state)
    result["clips"] = []
    for clip in state.get("clips", []):
        item = dict(clip)
        if "description" not in item:
            subtitle = JOBS / job_id / Path(item.get("srt", "missing.srt")).name
            text = subtitle.read_text(encoding="utf-8") if subtitle.is_file() else ""
            lines = [line.strip() for line in text.splitlines()
                     if line.strip() and not line.strip().isdigit() and "-->" not in line]
            item.update(suggest_post_copy(state.get("title") or "your video",
                                         [{"text": line} for line in lines]))
        result["clips"].append(item)
    return result


def moment_score(raw: float | None) -> int | None:
    """Display a bounded selection heuristic, not a prediction of views."""
    if raw is None:
        return None
    return max(1, min(100, round(15 + 4 * float(raw))))


def local_dashboard() -> dict:
    batches = clips = 0
    for statefile in JOBS.glob('*/state.json'):
        try:
            state = json.loads(statefile.read_text())
        except (OSError, ValueError):
            continue
        if state.get('status') == 'done':
            batches += 1
            clips += len(state.get('clips', []))
    return {'batches': batches, 'clips': clips, 'studio_videos': sum(j.get('status') == 'done' for j in studio_jobs.list_jobs())}


def plan_clip_windows(total: float, count: int, length: int | None, *, series=False,
                      series_start=0.0, sample_extra=False, rng=None):
    """Plan independent lengths, or consecutive variable-length series parts."""
    rng = rng or random
    n = min(12, count * 2) if sample_extra and not series else count
    lengths = rng.sample(range(15, 121), n) if length is None else [length] * n
    if series and series_start >= total:
        raise ValueError("The series start is past the end of this video.")
    if not series and total <= min(lengths):
        return [(0.0, total)]
    windows, cursor = [], series_start
    for i, seconds in enumerate(lengths):
        if series:
            start = cursor
        else:
            room = max(0.0, total - seconds)
            start = room * ((i + .5) / n if sample_extra else i / max(1, n - 1))
        end = min(total, start + seconds)
        if end <= start: break
        windows.append((start, end))
        if series: cursor = end
    return windows


def natural_clip_end(words: list, pauses: list, scenes: list, target: float,
                     available: float, source_ended: bool) -> float | None:
    """Find an audible/visual break after the target, without cutting through speech.

    None asks the caller for more footage rather than forcing a timer cutoff.
    """
    candidates = []
    for i, word in enumerate(words):
        end = word["end"]
        next_start = words[i + 1]["start"] if i + 1 < len(words) else available
        gap = next_start - end
        sentence = bool(re.search(r'[.!?]["\'’”]*$', word["text"]))
        if gap >= 1.2 or (sentence and gap >= .65):
            cut = min(end + .45, next_start)
            if cut >= target and cut <= available - .5:
                candidates.append(cut)
    for start, end in pauses:
        cut = max(target, start + .5)
        if cut <= end - .3 and cut <= available - .5:
            candidates.append(cut)
    # Scene changes are useful for action/music; don't cut an ongoing line.
    for cut in scenes:
        if cut >= target and cut <= available - .5 and not any(
                w["start"] - .25 < cut < w["end"] + .35 for w in words):
            candidates.append(cut)
    candidates = [cut for cut in candidates if not any(
        w["start"] < cut < w["end"] + .15 for w in words)]
    if candidates:
        return min(candidates)
    return available if source_ended else None


def moment_breaks(media: Path):
    """Measure quiet intervals and strong scene changes on a small analysis frame."""
    result = run([str(FFMPEG), "-hide_banner", "-i", str(media),
                  "-vf", "scale=320:-2,select='gt(scene,0.4)',showinfo",
                  "-af", "silencedetect=noise=-35dB:d=1.2", "-f", "null", "-"], timeout=180)
    log = result.stderr.decode("utf-8", "replace")
    pauses, start = [], None
    for kind, value in re.findall(r"silence_(start|end):\s*([0-9.]+)", log):
        if kind == "start": start = float(value)
        elif start is not None:
            pauses.append((start, float(value))); start = None
    if start is not None: pauses.append((start, ffmpeg_duration(media)))
    scenes = [float(t) for t in re.findall(r"pts_time:([0-9.]+)", log)]
    try:
        from scene_tools import adaptive_scene_times
        detected = adaptive_scene_times(media)
        if detected: scenes = detected
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        pass  # Keep FFmpeg scene detection when the optional tool is unavailable.
    return pauses, scenes


def transcript_words(media: Path, model) -> list:
    segments, _ = model.transcribe(str(media), language="en", word_timestamps=True,
                                   vad_filter=True, beam_size=5, condition_on_previous_text=False)
    return [{"start": float(w.start), "end": float(w.end), "text": w.word.strip()}
            for seg in segments if getattr(seg, "no_speech_prob", 0) < .8
            for w in (seg.words or []) if w.word.strip() and w.end > w.start]


def source_timeline(job_id: str, job: Path, uploaded: Path | None, link: str, info: dict, model=None):
    """Scan the full source once; cache only local analysis, never random excerpts."""
    if uploaded:
        digest = hashlib.sha256()
        with uploaded.open('rb') as source:
            for block in iter(lambda: source.read(1024 * 1024), b''): digest.update(block)
        identity = 'upload:' + digest.hexdigest()
    else:
        identity = str(info.get('extractor_key', 'link')) + ':' + str(info.get('id') or link)
    cache = ROOT / 'analysis-cache'; cache.mkdir(exist_ok=True)
    key = hashlib.sha256(('scene-v1:' + identity).encode()).hexdigest()[:32]
    statefile = cache / (key + '.json')
    if statefile.is_file():
        timeline = json.loads(statefile.read_text())
        if not uploaded and not timeline.get('caption_source', '').startswith('YouTube'):
            supplied, label = public_caption_words(info)
            if supplied:
                timeline.update(words=supplied, caption_source=label)
                statefile.write_text(json.dumps(timeline))
        setstate(job_id, message="Using the saved full-video scene scan…")
        return timeline, identity
    analysis = uploaded
    if not analysis:
        setstate(job_id, message="Downloading a small analysis copy of the full video…")
        command = yt_dlp_command(link, '--format', 'bestvideo[height<=360]+bestaudio/best[height<=480]/best',
            '--merge-output-format', 'mp4', '--ffmpeg-location', str(FFMPEG),
            '--output', str(job / 'analysis.%(ext)s'), '--socket-timeout', '30', '--retries', '2')
        subprocess.run(command, check=True, timeout=1800, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        analysis = next((p for p in job.glob('analysis.*') if p.suffix in ('.mp4', '.mkv', '.webm', '.mov')), None)
        if analysis is None: raise ValueError('Could not download the full-video analysis copy.')
    setstate(job_id, message="Reading the full dialogue to find beginnings and endings…")
    words, caption_source = public_caption_words(info) if not uploaded else ([], 'Local speech recognition')
    if not words: words = transcript_words(analysis, model or local_model())
    setstate(job_id, message="Finding scene transitions across the full video…")
    result = run([str(FFMPEG), '-hide_banner', '-i', str(analysis),
                  '-vf', "scale=320:-2,blackdetect=d=0.25:pix_th=0.10,select='gt(scene,0.3)',showinfo",
                  '-af', 'silencedetect=noise=-32dB:d=0.8', '-f', 'null', '-'], timeout=1800)
    log = result.stderr.decode('utf-8', 'replace')
    total = ffmpeg_duration(analysis)
    pauses, start = [], None
    for kind, value in re.findall(r'silence_(start|end):\s*([0-9.]+)', log):
        if kind == 'start': start = float(value)
        elif start is not None:
            pauses.append((start, float(value))); start = None
    if start is not None: pauses.append((start, total))
    timeline = dict(words=words, caption_source=caption_source, pauses=pauses,
                    scenes=[float(t) for t in re.findall(r'pts_time:([0-9.]+)', log)],
                    blacks=[(float(s), float(e)) for s, e in re.findall(r'black_start:([0-9.]+) black_end:([0-9.]+)', log)],
                    duration=total)
    temporary = statefile.with_name(key + '-' + job_id + '.tmp')
    temporary.write_text(json.dumps(timeline)); temporary.replace(statefile)
    if not uploaded: analysis.unlink(missing_ok=True)
    return timeline, identity


def prepare_complete_clips(job_id, job, uploaded, link, info, title, count, cliplen, series, series_start, whole_chapters=False, use_claude=False):
    timeline, identity = source_timeline(job_id, job, uploaded, link, info)
    total = min(float(info.get('duration') or timeline['duration']), timeline['duration'])
    words, scenes = timeline['words'], timeline['scenes']
    chapters = chapter_segments(info.get('chapters'), total)
    cartoon = bool(re.search(r'looney|cartoon|\bbugs\b|\bdaffy\b|\bporky\b', title, re.I))
    if not whole_chapters:
        candidates = moment_segments(words, timeline['pauses'], scenes, timeline['blacks'], total, chapters,
                                     max_seconds=120 if cliplen is None else min(180, max(20, cliplen * 1.25)))
    elif chapters and (cartoon or whole_chapters):
        candidates = chapters
    elif cartoon and total <= 900:
        # An individual classic short is already a complete story. Don't turn
        # its final punchline into a standalone excerpt just to hit a timer.
        candidates = [dict(start=0, end=total, label=title,
                           boundary='Whole cartoon source', confidence=1.0)]
    else:
        candidates = scene_segments(words, timeline['pauses'], scenes, timeline['blacks'], total)
    if not candidates:
        raise ValueError('No suitable moments with natural breaks were found at this length. Try another source or select Whole chapters.')
    # Refuse to label hours of an unbroken stream as a short, complete scene.
    candidates = [c for c in candidates if c['end'] - c['start'] <= 1800]
    if not candidates:
        raise ValueError('This source has no reliable scene boundaries. Try a chaptered video or turn off Complete scenes for timed clips.')
    ranked = rank_segments(candidates, words, scenes, total)
    selector = 'ClipZura'
    selector_note = ''
    if use_claude and not series and not whole_chapters:
        setstate(job_id, message='Claude is reviewing candidate moments…')
        try:
            ranked = claude_clips.rank_candidates(ranked, words, title=title, count=count)
            selector = 'Claude + ClipZura'
        except ValueError as exc:
            selector_note = str(exc) + ' ClipZura selected the moments locally instead.'
    elif use_claude:
        selector_note = 'Series and whole chapters use their original order; Claude ranking was skipped.'
    setstate(job_id, selector=selector, selector_note=selector_note)
    targets = random.sample(range(15, 121), count) if cliplen is None else [cliplen] * count
    selected = choose_segments(ranked, count, targets, series=series, series_start=series_start,
                               prefer_length=not whole_chapters)
    if not selected: raise ValueError('The series start is past the end of this video.')
    if not series and not whole_chapters:
        selected = preserve_payoff_tail(selected, ranked, words, total)
    (job / 'selection.json').write_text(json.dumps(dict(source_id=identity, selector=selector, selector_note=selector_note, candidates=ranked, selected=selected), indent=2))
    clips, sources = [], []
    for i, chosen in enumerate(selected, 1):
        start, end = chosen['start'], chosen['end']
        setstate(job_id, message=f"Preparing complete segment {i} of {len(selected)}…")
        if uploaded:
            src, trim_start = uploaded, start
        else:
            src, trim_start = download_video_section(link, job, i, start, end), 0
            sources.append(src)
        duration = min(end - start, ffmpeg_duration(src) - trim_start)
        if duration < end - start - .5:
            raise ValueError('The source download ended before the selected segment finished. Try again or upload the full video.')
        relative_words = [dict(start=max(0, w['start']-start), end=min(duration, w['end']-start), text=w['text'])
                          for w in words if start <= w['start'] and w['end'] <= start + duration]
        clips.append(dict(src=src, trim_start=trim_start, words=relative_words, duration=duration,
                          source_start=start, source_end=start+duration, source_id=identity,
                          segment_title=chosen['label'], boundary=chosen['boundary'], score=chosen['score'],
                          caption_source=timeline.get('caption_source', 'Local speech recognition'),
                          claude_description=chosen.get('claude_description'),
                          claude_hashtags=chosen.get('claude_hashtags')))
    return clips, sources


def tighten_clip(clip, directory):
    """Remove only long transcript gaps, keeping padding around speech."""
    words = clip['words']
    if not words:
        return clip
    duration = clip['duration']
    cuts = []
    previous = 0.0
    for word in words:
        if word['start'] - previous > 1.2:
            cuts.append((previous + .25, word['start'] - .25))
        previous = max(previous, word['end'])
    if duration - previous > 1.2:
        cuts.append((previous + .25, duration))
    if not cuts:
        return clip
    spans, cursor = [], 0.0
    for start, end in cuts:
        if start > cursor: spans.append((cursor, start))
        cursor = end
    if cursor < duration: spans.append((cursor, duration))
    offset = clip.get('trim_start', 0)
    filters = []
    for i, (start, end) in enumerate(spans):
        filters.append(f'[0:v]trim=start={offset+start}:end={offset+end},setpts=PTS-STARTPTS[v{i}]')
        filters.append(f'[0:a]atrim=start={offset+start}:end={offset+end},asetpts=PTS-STARTPTS[a{i}]')
    filters.append(''.join(f'[v{i}][a{i}]' for i in range(len(spans))) + f'concat=n={len(spans)}:v=1:a=1[v][a]')
    target = directory / ('tight-' + uuid.uuid4().hex[:8] + '.mp4')
    run([str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error', '-i', str(clip['src']),
         '-filter_complex', ';'.join(filters), '-map', '[v]', '-map', '[a]',
         '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', '-c:a', 'aac', str(target)], timeout=600)
    def mapped(t):
        return t - sum(max(0, min(t, end)-start) for start, end in cuts if t > start)
    return dict(clip, src=target, trim_start=0,
                duration=sum(b-a for a,b in spans),
                words=[dict(w, start=mapped(w['start']), end=mapped(w['end'])) for w in words],
                removed_silence=round(sum(b-a for a,b in cuts), 2))


def render_clip(clip, out: Path, style="clean", hook="", framing="black"):
    ass = make_captions(clip["words"], out, style, hook, clip["duration"])
    vf = video_filter(ass if style != "none" else None, framing,
                      picture_crop(clip["src"], clip.get("trim_start", 0)) if framing == "black" else "")
    run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-ss", str(clip.get("trim_start", 0)), "-i", str(clip["src"]), "-t", str(clip["duration"]),
         "-filter_complex", vf, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)], timeout=max(600, int(clip["duration"] * 12)))
    ass.unlink(missing_ok=True)


def evaluate_exported_clips(job_id, job, clips, enabled, title):
    import ai_evaluation
    for index, clip in enumerate(clips):
        clip['evaluation'] = dict(kind='local', score=clip.get('moment_score'),
                                  reason='Local selection estimate. AI evaluation was not enabled.')
        if not enabled: continue
        proxy = job / ('review-' + uuid.uuid4().hex[:8] + '.mp4')
        try:
            if not gemini_api_key(): raise ValueError('Gemini is not connected.')
            setstate(job_id, message=f'AI evaluating video and audio · {index+1} of {len(clips)}…', progress=95)
            duration=ffmpeg_duration(job / clip['name'])
            run([str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error', '-i', str(job / clip['name']),
                 '-vf', 'scale=540:-2,fps=2', '-c:v', 'libx264', '-preset', 'fast', '-crf', '25',
                 '-c:a', 'aac', '-b:a', '64k', '-movflags', '+faststart', str(proxy)], timeout=180)
            transcript=(job / clip['srt']).read_text() if clip.get('srt') else ''
            clip['evaluation']=ai_evaluation.evaluate(proxy, transcript, duration, gemini_api_key(), title)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            clip['evaluation']['reason']='AI evaluation failed: ' + str(exc)[:350] + ' Showing local estimate.'
        finally:
            proxy.unlink(missing_ok=True)
    clips.sort(key=lambda c:(c['evaluation']['kind']=='ai', c['evaluation'].get('score') or 0), reverse=True)
    for rank, clip in enumerate(clips,1): clip['evaluation']['rank']=rank
    return 'AI evaluations rank successful reviews first; local estimates are labeled separately. Part numbers retain the original story order.'


def review_clip_frames(job_id, job, clips):
    key = gemini_api_key()
    if not key:
        return 'Gemini review needs a Gemini API key in the ClipZura server environment.'
    from gemini_clip_review import review_clips

    setstate(job_id, message='Gemini is checking sample frames for framing and caption readability…')
    try:
        samples = []
        for index, clip in enumerate(clips):
            frames = []
            for fraction in (.12, .5, .88):
                image = run([str(FFMPEG), '-hide_banner', '-loglevel', 'error', '-ss', str(clip['seconds'] * fraction),
                             '-i', str(job / clip['name']), '-frames:v', '1', '-vf', 'scale=360:-2',
                             '-c:v', 'mjpeg', '-q:v', '5', '-f', 'image2pipe', 'pipe:1'], timeout=20).stdout
                if image:
                    frames.append(image)
            if frames:
                samples.append(dict(id=str(index), frames=frames))
        if not samples:
            return 'Gemini review skipped because sample frames could not be read.'
        for review in review_clips(samples, key)['clips']:
            clips[int(review['id'])]['visual_review'] = review
        return 'Gemini reviewed sample frames for framing and caption readability.'
    except (ValueError, OSError, subprocess.SubprocessError):
        return 'Gemini review was unavailable. Your exported clips are ready to preview.'


def process_job(job_id: str, form: dict, uploaded: Path | None):
    job = JOBS / job_id; job.mkdir(parents=True, exist_ok=True)
    try:
        if shutil.disk_usage(ROOT).free < 2 * 1024**3:
            raise ValueError('Not enough free storage to start a video batch. Free at least 5 GB on this Mac, then retry.')
        random_count = str(form.get("count", 3)) == "random"
        random_length = str(form.get("length", 20)) == "random"
        count = random.randint(1, 6) if random_count else min(6, max(1, int(form.get("count", 3))))
        cliplen = None if random_length else min(180, max(10, int(form.get("length", 20))))
        complete_scenes = str(form.get("complete_scenes", "true")).lower() == "true"
        whole_chapters = str(form.get("whole_chapters", "false")).lower() == "true"
        use_claude = str(form.get("use_claude", "false")).lower() == "true"
        use_gemini = str(form.get("use_gemini", "false")).lower() == "true"
        finish_moment = str(form.get("finish_moment", "true")).lower() == "true"
        style, hook = form.get("style", "pop"), form.get("hook", "")[:56]
        if style not in ("pop", "clean", "karaoke", "none"): style = "pop"
        if style == "none": hook = ""
        framing = form.get("framing", "black")
        if framing not in ("fill", "fit", "black"): framing = "black"
        series = str(form.get("series", "false")).lower() == "true"
        first_part = min(9999, max(1, int(form.get("first_part", 1))))
        series_start = max(0, float(form.get("series_start", 0)))
        setstate(job_id, status="working", message=f"Checking the video · up to {count} clips…", clips=[],
                 selected_count=count, random_count=random_count, random_length=random_length)
        sources, info, link = [], {}, ""
        if uploaded:
            total = ffmpeg_duration(uploaded)
            if total < 8: raise ValueError("The video is too short. Please choose one at least 8 seconds long.")
            title = form.get("filename") or uploaded.name
        else:
            link = validate_link(form.get("url", ""))
            info = extract_video_info(link)
            total = float(info.get("duration") or 0)
            if total < 8:
                raise ValueError("The video platform didn't provide a usable timeline. Try another public video, or upload an MP4.")
            title = info.get("title") or "Your video"
        if complete_scenes:
            if series and series_start >= total: raise ValueError("The series start is past the end of this video.")
            clips, sources = prepare_complete_clips(job_id, job, uploaded, link, info, title,
                                                    count, cliplen, series, series_start, whole_chapters, use_claude)
        else:
            if use_claude: setstate(job_id, selector='ClipZura', selector_note='Claude ranking requires Find natural moments; clips were selected locally instead.')
            windows = plan_clip_windows(total, count, cliplen, series=series,
                                        series_start=series_start, sample_extra=not uploaded)
            clips, model, cursor = [], local_model(), series_start
            for i, (planned_start, planned_end) in enumerate(windows, 1):
                start = cursor if series else planned_start
                if start >= total - .1: break
                target = min(planned_end - planned_start, total - start)
                fetch_end = min(total, start + target + (90 if finish_moment else 0))
                while True:
                    setstate(job_id, message=f"Finding the ending · moment {i} of {len(windows)}…" if finish_moment
                             else f"Preparing moment {i} of {len(windows)}…")
                    src = job / f"source-{i:02}.mp4"
                    if uploaded:
                        run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-ss", str(start), "-i", str(uploaded),
                             "-t", str(fetch_end - start), "-c", "copy", "-movflags", "+faststart", str(src)], timeout=180)
                    else:
                        # Redownload a longer section only when no natural ending was found.
                        for old in job.glob(f"source-{i:02}.*"): old.unlink(missing_ok=True)
                        src = download_video_section(link, job, i, start, fetch_end)
                    available = min(fetch_end - start, ffmpeg_duration(src))
                    segments, _ = model.transcribe(str(src), language="en", word_timestamps=True, vad_filter=True,
                                                   beam_size=5, condition_on_previous_text=False)
                    words = [{"start": float(w.start), "end": float(w.end), "text": w.word.strip()}
                             for seg in segments for w in (seg.words or [])
                             if w.word.strip() and w.end > w.start and w.start < available]
                    if finish_moment:
                        pauses, scenes = moment_breaks(src)
                        duration = natural_clip_end(words, pauses, scenes, target, available, fetch_end >= total - .05)
                    else:
                        duration = min(target, available)
                    if duration is not None: break
                    fetch_end = min(total, fetch_end + 90)
                sources.append(src)
                cursor = start + duration
                words = [w for w in words if w["start"] < duration]
                # Favor speech-rich moments while preventing near silence from surfacing as a highlight.
                density = len(words) / max(duration, 1)
                emphatic = sum(1 for w in words if any(x in w["text"].lower() for x in ("no!", "what!", "bro!", "wait!", "oh!")))
                clips.append({"src": src, "words": words, "score": density + emphatic * .03, "duration": duration})
            if not series: clips.sort(key=lambda c: c["score"], reverse=True)
        ready = []
        for i, clip in enumerate(clips[:count], 1):
            setstate(job_id, message=f"Building clip {i} of {min(count, len(clips))}…", progress=65 + int(29*(i-1)/min(count,len(clips))))
            part = first_part + i - 1 if series else None
            out = job / (f"ClipZura-Part-{part:02}.mp4" if series else f"ClipZura-{i:02}.mp4")
            if str(form.get('remove_silence', 'false')).lower() == 'true':
                clip = tighten_clip(clip, job)
                if clip['src'].name.startswith('tight-'): sources.append(clip['src'])
            render_clip(clip, out, style, hook, framing)
            post_copy = suggest_post_copy(title, clip["words"], hook)
            if clip.get("claude_description"):
                post_copy["description"] = clip["claude_description"]
            elif clip.get("segment_title"):
                post_copy["description"] = clip["segment_title"] + "\nFollow for more classic cartoons!"
            if clip.get("claude_hashtags"):
                post_copy["hashtags"] = clip["claude_hashtags"]
            if series:
                post_copy["description"] = f"Part {part} — {title[:120]}\nFollow for more!"
                post_copy["hashtags"].insert(0, f"#Part{part}")
            ready.append({"name": out.name, "srt": out.with_suffix(".srt").name, "seconds": round(clip["duration"]), "part": part,
                          "moment_score": moment_score(clip.get('score')),
                          "removed_silence": clip.get("removed_silence", 0), "captions": style != "none", "framing": framing, "finish_moment": finish_moment,
                          "complete_scenes": complete_scenes, "words": len(clip["words"]),
                          "whole_chapters": whole_chapters,
                          **{k: clip[k] for k in ("source_start", "source_end", "source_id", "segment_title", "boundary", "caption_source") if k in clip},
                          **post_copy})
        # Keep only the finished clips and subtitles in each job folder.
        for src in sources:
            src.unlink(missing_ok=True)
        review_note = evaluate_exported_clips(job_id, job, ready, use_gemini, title)
        setstate(job_id, status="done", message=f"Ready · {len(ready)} clips", title=title, clips=ready,
                 review_note=review_note)
    except Exception as e:
        detail = getattr(e, "stderr", None) or str(e)
        if isinstance(detail, bytes): detail = detail.decode("utf-8", "replace")
        (job / "error-log.txt").write_text(str(detail)[-20000:], encoding="utf-8")
        setstate(job_id, status="error", message=processing_error(e))
    finally:
        if uploaded:
            uploaded.unlink(missing_ok=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "ClipZuraLocal/0.1"

    def log_message(self, fmt, *args):
        print("ClipZura:", fmt % args, flush=True)

    def send_bytes(self, body: bytes, content_type="application/octet-stream", status=200, extra=None):
        self.send_response(status); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body))); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, val in (extra or {}).items(): self.send_header(key, val)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/dashboard':
            self.send_bytes(json.dumps(local_dashboard()).encode(), 'application/json'); return
        if path == "/":
            self.send_bytes((ROOT / "index.html").read_text().replace("__AUTOMATION_NONCE__", AUTOMATION_NONCE).encode(), "text/html; charset=utf-8"); return
        if path in ('/studio.css', '/studio.js'):
            self.send_bytes((ROOT / path[1:]).read_bytes(), 'text/css; charset=utf-8' if path.endswith('.css') else 'text/javascript; charset=utf-8'); return
        if path in ('/studio-assets/town-poster.jpg', '/studio-assets/town-streetwear.jpg', '/studio-assets/reference-avatar.png', '/studio-assets/clip-poster.jpg'):
            self.send_bytes((ROOT / path[1:]).read_bytes(), 'image/png' if path.endswith('.png') else 'image/jpeg'); return
        if path == '/api/studio':
            test_path=ROOT/'production/motion-revision/local-reference-walk/state.json'
            try:test=json.loads(test_path.read_text()) if test_path.exists() else {}
            except (OSError,ValueError):test={}
            self.send_bytes(json.dumps(dict(jobs=studio_jobs.list_jobs(), templates=studio_jobs.TEMPLATES, gemini_story_ready=True,
                                           free_ai_ready=local_ai.ready(), reference_ai_ready=reference_ai.creation_ready(),
                                           reference_test_status=test.get('status','not_started'))).encode(), 'application/json'); return
        studio_bits = path.strip('/').split('/')
        if len(studio_bits) == 3 and studio_bits[:2] == ['api', 'studio'] and studio_jobs.ID.fullmatch(studio_bits[2]):
            state = studio_jobs.JOBS / studio_bits[2] / 'state.json'
            self.send_bytes(state.read_bytes() if state.exists() else b'{"error":"Render not found"}', 'application/json', 200 if state.exists() else 404); return
        if len(studio_bits) == 3 and studio_bits[0] == 'studio-media' and studio_jobs.ID.fullmatch(studio_bits[1]):
            allowed = {'ClipZura-Town.mp4','ClipZura-Shop.mp4','ClipZura-Town.srt','ClipZura-Shop.srt','posting.txt','storyboard.json','poster.jpg'}
            name = unquote(studio_bits[2]); media = studio_jobs.JOBS / studio_bits[1] / name
            if name not in allowed or not media.is_file(): self.send_bytes(b'Not found', status=404); return
            typ = 'video/mp4' if name.endswith('.mp4') else 'image/jpeg' if name.endswith('.jpg') else 'text/plain; charset=utf-8'
            self.send_bytes(media.read_bytes(), typ, extra={'Content-Disposition': f'inline; filename="{name}"'}); return
        if path == "/api/automation":
            healthfile = ROOT / 'auto-runs' / 'worker-health.json'
            health = json.loads(healthfile.read_text()) if healthfile.exists() else {}
            config = json.loads((ROOT / 'automation-config.json').read_text())
            self.send_bytes(json.dumps(dict(runs=automation.list_runs()[:20], worker=health,
                                           gemini_review_ready=bool(gemini_api_key()),
                                           account=config['account'], pickup_minutes=config['pickup_minutes'])).encode(), "application/json"); return
        bits = path.strip("/").split("/")
        if len(bits) == 2 and bits[0] == "api":
            with LOCK: state = STATES.get(bits[1])
            if not state:
                f = JOBS / bits[1] / "state.json"
                if f.exists():
                    state = json.loads(f.read_text())
                    if state.get('status') in ('queued', 'working'):
                        state = dict(state, status='error', message='This job was interrupted when ClipZura restarted. Start a new batch to retry.')
            if not state: self.send_bytes(b'{"error":"Job not found"}', "application/json", 404)
            else: self.send_bytes(json.dumps(with_post_copy(state, bits[1])).encode(), "application/json")
            return
        if len(bits) == 3 and bits[0] == "media":
            jid = bits[1]
            if not re.fullmatch(r"[a-f0-9]{24}", jid): self.send_bytes(b"Not found", status=404); return
            name = Path(unquote(bits[2])).name
            if name not in {p.name for p in (JOBS / jid).glob("ClipZura-*")}: self.send_bytes(b"Not found", status=404); return
            path = JOBS / jid / name
            if not path.exists(): self.send_bytes(b"Not found", status=404); return
            typ = "video/mp4" if path.suffix == ".mp4" else "text/plain; charset=utf-8"
            disp = "attachment" if self.headers.get("X-Download") == "1" else "inline"
            self.send_bytes(path.read_bytes(), typ, extra={"Content-Disposition": f"{disp}; filename=\"{name}\""}); return
        self.send_bytes(b"Not found", status=404)

    def do_POST(self):
        if self.path == '/api/edit':
            hosts = ('127.0.0.1:8765', 'localhost:8765')
            if (self.headers.get('Host') not in hosts
                    or self.headers.get('Origin') not in tuple('http://' + h for h in hosts)
                    or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE)):
                self.send_bytes(b'{"error":"Open ClipZura on this Mac and try again."}', 'application/json', 403); return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 2048 or self.headers.get('Content-Type') != 'application/json':
                    raise ValueError('Invalid edit request.')
                body = json.loads(self.rfile.read(size))
                jid, name = str(body['job']), str(body['name'])
                if not re.fullmatch(r'[a-f0-9]{24}', jid): raise ValueError('Invalid clip batch.')
                state = json.loads((JOBS / jid / 'state.json').read_text())
                if name not in {c.get('name') for c in state.get('clips', [])}:
                    raise ValueError('Choose a finished ClipZura clip.')
                source = JOBS / jid / name
                start, end = float(body['start']), float(body['end'])
                duration = ffmpeg_duration(source)
                if not 0 <= start < end <= duration + .1 or end - start < 1:
                    raise ValueError('Keep at least one second inside the clip.')
                zoom = float(body.get('zoom', 1))
                if not 1 <= zoom <= 1.5: raise ValueError('Zoom must be between 1× and 1.5×.')
                out = JOBS / jid / ('ClipZura-Edit-' + uuid.uuid4().hex[:8] + '.mp4')
                vf = 'scale=1080:1920' if zoom == 1 else (
                    f'scale=ceil(1080*{zoom}/2)*2:ceil(1920*{zoom}/2)*2,'
                    'crop=1080:1920')
                try:
                    run([str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error',
                         '-ss', str(start), '-i', str(source), '-t', str(end-start),
                         '-vf', vf, '-c:v', 'libx264', '-preset', 'fast', '-crf', '17',
                         '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k',
                         '-movflags', '+faststart', str(out)], timeout=max(120, int((end-start)*12)))
                except Exception:
                    out.unlink(missing_ok=True)
                    raise
                self.send_bytes(json.dumps({'name': out.name, 'url': f'/media/{jid}/{out.name}'}).encode(), 'application/json')
            except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
                self.send_bytes(json.dumps({'error': processing_error(exc)}).encode(), 'application/json', 400)
            return
        if self.path == '/api/gemini/connect':
            global GEMINI_SESSION_KEY
            local_hosts = ('127.0.0.1:8765', 'localhost:8765')
            if (self.headers.get('Host') not in local_hosts
                    or self.headers.get('Origin') not in tuple('http://' + host for host in local_hosts)
                    or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE)):
                self.send_bytes(b'{"error":"Open ClipZura on your Mac and try again."}', 'application/json', 403)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4096 or self.headers.get('Content-Type') != 'application/json':
                    raise ValueError('Invalid Gemini setup request.')
                try:
                    body = json.loads(self.rfile.read(size))
                except (ValueError, UnicodeError):
                    raise ValueError('Invalid Gemini setup request.') from None
                key = body.get('api_key', '') if isinstance(body, dict) else ''
                if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{20,512}', key.strip()):
                    raise ValueError('Paste the full API key from Google AI Studio.')
                key = key.strip()
                gemini_story.check_key(key)
            except ValueError as exc:
                self.send_bytes(json.dumps({'error': str(exc)}).encode(), 'application/json', 400)
                return
            GEMINI_SESSION_KEY = key
            self.send_bytes(b'{"connected":true}', 'application/json')
            return
        if self.path == '/api/gemini/story':
            if self.headers.get('Origin') not in (None, 'http://127.0.0.1:8765', 'http://localhost:8765') or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE):
                self.send_bytes(b'{"error":"Refresh ClipZura and try again."}', 'application/json', 403); return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4096: raise ValueError('Invalid request size.')
                body = json.loads(self.rfile.read(size))
                result = gemini_story.generate_story(body.get('idea', ''), body.get('api_key', '') or gemini_api_key())
                self.send_bytes(json.dumps(result).encode(), 'application/json')
            except (ValueError, TypeError, AttributeError) as exc:
                self.send_bytes(json.dumps({'error': str(exc)}).encode(), 'application/json', 400)
            return
        if self.path == '/api/studio/stop':
            if self.headers.get('Origin') not in (None,'http://127.0.0.1:8765','http://localhost:8765') or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce',''),AUTOMATION_NONCE):
                self.send_bytes(b'{"error":"Refresh ClipZura and try again."}','application/json',403);return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=4096:raise ValueError('Invalid request size.')
                body=json.loads(self.rfile.read(size));result=studio_jobs.stop(body['id'])
                self.send_bytes(json.dumps(result).encode(),'application/json')
            except (ValueError,KeyError) as exc:self.send_bytes(json.dumps({'error':str(exc)}).encode(),'application/json',400)
            return
        if self.path == '/api/studio':
            origin = self.headers.get('Origin')
            if origin not in (None, 'http://127.0.0.1:8765', 'http://localhost:8765') or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE):
                self.send_bytes(b'{"error":"Refresh ClipZura and try again."}', 'application/json', 403); return
            folder, asset = None, None
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 128*1024*1024: raise ValueError('Choose a product file under 128 MB.')
                if not self.headers.get('Content-Type', '').startswith('multipart/form-data'): raise ValueError('Use the studio form.')
                fs = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={'REQUEST_METHOD':'POST','CONTENT_TYPE':self.headers['Content-Type']}, keep_blank_values=True)
                fields = ('kind','product','product_url','features','cta','affiliate','script','voice','template','title','theme','story_engine','avatar_style')
                form = {k:fs.getfirst(k,'')[:3000] for k in fields if k in fs}
                has_asset = 'asset' in fs and bool(fs['asset'].filename)
                studio_jobs.validate(form,has_asset)
                jid=uuid.uuid4().hex[:24];folder=studio_jobs.JOBS / jid;folder.mkdir()
                if has_asset:
                    item=fs['asset'];ext=Path(item.filename).suffix.lower()
                    if ext not in ('.png','.jpg','.jpeg','.webp','.mp4','.mov','.m4v','.webm'): raise ValueError('Choose a PNG, JPG, WebP, MP4, MOV or WebM.')
                    asset=folder/('source'+ext)
                    with asset.open('wb') as out:
                        shutil.copyfileobj(item.file,out)
                studio_jobs.write_state(jid,status='queued',kind=form['kind'],message='Queued for the local renderer.',inputs=form)
                engine=dict(run=run,duration=ffmpeg_duration,captions=make_captions,ass_stamp=ass_stamp)
                threading.Thread(target=studio_jobs.render,args=(jid,form,asset,engine),daemon=True).start()
                self.send_bytes(json.dumps({'id':jid}).encode(),'application/json',202)
            except (ValueError,KeyError,OSError) as exc:
                if asset: asset.unlink(missing_ok=True)
                if folder and not any(folder.iterdir()): folder.rmdir()
                self.send_bytes(json.dumps({'error':str(exc)}).encode(),'application/json',400)
            return
        if self.path in ("/api/automation/start", "/api/automation/stop"):
            # Posting authorization must come from our own Start button, never a
            # cross-origin form or arbitrary content loaded in another tab.
            origin = self.headers.get('Origin')
            if origin not in (None, 'http://127.0.0.1:8765', 'http://localhost:8765') or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE):
                self.send_bytes(b'{"error":"Refresh ClipZura and use its Start button."}', "application/json", 403); return
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                self.send_bytes(b'{"error":"JSON required."}', "application/json", 400); return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096: raise ValueError('Invalid request size.')
                body = json.loads(self.rfile.read(length))
                result = automation.create(body) if self.path.endswith('/start') else automation.stop(body['id'])
                self.send_bytes(json.dumps(result).encode(), 'application/json', 202)
            except (ValueError, KeyError, FileNotFoundError) as error:
                self.send_bytes(json.dumps({'error':str(error)}).encode(), 'application/json', 400)
            return
        if self.path != "/api/jobs": self.send_bytes(b'{"error":"Not found"}', "application/json", 404); return
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_UPLOAD + 1024 * 1024: self.send_bytes(b'{"error":"Video file is over the 512 MB limit."}', "application/json", 413); return
        form = {}
        uploaded = None
        ctype, pdict = cgi.parse_header(self.headers.get("Content-Type", ""))
        if ctype == "multipart/form-data":
            pdict["boundary"] = pdict["boundary"].encode()
            fs = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers["Content-Type"]}, keep_blank_values=True)
            for key in ("url", "count", "length", "remove_silence", "style", "hook", "framing", "series", "first_part", "series_start", "finish_moment", "complete_scenes", "whole_chapters", "use_claude", "use_gemini"):
                if key in fs: form[key] = fs.getfirst(key, "")
            if "file" in fs and fs["file"].filename:
                item = fs["file"]
                if not item.filename.lower().endswith((".mp4", ".mov", ".m4v", ".webm", ".mkv")):
                    self.send_bytes(b'{"error":"Choose an MP4, MOV, M4V, WebM, or MKV video."}', "application/json", 400); return
                uploaded = JOBS / ("upload-" + uuid.uuid4().hex + Path(item.filename).suffix.lower())
                form["filename"] = Path(item.filename).name
                size = 0
                with uploaded.open("wb") as f:
                    while True:
                        block = item.file.read(1024 * 1024)
                        if not block: break
                        size += len(block)
                        if size > MAX_UPLOAD:
                            uploaded.unlink(missing_ok=True); self.send_bytes(b'{"error":"Video file is over the 512 MB limit."}', "application/json", 413); return
                        f.write(block)
        else:
            raw = self.rfile.read(length)
            try: form = json.loads(raw)
            except Exception: self.send_bytes(b'{"error":"Send a video link or file."}', "application/json", 400); return
        if not uploaded and not form.get("url"):
            self.send_bytes(b'{"error":"Paste a video link or choose a video file."}', "application/json", 400); return
        if any(str(form.get(k, 'false')).lower() == 'true' for k in ('use_claude', 'use_gemini')):
            origin = self.headers.get('Origin')
            if origin is not None and (origin not in ('http://127.0.0.1:8765', 'http://localhost:8765')
                    or not secrets.compare_digest(self.headers.get('X-ClipZura-Nonce', ''), AUTOMATION_NONCE)):
                if uploaded:
                    uploaded.unlink(missing_ok=True)
                self.send_bytes(b'{"error":"Refresh ClipZura and try again."}', "application/json", 403)
                return
        jid = uuid.uuid4().hex[:24]
        with LOCK: STATES[jid] = {"status": "queued", "message": "Starting your clip job…", "clips": []}
        threading.Thread(target=process_job, args=(jid, form, uploaded), daemon=True).start()
        self.send_bytes(json.dumps({"id": jid}).encode(), "application/json", 202)


def main():
    if not FFMPEG.exists() or not YTDLP.exists():
        raise SystemExit("Run setup.command to install ClipZura's video tools first.")
    print("ClipZura is ready at http://127.0.0.1:8765", flush=True)
    print("Local only: this server is bound to 127.0.0.1. Close it with Ctrl+C.", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()


if __name__ == "__main__": main()
