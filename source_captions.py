"""Read public English caption tracks with local ASR as the fallback."""
import json
import re
from urllib.parse import urlparse
from urllib.request import urlopen


def parse_json3(data):
    events = [e for e in data.get('events', []) if any(s.get('utf8', '').strip() for s in e.get('segs', []))]
    words = []
    for index, event in enumerate(events):
        base = event.get('tStartMs', 0) / 1000
        end = base + event.get('dDurationMs', 3000) / 1000
        if index + 1 < len(events): end = min(end, events[index+1].get('tStartMs', 0)/1000)
        segments = event.get('segs', [])
        for n, seg in enumerate(segments):
            text = re.sub(r'\[[^\]]*\]|>>', '', seg.get('utf8', '')).strip()
            if not text: continue
            start = base + seg.get('tOffsetMs', 0)/1000
            stop = base + segments[n+1]['tOffsetMs']/1000 if n+1<len(segments) and 'tOffsetMs' in segments[n+1] else min(end, start + max(.25, len(text.split())*.4))
            tokens = text.split()
            if stop <= start: continue
            for i, token in enumerate(tokens):
                a = start + (stop-start)*i/len(tokens)
                b = start + (stop-start)*(i+1)/len(tokens)
                if words and a < words[-1]['end']-.05: continue
                words.append(dict(start=a,end=b,text=token))
    return words


def public_caption_words(info):
    for kind, label in [('subtitles', 'YouTube captions'), ('automatic_captions', 'YouTube automatic captions')]:
        tracks = info.get(kind) or {}
        for language in ('en-orig', 'en'):
            for track in tracks.get(language, []):
                if track.get('ext') != 'json3': continue
                host = (urlparse(track.get('url', '')).hostname or '').lower()
                if host != 'youtube.com' and not host.endswith('.youtube.com'): continue
                try:
                    with urlopen(track['url'],timeout=25) as response:
                        words=parse_json3(json.load(response))
                    if len(words)>=10: return words, label
                except (OSError,ValueError,KeyError): continue
    return [], 'Local speech recognition'
