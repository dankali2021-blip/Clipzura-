"""Free local image-conditioned animation using a fixed ComfyUI graph."""
import json
import hashlib
import shutil
import time
from pathlib import Path

import local_ai

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / 'local-ai/reference-models-installed.json'
REVIEW = ROOT / 'production/motion-revision/reference-review.json'


def ready():
    try:
        installed()
        return True
    except (OSError, ValueError, KeyError):
        return False


def creation_ready():
    try:
        return ready() and json.loads(REVIEW.read_text()).get('approved') is True
    except (OSError, ValueError, KeyError):
        return False


def installed():
    if not MANIFEST.is_file():
        raise ValueError('The reference-animation weights are still downloading.')
    rows = json.loads(MANIFEST.read_text())['files']
    for row in rows:
        path = Path(row['local_path'])
        if not path.is_file() or path.stat().st_size != row['size']:
            raise ValueError('Reference-animation model is missing or incomplete: ' + row['role'])
    return {row['role']: Path(row['local_path']).name for row in rows}


def graph(prompt, image_name, frames=33, width=384, height=672, seed=42190):
    if frames < 5 or frames > 81 or (frames - 1) % 4:
        raise ValueError('Use 5–81 frames in groups of four plus one.')
    if width % 16 or height % 16 or min(width, height) < 128:
        raise ValueError('Frame dimensions must be multiples of 16.')
    if Path(image_name).name != image_name:
        raise ValueError('Use an image in the local ComfyUI input directory.')
    models = installed()
    g = local_ai.video_graph(prompt, frames=frames, seed=seed, width=width, height=height,
                             prefix='ClipZura/reference-walking-test', steps=4)
    g['model'] = {'class_type': 'UnetLoaderGGUF', 'inputs': {'unet_name': models['unet']}}
    g['lora'] = {'class_type': 'LoraLoaderModelOnly', 'inputs': {
        'model': ['model', 0], 'lora_name': models['lora'], 'strength_model': 1.0}}
    g['sampling']['inputs'] = {'model': ['lora', 0], 'shift': 5.0}
    g['negative']['inputs']['text'] = ('static image, walking in place, sliding feet, crossfade, '
        'changing clothes, changing face, human proportions, extra limbs, deformed face, text, logos, watermark')
    g['image'] = {'class_type': 'LoadImage', 'inputs': {'image': image_name}}
    g['vision'] = {'class_type': 'CLIPVisionLoader', 'inputs': {'clip_name': models['vision']}}
    g['vision_encode'] = {'class_type': 'CLIPVisionEncode', 'inputs': {
        'clip_vision': ['vision', 0], 'image': ['image', 0], 'crop': 'none'}}
    g['latent'] = {'class_type': 'WanImageToVideo', 'inputs': {
        'positive': ['positive', 0], 'negative': ['negative', 0], 'vae': ['vae', 0],
        'width': width, 'height': height, 'length': frames, 'batch_size': 1,
        'start_image': ['image', 0], 'clip_vision_output': ['vision_encode', 0]}}
    g['sample']['inputs'].update(positive=['latent', 0], negative=['latent', 1],
        latent_image=['latent', 2], cfg=1.0, sampler_name='lcm', scheduler='simple')
    return g


def submit(folder, image, prompt, **settings):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / 'comfy-request.json'
    if receipt.exists():
        return json.loads(receipt.read_text())
    attempt = folder / 'comfy-attempt.json'
    if attempt.exists():
        raise ValueError('A previous submission is uncertain. Review its saved request before retrying.')
    installed()
    source = Path(image)
    if not source.is_file():
        raise ValueError('Reference image not found.')
    token = hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:16]
    target_name = 'clipzura-reference-' + token + source.suffix.lower()
    inputs = local_ai.COMFY / 'input'; inputs.mkdir(exist_ok=True)
    shutil.copy2(source, inputs / target_name)
    g = graph(prompt, target_name, **settings)
    (folder / 'comfy-graph.json').write_text(json.dumps(g, indent=2))
    local_ai.start()
    attempt.write_text(json.dumps({'submitted_at': time.time(), 'engine': 'local-reference-ai'}))
    result = local_ai.request('/prompt', {'prompt': g, 'client_id': 'clipzura-local-reference'})
    if not result.get('prompt_id'):
        raise ValueError('ComfyUI did not accept the reference animation: ' + str(result)[:800])
    receipt.write_text(json.dumps(result, indent=2))
    return result
