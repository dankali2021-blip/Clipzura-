"""Small, compact CLI for the human-verified ClipZura posting workflow.

This never touches TikTok. Uploads, hashtag observations, and saved draft/post
titles must come from the visible TikTok Studio UI.
"""
import argparse
import json
from pathlib import Path
import subprocess
import shutil
import time
from urllib.request import Request, urlopen

import automation
import claude_clips


def brief(state):
    print(json.dumps({
        'id': state['id'], 'status': state['status'], 'stage': state['stage'],
        'account': state['settings']['account'], 'mode': state['settings']['mode'],
        'source': (state.get('source') or {}).get('url'), 'job_id': state.get('job_id'),
        'planned': len(state['plan']), 'receipts': len(state['receipts']),
        'next': next((row['file'] for row in state['plan']
                      if not any(r['file'] == row['file'] for r in state['receipts'])), None),
    }, ensure_ascii=False))


def subtitle_text(path):
    lines = []
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line and not line.isdigit() and '-->' not in line:
            lines.append(line)
    return ' '.join(lines)


def plan_draft(state, *, creator=''):
    if state['status'] != 'working' or not state.get('job_id') or state['attempts']:
        raise ValueError('Attach a finished job before preparing a posting plan.')
    job = json.loads((automation.ROOT / 'jobs' / state['job_id'] / 'state.json').read_text())
    if job['status'] != 'done':
        raise ValueError('Clip job is not finished.')
    rows = [dict(file=c['name'], description=c.get('description', ''),
                 hashtags=c.get('hashtags', []), hashtag_evidence=[])
            for c in job['clips']]
    path = automation.run_dir(state['id']) / 'post-plan.json'
    if path.exists():
        raise ValueError('Posting plan already exists; edit that file instead of overwriting it.')
    if state['settings'].get('use_claude'):
        inputs = [dict(file=c['name'], seconds=c['seconds'],
                       transcript=subtitle_text(automation.ROOT / 'jobs' / state['job_id'] / c['srt']))
                  for c in job['clips']]
        review = claude_clips.review_exports(inputs, title=job.get('title', ''), creator=creator,
                                              category=state['settings']['category'])
        review_path = automation.run_dir(state['id']) / 'claude-review.json'
        review_path.write_text(json.dumps(review, ensure_ascii=False, indent=2))
        rejected = [r for r in review if not r['usable']]
        if rejected:
            raise ValueError('Claude flagged clips for review: ' + ', '.join(r['file'] for r in rejected)
                             + '. See ' + str(review_path))
        by_file = {r['file']: r for r in review}
        for row in rows:
            row['description'] = by_file[row['file']]['description']
            row['hashtags'] = by_file[row['file']]['hashtags']
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    print(path)


def run_local(state, url):
    """Verify one source and let ClipZura render; no TikTok actions occur."""
    if state['status'] != 'working' or state.get('source') or state.get('job_id') or state['attempts']:
        raise ValueError('This run is not ready for a new source and clip job.')
    try:
        with urlopen('http://127.0.0.1:8765/api/automation', timeout=5) as response:
            if response.status != 200:
                raise ValueError('ClipZura server is unavailable.')
            server = json.load(response)
    except OSError as error:
        raise ValueError('Start the local ClipZura server before running this command.') from error
    if state['settings'].get('use_gemini') and not server.get('gemini_review_ready'):
        raise ValueError('Reconnect Gemini in ClipZura before starting a Gemini-enabled batch.')
    app = automation.ROOT
    downloader = app / 'yt-dlp_macos' if (app / 'yt-dlp_macos').exists() else Path(shutil.which('yt-dlp') or '/missing/yt-dlp')
    command = [str(downloader), '--quiet', '--no-warnings', '--no-playlist',
               '--dump-single-json', '--skip-download', '--socket-timeout', '25',
               '--extractor-args', 'youtube:player_client=default,web_embedded', url]
    deno = app / 'deno' if (app / 'deno').exists() else Path(shutil.which('deno') or '/missing/deno')
    if deno.exists(): command[1:1] = ['--js-runtimes', 'deno:' + str(deno)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise ValueError('ClipZura could not verify this public YouTube video: ' + result.stderr.strip()[-400:])
    info = json.loads(result.stdout)
    if info.get('availability') not in (None, 'public') or info.get('is_live') or (info.get('duration') or 0) < 600:
        raise ValueError('Use a public, finished video of at least ten minutes.')
    creator = (info.get('uploader') or '').lower().replace(' ', '')
    if state['settings']['category'] == 'gaming':
        known_channels = {'jynxzi', 'lacy', 'stableronaldo', 'typicalgamer', 'tgplays'}
        categories = {name.casefold() for name in info.get('categories') or []}
        if creator not in known_channels and 'gaming' not in categories:
            raise ValueError('Choose a gameplay video listed under Gaming on YouTube.')
    elif not any(name in creator for name in ('warnerclassics', 'looneytunes')):
        raise ValueError('Source channel does not match this batch category.')
    state = automation.record_source(state['id'], url, info.get('title') or '')
    form = dict(url=state['source']['url'], count=state['settings']['count'],
                use_claude=str(state['settings'].get('use_claude', False)).lower(),
                use_gemini=str(state['settings'].get('use_gemini', False)).lower(),
                length='random', complete_scenes='true', whole_chapters='false',
                finish_moment='true', style='clean',
                framing='fit' if state['settings']['category'] == 'gaming' else 'black',
                series='false')
    request = Request('http://127.0.0.1:8765/api/jobs',
                      data=json.dumps(form).encode(), headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=30) as response:
        job_id = json.load(response)['id']
    automation.update(state['id'], 'clipping', 'ClipZura job ' + job_id + ' is processing.')
    print(json.dumps({'job_id': job_id, 'status': 'processing'}), flush=True)
    job_file = app / 'jobs' / job_id / 'state.json'
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        current = automation.read(state['id'])
        if current['status'] != 'working':
            raise ValueError('Run was stopped; review the existing clip job before continuing.')
        if job_file.exists():
            job = json.loads(job_file.read_text())
            if job['status'] == 'done':
                state = automation.attach_job(state['id'], job_id)
                plan_draft(state, creator=info.get('uploader', ''))
                brief(state)
                return
            if job['status'] == 'error':
                automation.stop(state['id'], job.get('message', 'Clip job failed.'), attention=True)
                raise ValueError(job.get('message', 'Clip job failed.'))
        time.sleep(5)
    automation.stop(state['id'], 'Clip job exceeded 30 minutes; check its saved state.', attention=True)
    raise ValueError('Clip job exceeded 30 minutes.')


def begin(state, filename):
    brief(automation.attempt(state['id'], filename))


def ready(state, filename, evidence_file):
    evidence = json.loads(Path(evidence_file).read_text())
    if not isinstance(evidence, list):
        raise ValueError('Evidence file must contain a JSON array of observed TikTok hashtag matches.')
    brief(automation.ready_to_post(state['id'], filename, evidence))


def saved(state, filename, observed):
    if state['settings']['mode'] != 'drafts':
        raise ValueError('Use the verified post URL workflow for published videos.')
    item = next((p for p in state['plan'] if p['file'] == filename), None)
    if not item:
        raise ValueError('File is not in the posting plan.')
    if ' '.join(observed.split()) != ' '.join(item['caption'].split()):
        raise ValueError('Observed TikTok draft title does not match the planned caption.')
    brief(automation.receipt(state['id'], filename, item['caption'], draft_title=observed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('status', 'run-local', 'plan-draft', 'attempt', 'ready', 'saved', 'finish'))
    parser.add_argument('run_id')
    parser.add_argument('filename', nargs='?')
    parser.add_argument('value', nargs='?')
    args = parser.parse_args()
    state = automation.read(args.run_id)
    if args.action == 'status':
        brief(state)
    elif args.action == 'run-local':
        if not args.filename:
            parser.error('YouTube URL is required')
        run_local(state, args.filename)
    elif args.action == 'plan-draft':
        plan_draft(state)
    elif args.action == 'finish':
        brief(automation.finish(state['id']))
    else:
        if not args.filename:
            parser.error('filename is required')
        if args.action == 'attempt':
            begin(state, args.filename)
        else:
            if not args.value:
                parser.error('value is required')
            if args.action == 'ready':
                ready(state, args.filename, args.value)
            elif args.action == 'saved':
                saved(state, args.filename, args.value)


if __name__ == '__main__':
    main()
