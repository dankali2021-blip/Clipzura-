"""Fixed, local-only ComfyUI video graph. No provider keys or paid API nodes."""
import json
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parent
AI=ROOT/'local-ai'
COMFY=AI/'ComfyUI'
BASE='http://127.0.0.1:8188'
MODEL='wan2.1_t2v_1.3B_fp16.safetensors'
ENCODER='umt5-xxl-encoder-Q3_K_M.gguf'
VAE='wan_2.1_vae.safetensors'
FILES=[COMFY/'models/diffusion_models'/MODEL,COMFY/'models/text_encoders'/ENCODER,
       COMFY/'models/vae'/VAE,AI/'kokoro/kokoro-v1.0.onnx',AI/'kokoro/voices-v1.0.bin',AI/'venv/bin/python',AI/'installation.json']


def ready():return all(p.is_file() for p in FILES)


def request(path,body=None,timeout=15):
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=timeout) as response:
            raw=response.read()
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        raise ValueError('ComfyUI rejected the graph: '+exc.read().decode()[:1500]) from exc


def start():
    if not ready():raise ValueError('Free AI models are not fully installed yet.')
    try:
        request('/system_stats',timeout=3);return
    except (OSError,ValueError):pass
    log=(AI/'comfy.log').open('ab')
    subprocess.Popen([str(AI/'venv/bin/python'),str(COMFY/'main.py'),'--listen','127.0.0.1','--port','8188',
                      '--disable-auto-launch','--disable-partner-nodes','--lowvram','--cpu-vae','--cache-none',
                      '--preview-method','none'],cwd=COMFY,stdout=log,stderr=log,start_new_session=True)
    for _ in range(90):
        time.sleep(1)
        try:request('/system_stats',timeout=2);return
        except (OSError,ValueError):pass
    raise ValueError('The local ComfyUI server did not start. See local-ai/comfy.log.')


def video_graph(prompt,frames=65,seed=41029,width=384,height=672,prefix='ClipZura',steps=24):
    if frames<5 or frames>81 or (frames-1)%4:raise ValueError('Use 5–81 frames in groups of four plus one.')
    return {
        'model':{'class_type':'UNETLoader','inputs':{'unet_name':MODEL,'weight_dtype':'default'}},
        'sampling':{'class_type':'ModelSamplingSD3','inputs':{'model':['model',0],'shift':8.0}},
        'encoder':{'class_type':'CLIPLoaderGGUF','inputs':{'clip_name':ENCODER,'type':'wan'}},
        'vae':{'class_type':'VAELoader','inputs':{'vae_name':VAE}},
        'positive':{'class_type':'CLIPTextEncode','inputs':{'clip':['encoder',0],'text':prompt}},
        'negative':{'class_type':'CLIPTextEncode','inputs':{'clip':['encoder',0],'text':'blurry, still image, low quality, text, subtitles, watermark, extra limbs, deformed face, realistic human, Lego toy, tiny distant characters, changing clothes'}},
        'latent':{'class_type':'EmptyHunyuanLatentVideo','inputs':{'width':width,'height':height,'length':frames,'batch_size':1}},
        'sample':{'class_type':'KSampler','inputs':{'model':['sampling',0],'positive':['positive',0],'negative':['negative',0],
                    'latent_image':['latent',0],'seed':seed,'steps':steps,'cfg':6.0,'sampler_name':'uni_pc','scheduler':'simple','denoise':1.0}},
        'decode':{'class_type':'VAEDecode','inputs':{'samples':['sample',0],'vae':['vae',0]}},
        'save':{'class_type':'SaveWEBM','inputs':{'images':['decode',0],'filename_prefix':prefix,'fps':16.0,'codec':'vp9','crf':16.0}}
    }


def submit(folder,prompt,frames=65,seed=41029,steps=24):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    receipt=folder/'comfy-request.json'
    if receipt.exists():return json.loads(receipt.read_text())
    attempt=folder/'comfy-attempt.json'
    if attempt.exists():raise ValueError('A previous submission result is uncertain. Check the local ComfyUI queue before retrying.')
    start()
    graph=video_graph(prompt,frames,seed,prefix='ClipZura/'+folder.name,steps=steps)
    (folder/'comfy-graph.json').write_text(json.dumps(graph,indent=2))
    attempt.write_text(json.dumps({'submitted_at':time.time(),'client_id':'clipzura-local'}))
    result=request('/prompt',{'prompt':graph,'client_id':'clipzura-local'})
    if not result.get('prompt_id'):raise ValueError('ComfyUI did not accept this render: '+str(result)[:800])
    receipt.write_text(json.dumps(result,indent=2));return result


def outcome(prompt_id):
    data=request('/history/'+urllib.parse.quote(prompt_id))
    item=data.get(prompt_id)
    if not item:
        queue=request('/queue')
        active=[q[1] for key in ('queue_running','queue_pending') for q in queue.get(key,[])]
        if prompt_id in active:return {'status':'working'}
        # Avoid mistaking a just-completed render for a lost request.
        item=request('/history/'+urllib.parse.quote(prompt_id)).get(prompt_id)
        if not item:return {'status':'error','error':'This saved render is no longer in ComfyUI’s queue or history. Review it before starting another render.'}
    status=item.get('status',{})
    if status.get('status_str')=='error':
        messages=status.get('messages',[])
        detail=next((v.get('exception_message','Render failed') for k,v in messages if k=='execution_error'),'Local AI render failed.')
        return {'status':'error','error':detail}
    outputs=item.get('outputs',{}).get('save',{})
    files=outputs.get('images') or outputs.get('gifs') or outputs.get('videos') or []
    return {'status':'done','files':files} if files else {'status':'working'}


def collect(folder,prompt_id):
    result=outcome(prompt_id)
    if result['status']!='done':return result
    item=result['files'][0]
    query=urllib.parse.urlencode({k:item[k] for k in ('filename','subfolder','type') if k in item})
    out=Path(folder)/('ai-motion'+Path(item['filename']).suffix)
    with urllib.request.urlopen(BASE+'/view?'+query,timeout=60) as response:out.write_bytes(response.read())
    return dict(result,path=str(out))
