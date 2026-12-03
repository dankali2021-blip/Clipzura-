"""Local product edits and original 3D town stories. No paid AI calls."""
import json
import re
import threading
import time
import math
import shutil
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
JOBS = ROOT / 'studio-jobs'
JOBS.mkdir(exist_ok=True)
_LEGACY_FFMPEG = ROOT.parent / 'clipzure-2026-11-18/bin/ffmpeg'
FFMPEG = _LEGACY_FFMPEG if _LEGACY_FFMPEG.exists() else Path(shutil.which('ffmpeg') or '/missing/ffmpeg')
ID = re.compile(r'^[a-f0-9]{24}$')
VOICE_MODELS={'Kokoro Michael':'am_michael','Kokoro Fenrir':'am_fenrir','Kokoro George':'bm_george'}
VOICES = {'Samantha', 'Daniel', 'Karen'} | set(VOICE_MODELS)
GUARD = threading.Lock()
RENDER_LOCK = threading.Lock()
TEMPLATES = {
    'truth_hair': dict(title='Every lie changes your hair color', beats=[
        'In this town, every lie changes your hair color.',
        'Mine had always stayed brown.',
        'Then my sister asked if I liked her terrible painting.',
        'I said yes. My hair turned every color at once.'], visuals=[
        'Waist-up tracking shot on a colorful suburban sidewalk. Rainbow-haired neighbors gossip behind the young man as he proudly points to his own black hair.',
        'Close-up of the same young man confidently running a hand through his thick black hair. One eyebrow raised, amused smile, slight camera push-in.',
        'Medium two-shot. His adult sister with long dark braids and an orange hoodie proudly presents her hilariously messy colorful painting. He winces, then forces a big smile and a hesitant thumbs-up.',
        'Close-up: the young man\'s black hair magically turns bright rainbow stripes. His eyes widen and his fake smile drops. Camera pulls back slightly to include his sister laughing beside the painting.']),
    'name_coins': dict(title='I changed my name to Free Pizza', beats=[
        'In this town, you get a coin whenever someone says your name.',
        'Nobody ever said mine.',
        'So I changed my name to Free Pizza.',
        'By lunchtime, I could afford the whole restaurant.'], visuals=[
        'Medium shot of a busy suburban street. Golden coins pop into the hands of excited neighbors while the young man looks on, curious.',
        'Close-up of the young man waiting with an empty hand. Other neighbors walk past. He looks disappointed, then suddenly has an idea.',
        'The young man grins outside a colorful pizza restaurant, holding a pizza box. A crowd of excited blocky neighbors turns toward him.',
        'Camera pushes in on the young man laughing as a shower of golden coins piles into his arms outside the pizza restaurant.']),
    'promise_shadow': dict(title='The promise that stole my shadow', beats=[
        'In this town, your shadow disappears when you break a promise.',
        'Mine vanished on the way to school.',
        'I remembered the plant I promised to water.',
        'One watering can later, my shadow came running back.'], visuals=[
        'Medium shot on a sunny suburban sidewalk. The young man notices crisp shadows behind everyone around him.',
        'The young man stops, looks down, and realizes his own shadow is missing. Camera tilts from his shoes up to his surprised face.',
        'The young man runs to a drooping potted plant on a front porch. He picks up a bright watering can and begins watering it.',
        'The plant perks up. The young man looks down as his shadow returns to the sidewalk. He smiles with relief and waves.']),
    'parcel': dict(title='The delivery nobody wanted', beats=[
        'In this town, every delivery came with one rule. Never open the purple package.',
        'Milo had carried it past twelve houses. Nobody would even touch it. Then he noticed the smallest house on the street.',
        'The girl at the door did not look scared. She had been waiting all week. The package was from her brother, who lived far away.',
        'Inside was a tiny handmade town, with both of their houses side by side. The scariest package in town was just a way to feel closer.']),
    'kindness': dict(title='The town with one empty house', beats=[
        'In this town, one house stayed empty for years. Every morning, someone still left a parcel at its door.',
        'Milo decided to find out why. He followed the delivery route until he reached the old post office.',
        'The owner explained that the family had moved away. Their neighbors were saving a welcome gift, just in case they ever came back.',
        'That afternoon, a moving van stopped outside the empty house. Before anyone could say hello, Milo was already running over with the parcel.']),
    'neighbor': dict(title='The neighbor nobody waved at', beats=[
        'In this town, the new neighbor never waved back. Everyone decided he was rude, except Milo.',
        'One day a parcel arrived at the wrong house. Milo walked it over himself, instead of leaving it by the road.',
        'The neighbor smiled and pointed to his ears. He could not hear Milo calling from across the street.',
        'The next morning, the whole street learned a new way to say hello. The quietest house in town finally felt like home.'])
}


def write_state(jid, **updates):
    with GUARD:
        folder = JOBS / jid
        folder.mkdir(exist_ok=True)
        path = folder / 'state.json'
        state = json.loads(path.read_text()) if path.exists() else {'id': jid, 'created_at': time.time()}
        if state.get('status')=='stopped':return state
        state.update(updates, updated_at=time.time())
        tmp = folder / 'state.tmp'; tmp.write_text(json.dumps(state, indent=2)); tmp.replace(path)
        return state


def list_jobs():
    rows = []
    for path in JOBS.glob('*/state.json'):
        try: rows.append(json.loads(path.read_text()))
        except (OSError, ValueError): pass
    return sorted(rows, key=lambda x: x['created_at'], reverse=True)[:12]


def stop(jid):
    if not ID.fullmatch(jid):raise ValueError('Invalid render ID.')
    path=JOBS/jid/'state.json'
    if not path.exists():raise ValueError('Render not found.')
    state=json.loads(path.read_text())
    if state['status'] in ('done','error','stopped'):return state
    result=write_state(jid,status='stopped',message='Stopped. Saved inputs and completed scenes are kept.')
    try:
        import local_ai
        queue=local_ai.request('/queue')
        ids={json.loads(p.read_text())['prompt_id'] for p in (JOBS/jid).glob('ai-scene-*/comfy-request.json')}
        for item in queue.get('queue_running',[]):
            if item[1] in ids:local_ai.request('/interrupt',{'prompt_id':item[1]})
        pending=[item[1] for item in queue.get('queue_pending',[]) if item[1] in ids]
        if pending:local_ai.request('/queue',{'delete':pending})
    except (OSError,ValueError,KeyError):pass
    return result


def validate(form, has_asset=False):
    kind = form.get('kind')
    if kind not in ('shop', 'story'): raise ValueError('Choose Shop or 3D Stories.')
    if form.get('voice', 'Samantha') not in VOICES: raise ValueError('Choose an available voice.')
    if kind == 'shop':
        if not has_asset: raise ValueError('Upload your product photo or demo video first.')
        if not str(form.get('product', '')).strip(): raise ValueError('Add a product name.')
        link = str(form.get('product_url', '')).strip()
        if link and (urlparse(link).scheme != 'https' or not urlparse(link).hostname):
            raise ValueError('Use a complete https product link.')
        if not str(form.get('features', '')).strip(): raise ValueError('Add at least one accurate product detail.')
    else:
        if form.get('template', 'parcel') not in TEMPLATES: raise ValueError('Choose a story template.')
        if form.get('story_engine','basic') not in ('basic','comfy','reference'):raise ValueError('Choose an available animation engine.')
        if form.get('story_engine')=='reference' and form.get('template','truth_hair')!='truth_hair':
            raise ValueError('The reference scene pack currently supports the hair-color story.')
        if form.get('story_engine')=='reference':
            import reference_ai
            if not reference_ai.creation_ready():raise ValueError('The first reference-animation test is still being checked. New renders will be enabled after review.')
            script=str(form.get('script','')).strip()
            if script and len([x for x in script.splitlines() if x.strip()])!=4:
                raise ValueError('Keep four narration paragraphs, one for each reference shot.')
        if form.get('avatar_style','classic') not in ('classic','streetwear'):raise ValueError('Choose an available avatar look.')
        if form.get('story_engine','basic')=='basic' and form.get('template') in ('name_coins','promise_shadow'):
            raise ValueError('This story needs the ComfyUI engine. Game avatars currently support the hair-color story.')
    script = str(form.get('script', '')).strip()
    if len(script.split()) > 190: raise ValueError('Keep narration under 190 words for a short video.')
    if len(script) > 2200: raise ValueError('The script is too long.')
    return kind


def narration(folder, beats, voice, engine):
    clips, durations, words, cursor = [], [], [], 0.0
    for i, line in enumerate(beats):
        neural=voice in VOICE_MODELS
        txt, audio = folder / f'line-{i}.txt', folder / f'line-{i}{".wav" if neural else ".aiff"}'
        txt.write_text(line)
        if neural:
            python=ROOT/'local-ai/venv/bin/python'
            if not python.exists():raise ValueError('The free neural narrator is not installed yet.')
            engine['run']([str(python),str(ROOT/'free_voice.py'),str(txt),str(audio),'--voice',VOICE_MODELS[voice]],timeout=300)
        else:
            engine['run'](['/usr/bin/say', '-v', voice, '-r', '175', '-o', str(audio), '-f', str(txt)], timeout=120)
        seconds = engine['duration'](audio)
        if seconds <= 0: raise ValueError('The local narrator did not produce audio.')
        tokens = line.split()
        weights = [max(2, len(t)) + (3 if t.endswith(('.', '!', '?', ',')) else 0) for t in tokens]
        unit = max(.1, seconds - .18) / max(1, sum(weights))
        at = cursor
        for token, weight in zip(tokens, weights):
            end = at + unit * weight
            words.append(dict(start=at, end=end, text=token)); at = end
        clips.append(audio); durations.append(seconds); cursor += seconds
    command = [str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error']
    for audio in clips: command += ['-i', str(audio)]
    command += ['-filter_complex', ''.join(f'[{i}:a]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[a]',
                '-map', '[a]', str(folder / 'narration.wav')]
    engine['run'](command, timeout=180)
    return durations, words


def ai_story_picture(jid,folder,form,template,beats,durations,engine):
    import local_ai
    import shutil
    if shutil.disk_usage(ROOT).free<1024**3:raise ValueError('Free at least 1 GB of disk space before rendering AI video.')
    local_ai.start()
    scenes=[]
    outfit='messy black swept hair, a blue headband, blue sporty sweatshirt and trousers, white sneakers' if form.get('avatar_style','classic')=='classic' else 'thick tousled black hair, a textured grey hoodie with drawstrings and pocket, distressed black jeans and chunky white sneakers'
    identity=('Polished Roblox R6-style 3D game animation. Same adult male avatar in every shot: cylindrical tan head, expressive drawn eyes and mouth, broad blocky limbs, '+outfit+'. Detailed hair and clothing, colorful suburban houses with pitched roofs, crisp daylight, eye-level close-up acting, smooth movement, vertical framing. No text, logos or watermark. ')
    for i,(line,seconds) in enumerate(zip(beats,durations)):
        if json.loads((folder/'state.json').read_text()).get('status')=='stopped':raise ValueError('Stopped by the user.')
        write_state(jid,message=f'Free AI video · scene {i+1} of {len(beats)} · this can take several minutes…')
        scene_folder=folder/f'ai-scene-{i+1}'
        visuals=template.get('visuals',[])
        original=[x.strip() for x in beats]==template['beats']
        action=visuals[i] if original and i<len(visuals) else 'Animate this story event with clear expressions and gestures: '+line
        prompt=identity+action
        frames=min(81,max(17,4*math.ceil((seconds*16-1)/4)+1))
        receipt=local_ai.submit(scene_folder,prompt,frames=frames,seed=41029+i)
        (scene_folder/'narration.txt').write_text(line)
        while True:
            if json.loads((folder/'state.json').read_text()).get('status')=='stopped':raise ValueError('Stopped by the user.')
            result=local_ai.collect(scene_folder,receipt['prompt_id'])
            if result['status']=='error':raise ValueError(result['error'])
            if result['status']=='done':break
            time.sleep(5)
        source=Path(result['path']);native=engine['duration'](source)
        out=folder/f'ai-scene-{i+1}.mp4'
        # Duration is tied to the complete spoken beat, rather than cutting it off.
        vf=f'setpts={seconds/max(.01,native)}*PTS,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps=24,setsar=1'
        engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-i',str(source),'-vf',vf,'-an','-t',str(seconds),'-c:v','libx264','-crf','18','-preset','fast','-pix_fmt','yuv420p',str(out)],timeout=300)
        scenes.append(out)
    listing=folder/'ai-scenes.txt';listing.write_text(''.join("file '"+p.name+"'\n" for p in scenes))
    engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-f','concat','-safe','0','-i',str(listing),'-c','copy',str(folder/'picture.mp4')],timeout=120)
    engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-i',str(folder/'picture.mp4'),'-frames:v','1',str(folder/'poster.jpg')],timeout=60)
    local_ai.request('/free',{'unload_models':True,'free_memory':True})


def clean_text(value, limit=160):
    return str(value).replace('\\', '').replace('{', '(').replace('}', ')').replace('\n', ' ').replace('\r', ' ')[:limit]


def reference_story_picture(jid, folder, beats, durations, engine):
    import reference_ai
    import local_ai
    pack=ROOT/'production/motion-revision'
    files=['roblox-reference-v3.png','hair-closeup-v3.png','painting-reaction-v3.png','rainbow-reveal-vertical-v3.png']
    motions=[
        'The same Roblox avatar walks forward down the sidewalk for several alternating footsteps. His body travels past the houses and fence, his feet plant and push off, and his arms counter-swing. Eye-level camera tracks backward with natural background parallax.',
        'The same Roblox avatar proudly runs his hand through his brown hair, raises one eyebrow and smiles confidently. Gentle head movement and a small camera push-in. Preserve his face and plain blue hoodie.',
        'The girl lifts her framed drawing toward her brother and smiles. He looks down at the drawing, winces, then forces a polite smile and nods. Clear eye-lines, natural small arm gestures, stable characters and painting.',
        'The boy notices his rainbow hair and takes a startled small step backward with both hands raised. The girl laughs while holding her drawing. Animate their reactions and body movement with grounded feet.'
    ]
    if len(beats)!=4:
        raise ValueError('This reference scene pack has four shots. Use one narration paragraph per shot.')
    scenes=[]
    for i,(name,motion,seconds) in enumerate(zip(files,motions,durations)):
        if json.loads((folder/'state.json').read_text()).get('status')=='stopped':raise ValueError('Stopped by the user.')
        write_state(jid,message=f'Reference animation · shot {i+1} of 4 · local rendering can be slow…')
        scene=folder/f'ai-scene-{i+1}'
        prompt=('Polished Roblox 3D game animation. Preserve the exact characters, sculpted hair, completely unbranded clothing, materials, daylight and neighborhood in the supplied frame. '+motion+' Real character motion, not a still or crossfade. No text, logos or watermark.')
        receipt=reference_ai.submit(scene,pack/name,prompt,frames=33,width=384,height=672,seed=42190+i)
        while True:
            if json.loads((folder/'state.json').read_text()).get('status')=='stopped':raise ValueError('Stopped by the user.')
            result=local_ai.collect(scene,receipt['prompt_id'])
            if result['status']=='error':raise ValueError(result['error'])
            if result['status']=='done':break
            time.sleep(5)
        source=Path(result['path']);native=engine['duration'](source);out=folder/f'reference-shot-{i+1}.mp4'
        vf=f'setpts={seconds/max(.01,native)}*PTS,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps=24,setsar=1'
        engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-i',str(source),'-vf',vf,'-an','-t',str(seconds),'-c:v','libx264','-crf','18','-preset','fast','-pix_fmt','yuv420p',str(out)],timeout=300)
        scenes.append(out)
    listing=folder/'reference-shots.txt';listing.write_text(''.join("file '"+p.name+"'\n" for p in scenes))
    engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-f','concat','-safe','0','-i',str(listing),'-c','copy',str(folder/'picture.mp4')],timeout=120)
    engine['run']([str(FFMPEG),'-y','-hide_banner','-loglevel','error','-i',str(folder/'picture.mp4'),'-frames:v','1',str(folder/'poster.jpg')],timeout=60)
    local_ai.request('/free',{'unload_models':True,'free_memory':True})


def render(jid, form, asset, engine):
    folder = JOBS / jid
    try:
        with RENDER_LOCK:
            if json.loads((folder/'state.json').read_text()).get('status')=='stopped':return
            kind = validate(form, bool(asset))
            write_state(jid, status='working', message='Recording narration with the local voice…')
            if kind == 'story':
                template = TEMPLATES[form.get('template', 'parcel')]
                script = str(form.get('script', '')).strip()
                beats = [x.strip() for x in script.split('\n') if x.strip()] if script else template['beats']
                # Preserve supplied words while fitting the four camera sequences.
                if len(beats) == 1:
                    sentences = re.split(r'(?<=[.!?])\s+', beats[0])
                    beats = [' '.join(sentences[i:i+2]) for i in range(0, len(sentences), 2)]
                beats = beats[:6] if len(beats) <= 6 else beats[:5] + [' '.join(beats[5:])]
                title = str(form.get('title', '')).strip()[:90] or template['title']
            else:
                title = str(form['product']).strip()[:90]
                details = [x.strip(' •-') for x in str(form['features']).splitlines() if x.strip()][:3]
                cta = str(form.get('cta', '')).strip()[:130] or 'See the product details to find out more.'
                custom = str(form.get('script', '')).strip()
                beats = [x.strip() for x in custom.split('\n') if x.strip()] if custom else ['Meet ' + title + '.', *details, cta]
                if sum(len(x.split()) for x in beats) > 190: raise ValueError('Keep the product narration under 190 words.')
            durations, words = narration(folder, beats, form.get('voice', 'Samantha'), engine)
            seconds = sum(durations)
            out = folder / ('ClipZura-Town.mp4' if kind == 'story' else 'ClipZura-Shop.mp4')
            ass = engine['captions'](words, out, 'story' if kind == 'story' else 'clean', '', seconds)
            if kind == 'story':
                if form.get('story_engine')=='reference':
                    reference_story_picture(jid,folder,beats,durations,engine)
                elif form.get('story_engine','basic')=='comfy':
                    ai_story_picture(jid,folder,form,template,beats,durations,engine)
                else:
                    write_state(jid, message='Animating the game avatars and expressions…')
                    cfg = dict(durations=durations, theme=form.get('theme', 'day'), avatar_style=form.get('avatar_style','classic'), width=1080, height=1920,
                               fps=24, template=form.get('template', 'parcel'), poster=str(folder / 'poster.jpg'))
                    (folder / 'render.json').write_text(json.dumps(cfg))
                    binary = ROOT / 'town-renderer'
                    if not binary.exists(): raise ValueError('The local 3D renderer needs to be built first.')
                    engine['run']([str(binary), str(folder / 'render.json'), str(folder / 'picture.mp4'), str(FFMPEG)], timeout=1800)
                engine['run']([str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error', '-i', str(folder / 'picture.mp4'),
                               '-i', str(folder / 'narration.wav'), '-vf', f"ass='{ass}'", '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
                               '-c:a', 'aac', '-ar', '48000', '-b:a', '160k', '-shortest', '-movflags', '+faststart', str(out)], timeout=900)
                description = title + '\nAn original blocky town story. Follow for the next story!'
                tags = ['#3DAnimation', '#TownStories', '#AnimatedStory']
                camera_names=['Town tracking shot','Character close-up','Two-shot reaction','Twist reveal']
                storyboard = [dict(shot=i+1, narration=line, seconds=round(d,2), camera=camera_names[i%4])
                              for i,(line,d) in enumerate(zip(beats,durations))]
            else:
                write_state(jid, message='Building your portrait product video and captions…')
                affiliate = str(form.get('affiliate', 'true')).lower() == 'true'
                disclosure = 'Ad · I may earn a commission.' if affiliate else 'Ad · Product showcase'
                # Product titles and disclosure are separate from spoken captions.
                with ass.open('a') as handle:
                    handle.write(f'\nDialogue: 2,0:00:00.00,{engine["ass_stamp"](seconds)},Caption,,0,0,0,,{{\\an8\\pos(540,160)\\fs64\\bord0\\shad0\\1c&H00302A20&}}{clean_text(title,45)}')
                    handle.write(f'\nDialogue: 2,0:00:00.00,{engine["ass_stamp"](seconds)},Caption,,0,0,0,,{{\\an8\\pos(540,1770)\\fs34\\bord0\\shad0\\1c&H005B554F&}}{disclosure}')
                image = asset.suffix.lower() in ('.jpg','.jpeg','.png','.webp')
                inputs = ['-loop','1'] if image else ['-stream_loop','-1']
                command = [str(FFMPEG), '-y', '-hide_banner', '-loglevel', 'error', *inputs, '-i', str(asset), '-i', str(folder / 'narration.wav')]
                motion = f",zoompan=z='1+0.025*on/{max(1,int(seconds*24))}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={int(seconds*24)+1}:s=950x1120:fps=24" if image else ',fps=24'
                vf = f"[0:v]scale=950:1120:force_original_aspect_ratio=decrease:flags=lanczos,pad=950:1120:(ow-iw)/2:(oh-ih)/2:color=0xEEEAF4{motion},pad=1080:1920:(ow-iw)/2:360:color=0xEEEAF4,drawbox=x=45:y=1462:w=990:h=170:color=0x161525@0.88:t=fill,ass='{ass}',setsar=1[v]"
                engine['run'](command + ['-filter_complex',vf,'-map','[v]','-map','1:a','-t',str(seconds),'-c:v','libx264','-preset','fast','-crf','18',
                                        '-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-b:a','160k','-movflags','+faststart',str(out)], timeout=900)
                description = title + '\n' + ('I may earn a commission from purchases.\n' if affiliate else '') + cta
                if form.get('product_url'): description += '\n' + str(form['product_url']).strip()
                tags = ['#ad', '#TikTokShop', '#ProductShowcase']
                storyboard = [dict(shot=i+1,narration=line,seconds=round(d,2)) for i,(line,d) in enumerate(zip(beats,durations))]
            (folder / 'storyboard.json').write_text(json.dumps(storyboard, indent=2))
            (folder / 'posting.txt').write_text(description + '\n\n' + ' '.join(tags))
            ass.unlink(missing_ok=True)
            (folder / 'picture.mp4').unlink(missing_ok=True)
            write_state(jid, status='done', message='Ready to preview and download.', title=title, seconds=round(seconds,1),
                        output=out.name, srt=out.with_suffix('.srt').name, description=description, hashtags=tags, storyboard=storyboard,
                        generator=('Reference AI · Wan I2V' if form.get('story_engine')=='reference' else 'ComfyUI · Wan 2.1' if form.get('story_engine')=='comfy' else 'Original game avatars') if kind=='story' else 'Local studio',
                        voice=form.get('voice','Samantha'),
                        avatar_style=('reference' if form.get('story_engine')=='reference' else form.get('avatar_style','classic')) if kind=='story' else None,
                        ai_native_size=[384,672] if kind=='story' and form.get('story_engine') in ('comfy','reference') else None)
    except Exception as exc:
        detail = getattr(exc, 'stderr', None) or str(exc)
        if isinstance(detail, bytes): detail = detail.decode('utf-8', 'replace')
        (folder / 'error-log.txt').write_text(str(detail)[-10000:])
        write_state(jid, status='error', message='Could not finish this render. Your inputs are saved; see the error details.', error=str(detail)[-1200:])
