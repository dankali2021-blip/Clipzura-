"""Local, inspectable scene selection. No random start times or viral-score claims."""
import math
import re

SKIP = re.compile(r'\b(intro(?:duction)?|outro|opening credits|end credits|sponsor(?:ed)?|advertisement|subscribe)\b', re.I)
SENTENCE = re.compile(r'[.!?]["\'’”]*$')


def chapter_segments(chapters, total):
    """Accept authored, ordered chapters; never treat game-category hours as clips."""
    result = []
    previous = 0.0
    for chapter in chapters or []:
        try:
            start = float(chapter['start_time'])
            end = float(chapter['end_time'])
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(x) for x in (start, end)):
            continue
        if start < previous - .1 or start < 0 or end > total + .1 or end <= start:
            continue
        previous = end
        title = str(chapter.get('title', '')).strip()
        if 15 <= end - start <= 1800 and not SKIP.search(title):
            result.append(dict(start=start, end=min(total, end), label=title,
                               boundary='Publisher chapter', confidence=1.0))
    return result


def _safe(t, words):
    return not any(w['start'] < t < w['end'] + .2 for w in words)


def scene_segments(words, pauses, scenes, blacks, total):
    """Group complete stretches between strong breaks, not every shot or breath."""
    boundaries = [(0.0, 1.0), (total, 1.0)]
    for start, end in blacks:
        if end - start >= .25:
            t = (start + end) / 2
            if 1 < t < total - 1 and _safe(t, words): boundaries.append((t, .98))
    for start, end in pauses:
        # Short breaths/reverse shots are deliberately not scene boundaries.
        before = next((w for w in reversed(words) if w['end'] <= start + .2), None)
        has_cut = any(start - .5 <= t <= end + .5 for t in scenes)
        length = end - start
        if length >= 4 or (length >= 3 and has_cut and (not before or SENTENCE.search(before['text']))):
            t = (start + end) / 2
            if 1 < t < total - 1 and _safe(t, words):
                boundaries.append((t, .9 if has_cut else .8))
    # If audio is continuous, a shot cut alone is insufficient evidence of an ending.
    clustered = []
    for t, confidence in sorted(boundaries):
        if clustered and t - clustered[-1][0] < 2:
            if confidence > clustered[-1][1] and t != total: clustered[-1] = (t, confidence)
        else:
            clustered.append((t, confidence))
    if clustered[-1][0] != total: clustered.append((total, 1.0))
    result, start, start_conf = [], clustered[0][0], clustered[0][1]
    for end, end_conf in clustered[1:]:
        if end - start < 15 and end != total: continue
        # A short setup/coda separated only by a pause belongs to its scene.
        # Real fades remain usable even for shorter visual gags.
        if end - start < 30:
            if end != total and end_conf < .95: continue
            if end == total and start_conf < .95 and result:
                result[-1]['end'] = end
                continue
        if end - start < 8:
            if result:
                result[-1]['end'] = end
            continue
        result.append(dict(start=start, end=end, label='', boundary='Detected scene breaks',
                           confidence=min(start_conf, end_conf)))
        start, start_conf = end, end_conf
    return result


def moment_segments(words, pauses, scenes, blacks, total, chapters=None, *, max_seconds=120):
    """Bounded excerpts between natural breaks, contained within one chapter."""
    words = sorted(words, key=lambda w: w['start'])
    breaks = {}

    def add(t, confidence):
        if 0 <= t <= total and _safe(t, words):
            t = round(t, 3)
            breaks[t] = max(confidence, breaks.get(t, 0))

    for start, end in blacks:
        if end - start >= .25: add((start + end) / 2, .98)
    for start, end in pauses:
        if end - start >= .8: add((start + end) / 2, .85)
    for before, after in zip(words, words[1:]):
        gap = after['start'] - before['end']
        if gap >= 1 or (gap >= .5 and SENTENCE.search(before['text'])):
            add((before['end'] + after['start']) / 2, .85 if gap >= 1 else .75)
    for t in scenes:
        # A shot alone is useful only when it is clear of ongoing dialogue.
        if not any(w['start'] - .6 < t < w['end'] + .6 for w in words): add(t, .65)

    result = []
    regions = chapters or [dict(start=0, end=total, label='')]
    for region in regions:
        left, right = region['start'], region['end']
        points = {t: c for t, c in breaks.items() if left < t < right}
        if _safe(left, words): points[left] = 1.0
        if _safe(right, words): points[right] = 1.0
        ordered = sorted(points.items())
        for i, (start, start_conf) in enumerate(ordered):
            for end, end_conf in ordered[i + 1:]:
                if end - start > max_seconds: break
                if end - start < min(15, right - left): continue
                result.append(dict(start=start, end=end, label=region.get('label', ''),
                                   boundary='Natural breaks · short moment', confidence=min(start_conf, end_conf)))
    return result


def rank_segments(candidates, words, scenes, total):
    ranked = []
    for candidate in candidates:
        start, end = candidate['start'], candidate['end']
        speech = [w for w in words if w['start'] >= start and w['end'] <= end]
        text = ' '.join(w['text'] for w in speech)
        duration = end - start
        # Favor complete boundaries, dialogue variety, and some action; cap pace's
        # influence so fast talking cannot outweigh a complete exchange.
        tokens = re.findall(r"[a-z']+", text.lower())
        variety = len(set(tokens)) / max(1, len(tokens))
        pace = min(2, len(speech) / max(duration, 1))
        visual = min(1.5, sum(start < t < end for t in scenes) / max(duration / 15, 1))
        opening = ' '.join(w['text'] for w in speech if w['start'] < start + 10)
        hook = .6 if re.search(r'[?!]|\b(wait|look|why|how|what|help|watch)\b', opening, re.I) else 0
        score = 8 * candidate['confidence'] + variety + pace * .4 + visual * .5 + hook
        if SKIP.search(text) and len(tokens) < 45: score -= 3
        if not tokens and visual == 0: score -= 4
        item = dict(candidate, score=round(score, 3), transcript_words=len(speech))
        ranked.append(item)
    return sorted(ranked, key=lambda c: (-c['score'], c['start']))


def choose_segments(candidates, count, targets, *, series=False, series_start=0, prefer_length=False):
    """One distinct segment per output; target length is only a preference."""
    if series:
        pool = sorted((c for c in candidates if c['end'] > series_start), key=lambda c: c['start'])
        # Start at a whole segment boundary, never clip its setup off.
        return pool[:count]
    pool, selected = list(candidates), []
    for target in targets[:count]:
        if not pool: break
        def adjusted(c, target=target):
            distance = abs(math.log(max(1, c['end']-c['start']) / target))
            return c['score'] - (distance * 4 if prefer_length else min(1.2, distance * .35))
        best = max(pool, key=adjusted)
        selected.append(best)
        pool = [c for c in pool if min(c['end'], best['end']) - max(c['start'], best['start']) <= 0]
    return selected


def preserve_payoff_tail(selected, candidates, words, total, extra=12):
    """Prefer a later safe ending, leaving room for action after the setup.

    This protects context; it cannot identify a visual payoff by itself.
    Do not consume another selected clip or exceed the source boundary.
    """
    result=[]
    for clip in selected:
        item=dict(clip)
        limit=min(total, clip['start']+120,
                  min((c['start'] for c in selected if c['start']>=clip['end']), default=total))
        endings=sorted({c['end'] for c in candidates if c['start']==clip['start']
                        and clip['end']+extra<=c['end']<=limit and _safe(c['end'],words)})
        if endings:
            item['end']=endings[0]
            item['boundary']+=' · extended for ending context'
        result.append(item)
    return result
