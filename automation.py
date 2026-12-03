"""Durable Start-button queue serviced by the existing Codex chat.

No browser credentials are stored here. A run is complete only after verified
TikTok receipts have been recorded for every clip in the posting plan.
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
from pathlib import Path
import re
import uuid

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / 'auto-runs'
ID = re.compile(r'^[a-f0-9]{24}$')
TAG = re.compile(r'^#[A-Za-z0-9_]{2,50}$')
ACTIVE = {'queued', 'working'}
CATEGORIES = {'cartoons': 'Classic Bugs Bunny, Daffy Duck and Porky Pig cartoons',
              'gaming': 'Jynxzi, Lacy, Stable Ronaldo or Typical Gamer gaming'}


def now(): return dt.datetime.now(dt.timezone.utc).isoformat()


def run_dir(run_id):
    if not ID.fullmatch(run_id): raise ValueError('Invalid run ID.')
    return RUNS / run_id


def read(run_id):
    return json.loads((run_dir(run_id) / 'state.json').read_text())


def save(state):
    path = run_dir(state['id']); path.mkdir(parents=True, exist_ok=True)
    state['updated_at'] = now()
    tmp = path / ('state-' + uuid.uuid4().hex + '.tmp')
    tmp.write_text(json.dumps(state, indent=2)); tmp.replace(path / 'state.json')
    return state


@contextlib.contextmanager
def locked():
    RUNS.mkdir(exist_ok=True)
    with (RUNS / '.queue.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def list_runs():
    RUNS.mkdir(exist_ok=True)
    rows = []
    for p in RUNS.glob('*/state.json'):
        try: rows.append(json.loads(p.read_text()))
        except (ValueError, OSError): continue
    return sorted(rows, key=lambda r: r['created_at'], reverse=True)


def create(settings):
    category = settings.get('category', 'cartoons')
    if category not in CATEGORIES: raise ValueError('Choose cartoons or gaming.')
    count = int(settings.get('count', 3))
    if not 1 <= count <= 6: raise ValueError('Choose between 1 and 6 clips.')
    mode = settings.get('mode', 'publish')
    if mode not in ('publish', 'drafts', 'test'): raise ValueError('Invalid posting mode.')
    # This installation is bound to the account the user selected in this chat.
    account = json.loads((ROOT / 'automation-config.json').read_text())['account']
    with locked():
        current = next((r for r in list_runs() if r['status'] in ACTIVE), None)
        if current: raise ValueError('A run is already queued or working. Wait for it or stop it first.')
        state = dict(id=uuid.uuid4().hex[:24], status='queued', stage='queued',
                     message='Waiting for Codex to pick up your Start request.', created_at=now(),
                     settings=dict(category=category, count=count, mode=mode, account=account,
                                   use_claude=settings.get('use_claude') is True,
                                   use_gemini=settings.get('use_gemini') is True),
                     source=None, job_id=None, plan=[], attempts=[], receipts=[])
        return save(state)


def claim(run_id):
    with locked():
        state = read(run_id)
        if state['status'] != 'queued': raise ValueError('This run is not queued. Do not repeat it.')
        other = next((r for r in list_runs() if r['id'] != run_id and r['status'] == 'working'), None)
        if other: raise ValueError('Another run is working.')
        state.update(status='working', stage='finding', message='Codex is finding a source video.')
        return save(state)


def update(run_id, stage, message):
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('The run is stopped or awaiting attention.')
        state.update(stage=stage, message=message[:500])
        return save(state)


def record_source(run_id, url, title):
    from urllib.parse import urlparse, parse_qs
    u = urlparse(url)
    if u.scheme != 'https' or u.hostname not in ('www.youtube.com', 'youtube.com', 'youtu.be'):
        raise ValueError('Automatic discovery currently requires a public YouTube video.')
    video_id = u.path.strip('/') if u.hostname == 'youtu.be' else parse_qs(u.query).get('v', [''])[0]
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id): raise ValueError('Use a direct YouTube video link.')
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('The run is not working.')
        if state['attempts']: raise ValueError('Cannot change a source after uploading has started.')
        for prior in list_runs():
            if prior['id'] != run_id and (prior.get('source') or {}).get('id') == video_id and prior.get('receipts'):
                raise ValueError('This source was already used by an automatic run. Pick another.')
        state['source'] = dict(id=video_id, url='https://www.youtube.com/watch?v='+video_id, title=title[:250])
        return save(state)


def attach_job(run_id, job_id):
    if not ID.fullmatch(job_id): raise ValueError('Invalid clip job ID.')
    job = json.loads((ROOT/'jobs'/job_id/'state.json').read_text())
    if job['status'] != 'done': raise ValueError('ClipZura has not finished this job yet.')
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('The run is not working.')
        if state['attempts']: raise ValueError('Cannot change clips after uploading has started.')
        if len(job['clips']) > state['settings']['count']: raise ValueError('Job has more clips than requested.')
        state.update(job_id=job_id, stage='reviewing', message='Reviewing complete clips and writing captions.')
        return save(state)


def set_plan(run_id, rows):
    with locked():
        state = read(run_id)
        if state['status'] != 'working' or not state.get('job_id'): raise ValueError('Attach a completed job first.')
        if state['attempts']: raise ValueError('Cannot change the posting plan after uploading has started.')
        jobdir = ROOT/'jobs'/state['job_id']
        job = json.loads((jobdir/'state.json').read_text())
        files = {c['name'] for c in job['clips']}
        if not rows or len(rows) > state['settings']['count']: raise ValueError('Invalid number of posting items.')
        if {r['file'] for r in rows} != files or len(rows) != len(files):
            raise ValueError('The plan must include each exported clip exactly once.')
        plan = []
        for row in rows:
            tags = row['hashtags']
            if not isinstance(tags, list) or not 2 <= len(tags) <= 5 or len(set(t.lower() for t in tags)) != len(tags):
                raise ValueError('Use 2–5 distinct, relevant hashtags per clip.')
            if not all(isinstance(t, str) and TAG.fullmatch(t) for t in tags):
                raise ValueError('Hashtags must be single tokens: for example #BugsBunny, never #bugs bunny.')
            description = row['description'].strip()
            if not description or '#' in description: raise ValueError('Keep hashtags in the hashtag list.')
            caption = description + '\n\n' + ' '.join(tags)
            if len(caption) > 2200: raise ValueError('Caption is too long.')
            media = jobdir/row['file']
            digest = hashlib.sha256()
            with media.open('rb') as f:
                for block in iter(lambda:f.read(1024*1024), b''): digest.update(block)
            plan.append(dict(file=row['file'], description=description, hashtags=tags, caption=caption,
                             sha256=digest.hexdigest(), hashtag_evidence=row.get('hashtag_evidence', [])))
        state.update(plan=plan, stage='ready', message='Clips and posting text are ready for TikTok.')
        return save(state)


def attempt(run_id, filename):
    """Persist BEFORE clicking Post/Save draft; never automatically retry ambiguity."""
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('Run is stopped; do not upload or post.')
        if state['settings']['mode'] == 'test': raise ValueError('Test mode cannot upload or post.')
        item = next((r for r in state['plan'] if r['file'] == filename), None)
        if not item: raise ValueError('Clip is not in the posting plan.')
        for r in list_runs():
            if any(a['sha256'] == item['sha256'] for a in r.get('attempts', [])):
                raise ValueError('This exact clip already has a posting attempt. Check TikTok; do not repeat it.')
        state['attempts'].append(dict(file=filename, sha256=item['sha256'], started_at=now(), status='pending'))
        state.update(stage='posting', message='Uploading and verifying TikTok posts.' if state['settings']['mode']=='publish' else 'Saving TikTok drafts.')
        return save(state)


def ready_to_post(run_id, filename, evidence=None):
    """After upload, check every hashtag BEFORE the final Post/Save click."""
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('Run is stopped; do not post.')
        item = next((r for r in state['plan'] if r['file'] == filename), None)
        attempt = next((a for a in state['attempts'] if a['file'] == filename and a['status']=='pending'), None)
        if not item or not attempt: raise ValueError('A pending upload attempt is required.')
        observations = evidence if evidence is not None else item['hashtag_evidence']
        seen = {e.get('tag', '').lower() for e in observations if isinstance(e, dict)
                and e.get('observed') and str(e.get('url', '')).startswith('https://www.tiktok.com/')}
        if any(t.lower() not in seen for t in item['hashtags']):
            raise ValueError('Verify every relevant hashtag in TikTok before posting.')
        item['hashtag_evidence'] = observations
        attempt['ready_at'] = now()
        return save(state)


def receipt(run_id, filename, caption, url='', draft_title=''):
    with locked():
        state = read(run_id)
        # Allow recording a completed post after Stop, so the history stays honest.
        item = next((r for r in state['plan'] if r['file'] == filename), None)
        item_attempt = next((a for a in state['attempts'] if a['file'] == filename), None)
        if not item or not item_attempt: raise ValueError('Record the attempt before the receipt.')
        if not item_attempt.get('ready_at'): raise ValueError('Verify hashtags before posting and recording the receipt.')
        if any(r['file'] == filename for r in state['receipts']): raise ValueError('Receipt already recorded.')
        if ' '.join(caption.split()) != ' '.join(item['caption'].split()):
            raise ValueError('The verified TikTok caption differs from the plan.')
        mode = state['settings']['mode']
        if mode == 'publish':
            pattern = r'https://www\.tiktok\.com/@'+re.escape(state['settings']['account'])+r'/video/\d+'
            if not re.fullmatch(pattern, url): raise ValueError('A verified post URL for the configured account is required.')
        elif mode == 'drafts':
            if not draft_title: raise ValueError('Verify the saved draft title in TikTok first.')
        else: raise ValueError('Test mode has no publishing receipts.')
        item_attempt['status'] = 'verified'
        state['receipts'].append(dict(file=filename, sha256=item['sha256'], caption=caption,
                                     url=url, draft_title=draft_title, verified_at=now()))
        return save(state)


def confirm_public(run_id, filename, visibility):
    """Record the observed Studio privacy after platform review finishes."""
    if visibility != 'Everyone':
        raise ValueError('Wait for TikTok review and verify Everyone before confirming a public post.')
    with locked():
        state = read(run_id)
        if state['settings']['mode'] != 'publish': raise ValueError('This is not a publishing run.')
        item = next((r for r in state['receipts'] if r['file'] == filename), None)
        if not item: raise ValueError('Record the actual post receipt first.')
        item.update(publication_status='public', visibility=visibility, public_verified_at=now())
        return save(state)


def finish(run_id):
    with locked():
        state = read(run_id)
        if state['status'] != 'working': raise ValueError('Run is not working.')
        if not state['plan']: raise ValueError('There is no reviewed posting plan.')
        if state['settings']['mode'] != 'test' and {r['file'] for r in state['receipts']} != {r['file'] for r in state['plan']}:
            raise ValueError('Not every planned clip has a verified receipt.')
        mode=state['settings']['mode']
        if mode == 'publish' and any(r.get('publication_status') != 'public' or r.get('visibility') != 'Everyone'
                                     for r in state['receipts']):
            raise ValueError('Not every post has been verified public after TikTok review.')
        state.update(status='done', stage='done', message='Test complete — no uploads or posts.' if mode=='test' else
                     f"Verified {len(state['receipts'])} TikTok {'posts' if mode=='publish' else 'drafts'}.")
        return save(state)


def stop(run_id, message='Stopped. Any existing posts or drafts are kept.', *, attention=False):
    with locked():
        state = read(run_id)
        if state['status'] == 'done': return state
        state.update(status='needs_attention' if attention else 'stopped', stage='attention' if attention else 'stopped', message=message[:500])
        return save(state)


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['list','claim','update','source','job','plan','attempt','ready','receipt','public','finish','attention'])
    p.add_argument('run_id',nargs='?');p.add_argument('values',nargs='*');args=p.parse_args()
    if args.action=='list': result=list_runs()
    elif args.action=='claim': result=claim(args.run_id)
    elif args.action=='update': result=update(args.run_id,*args.values)
    elif args.action=='source': result=record_source(args.run_id,*args.values)
    elif args.action=='job': result=attach_job(args.run_id,*args.values)
    elif args.action=='plan': result=set_plan(args.run_id,json.loads(Path(args.values[0]).read_text()))
    elif args.action=='attempt': result=attempt(args.run_id,*args.values)
    elif args.action=='ready': result=ready_to_post(args.run_id,**json.loads(Path(args.values[0]).read_text()))
    elif args.action=='receipt': result=receipt(args.run_id,**json.loads(Path(args.values[0]).read_text()))
    elif args.action=='public': result=confirm_public(args.run_id,*args.values)
    elif args.action=='finish': result=finish(args.run_id)
    else: result=stop(args.run_id,' '.join(args.values),attention=True)
    print(json.dumps(result,indent=2))


if __name__=='__main__': main()
