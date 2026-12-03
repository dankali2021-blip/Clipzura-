(() => {
  const byId = id => document.getElementById(id);
  const names = {dashboard:'DASHBOARD',clips:'CLIP STUDIO',shop:'TIKTOK SHOP',story:'3D STORIES',library:'VIDEO LIBRARY'};
  let templates = {}, jobs = [], timer = null, freeReady=false, referenceReady=false, librarySignature=null;
  const watched = new Map();
  function switchMode(mode) {
    if (!names[mode]) mode='clips';
    document.querySelectorAll('.workspace').forEach(p=>p.classList.toggle('hidden',p.id!=='workspace-'+mode));
    document.querySelector('.hero').classList.toggle('hidden',mode==='dashboard');
    document.querySelector('.mode-grid').classList.toggle('hidden',mode==='dashboard');
    document.querySelectorAll('[data-mode]').forEach(b=>{
      b.classList.toggle('selected',b.dataset.mode===mode);
      b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
    });
    byId('currentModeName').textContent=names[mode];
    history.replaceState(null,'',location.pathname+location.search+'#'+mode);
    if(mode==='library') refresh();
    if(mode==='dashboard') fetch('/api/dashboard').then(r=>r.json()).then(d=>{
      byId('dashBatches').textContent=d.batches;
      byId('dashClips').textContent=d.clips;
      byId('dashStudio').textContent=d.studio_videos;
    }).catch(()=>{byId('dashBatches').textContent='—';});
  }
  document.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>switchMode(b.dataset.mode)));
  document.querySelector('.studio-brand').addEventListener('click',e=>{e.preventDefault();switchMode('dashboard');});
  window.addEventListener('hashchange',()=>switchMode(location.hash.slice(1)));
  function words() {
    const n=byId('storyScript').value.trim().split(/\s+/).filter(Boolean).length;
    byId('storyWordCount').textContent=n+' / 190 words';
    byId('storyWordCount').style.color=n>190?'#f1aaa0':'';
  }
  function syncEngine(){
    const supported=!['name_coins','promise_shadow'].includes(byId('storyTemplate').value);
    byId('storyEngine').querySelector('[value=basic]').disabled=!supported;
    if(!supported)byId('storyEngine').value='comfy';
    const ref=byId('storyEngine').value==='reference';
    byId('avatarStyle').disabled=ref;byId('storyTheme').disabled=ref;
    const street=byId('avatarStyle').value==='streetwear';
    byId('avatarPreview').src=ref?'/studio-assets/reference-avatar.png':street?'/studio-assets/town-streetwear.jpg':'/studio-assets/town-poster.jpg';
    byId('avatarPreview').alt=ref?'Reference character design':street?'Streetwear avatar preview':'Classic town avatar preview';
  }
  function setStory() {
    const t=templates[byId('storyTemplate').value];
    if(t){syncEngine();byId('storyTitle').value=t.title;byId('storyScript').value=t.beats.join('\n\n');words();}
  }
  byId('storyTemplate').addEventListener('change',setStory);
  byId('avatarStyle').addEventListener('change',()=>{const street=byId('avatarStyle').value==='streetwear';byId('avatarPreview').src=street?'/studio-assets/town-streetwear.jpg':'/studio-assets/town-poster.jpg';byId('avatarPreview').alt=street?'Streetwear avatar preview':'Classic town avatar preview';});
  byId('storyScript').addEventListener('input',words);
  byId('geminiGenerate').addEventListener('click',async()=>{
    const button=byId('geminiGenerate'), note=byId('geminiStatus');
    const idea=byId('geminiIdea').value.trim(), api_key=byId('geminiKey').value.trim();
    if(!idea){note.textContent='Enter a story idea first.';return;}
    button.disabled=true;button.dataset.inflight='1';note.textContent='Writing your story with Gemini…';
    try{
      const res=await fetch('/api/gemini/story',{method:'POST',headers:{'Content-Type':'application/json','X-ClipZura-Nonce':autoNonce},body:JSON.stringify({idea,api_key})});
      const data=await res.json();if(!res.ok)throw new Error(data.error||'Could not write the story.');
      byId('storyTitle').value=data.title;byId('storyScript').value=data.beats.join('\n\n');words();
      note.textContent='Story ready. Review it: the current visual engines may not match a new story.';
    }catch(e){note.textContent=e.message;}finally{delete button.dataset.inflight;button.disabled=false;}
  });
  byId('shopProduct').addEventListener('input',()=>{
    byId('productPreviewTitle').textContent=byId('shopProduct').value.trim()||'Your next everyday favorite.';
  });
  let productAssetUrl=null;
  byId('shopAsset').addEventListener('change',()=>{
    const file=byId('shopAsset').files[0];if(!file)return;
    byId('shopFilename').textContent=file.name;
    if(productAssetUrl)URL.revokeObjectURL(productAssetUrl);
    productAssetUrl=URL.createObjectURL(file);
    const media=document.createElement(file.type.startsWith('video/')?'video':'img');
    media.src=productAssetUrl;
    if(media.tagName==='VIDEO'){media.muted=true;media.controls=true;media.playsInline=true;}
    else media.alt='Your uploaded product';
    byId('productPreviewAsset').replaceChildren(media);
  });
  function status(kind,text,busy=false,error=false) {
    const node=byId(kind+'Status');node.classList.toggle('busy',busy);node.classList.toggle('error',error);node.textContent=text;
    const button=byId(kind+'Form').querySelector('button[type=submit]');button.disabled=busy;
    button.textContent=busy?'Creating your video…':kind==='shop'?'Create product video':byId('storyEngine').value==='reference'?'Animate reference story':byId('storyEngine').value==='comfy'?'Create free AI story':'Create legacy preview';
    if(kind==='story'&&((byId('storyEngine').value==='comfy'&&!freeReady)||(byId('storyEngine').value==='reference'&&!referenceReady)))button.disabled=true;
    let stop=byId(kind+'Stop');
    if(!stop){stop=document.createElement('button');stop.id=kind+'Stop';stop.type='button';stop.className='quiet-button';stop.textContent='Stop this render';node.after(stop);
      stop.onclick=async()=>{const item=[...watched.entries()].find(([,value])=>value===kind);if(!item)return;try{const r=await fetch('/api/studio/stop',{method:'POST',headers:{'Content-Type':'application/json','X-ClipZura-Nonce':autoNonce},body:JSON.stringify({id:item[0]})});if(!r.ok)throw new Error('Could not stop the render.');await refresh();}catch(e){node.textContent=e.message;}};
    }
    stop.hidden=!busy;
  }
  function mediaUrl(job,name){return '/studio-media/'+job.id+'/'+encodeURIComponent(name);}
  function makeLink(label,url,download=false){const a=document.createElement('a');a.textContent=label;a.href=url;if(download)a.download='';return a;}
  function showResult(job) {
    const root=byId(job.kind+'Output');if(!root||root.dataset.job===job.id)return;
    root.replaceChildren();root.dataset.job=job.id;
    const card=document.createElement('article');card.className='export-card';
    const left=document.createElement('div');left.className='export-video';
    const v=document.createElement('video');v.src=mediaUrl(job,job.output);v.controls=true;v.playsInline=true;v.preload='metadata';
    if(job.kind==='story')v.poster=mediaUrl(job,'poster.jpg');left.append(v);
    const right=document.createElement('div'),tag=document.createElement('span'),title=document.createElement('h3'),meta=document.createElement('p');
    tag.className='export-label';tag.textContent='YOUR EXPORT IS READY';title.textContent=job.title;
    meta.className='sub';meta.textContent=job.seconds+' seconds · 1080 × 1920 export · '+(job.kind==='story'?(job.avatar_style==='reference'?'Reference character · ':job.avatar_style==='streetwear'?'Streetwear · ':'Classic town · '):'')+(job.generator||'Local studio')+' · '+(job.voice||'narration')+' + captions'+(job.ai_native_size?' · AI source '+job.ai_native_size.join(' × '):'');right.append(tag,title,meta);
    const actions=document.createElement('div');actions.className='actions';actions.append(makeLink('Download MP4',v.src,true),makeLink('Captions',mediaUrl(job,job.srt),true));
    const more=makeLink('Shot list',mediaUrl(job,'storyboard.json'),true);more.className='secondary';actions.append(more);right.append(actions);
    addPostCopy(right,job,1000+jobs.findIndex(x=>x.id===job.id));
    if(job.kind==='shop'){
      const note=document.createElement('p');note.className='tip';note.textContent='Before posting: review product claims, attach the matching Shop product, and enable TikTok’s content disclosure setting.';right.append(note);
    }
    card.append(left,right);root.append(card);
  }
  function library() {
    const root=byId('studioLibrary');root.replaceChildren();
    if(!jobs.length){const p=document.createElement('div');p.className='library-empty';const title=document.createElement('strong');title.textContent='Your next video belongs here.';p.append(title,document.createTextNode('Make a product video or an original town story to start your collection.'));root.append(p);return;}
    for(const job of jobs){
      const card=document.createElement('article');card.className='library-item';
      if(job.status==='done'){
        const media=document.createElement(job.kind==='story'?'img':'video');
        media.src=mediaUrl(job,job.kind==='story'?'poster.jpg':job.output);
        if(media.tagName==='IMG')media.alt=job.title;else{media.preload='metadata';media.muted=true;}
        card.append(media);
      }
      const body=document.createElement('div'),kind=document.createElement('small'),title=document.createElement('h3'),button=document.createElement('button');
      kind.textContent=(job.kind==='story'?'3D Story'+(job.avatar_style==='reference'?' · Reference character':job.avatar_style==='streetwear'?' · Streetwear':job.avatar_style?' · Classic town':''):'TikTok Shop')+' · '+(['rejected','prototype'].includes(job.review_status)?'previous preview':job.status);
      title.textContent=job.title||job.inputs?.title||job.inputs?.product||'Your video';
      button.type='button';button.className='quiet-button';button.textContent=job.status==='done'?'Open video':'View status';
      button.addEventListener('click',()=>{switchMode(job.kind);if(job.status==='done'){byId(job.kind+'Output').dataset.job='';showResult(job);byId(job.kind+'Output').scrollIntoView({behavior:'smooth',block:'start'});}else{status(job.kind,job.error||job.message,['queued','working'].includes(job.status),job.status==='error');}});
      body.append(kind,title,button);card.append(body);root.append(card);
    }
  }
  async function refresh(){
    try {
      const res=await fetch('/api/studio');if(!res.ok)throw new Error('Could not load the studio. Refresh the page.');
      const data=await res.json();templates=data.templates||{};jobs=data.jobs||[];freeReady=!!data.free_ai_ready;referenceReady=!!data.reference_ai_ready;
      if(!byId('geminiGenerate').dataset.inflight){byId('geminiGenerate').disabled=!data.gemini_story_ready;if(!data.gemini_story_ready)byId('geminiStatus').textContent='Restart ClipZura after your current job finishes to enable Gemini.';else if(byId('geminiStatus').textContent.startsWith('Checking')||byId('geminiStatus').textContent.startsWith('Restart'))byId('geminiStatus').textContent='';}
      if(byId('storyEngine').value==='comfy'&&!freeReady)status('story','Free AI models are still being installed. Refresh when setup is complete.');
      if(!byId('storyScript').value)setStory();
      if(byId('storyEngine').value==='reference'&&!referenceReady)status('story',data.reference_test_status==='working'?'The first reference-animation test is rendering locally. The character image is ready; motion is still being checked.':'The reference engine is being checked before new renders are enabled.');
      const signature=jobs.map(j=>j.id+':'+j.updated_at).join('|');if(signature!==librarySignature){library();librarySignature=signature;}
      for(const job of jobs){
        if(job.status==='queued'||job.status==='working')watched.set(job.id,job.kind);
        if(!watched.has(job.id))continue;
        if(job.status==='done'){status(job.kind,'Your video is ready. Preview and download it below.');showResult(job);watched.delete(job.id);}
        else if(job.status==='stopped'){status(job.kind,job.message);watched.delete(job.id);}
        else if(job.status==='error'){status(job.kind,job.error||job.message,false,true);watched.delete(job.id);}
        else status(job.kind,job.message,true);
      }
      if(watched.size&&!timer)timer=setInterval(refresh,2500);
      if(!watched.size&&timer){clearInterval(timer);timer=null;}
    }catch{for(const kind of watched.values())status(kind,'Connection lost. Your render is saved; refresh to reconnect.',false,true);if(timer){clearInterval(timer);timer=null;}}
  }
  byId('refreshLibrary').addEventListener('click',refresh);
  byId('storyEngine').addEventListener('change',()=>{syncEngine();status('story','');refresh();});
  for(const kind of ['shop','story']){
    byId(kind+'Form').addEventListener('submit',async e=>{
      e.preventDefault();const form=byId(kind+'Form');if(!form.reportValidity())return;
      const body=new FormData(form);body.set('kind',kind);
      if(kind==='shop'){const file=byId('shopAsset').files[0];if(file?.size>128*1024*1024){status(kind,'Choose a product file under 128 MB.',false,true);return;}body.set('affiliate',String(form.elements.affiliate.checked));}
      if(String(body.get('script')||'').trim().split(/\s+/).filter(Boolean).length>190){status(kind,'Keep your narration under 190 words.',false,true);return;}
      status(kind,'Starting your local render…',true);
      try{
        const res=await fetch('/api/studio',{method:'POST',headers:{'X-ClipZura-Nonce':autoNonce},body});const data=await res.json();
        if(!res.ok)throw new Error(data.error||'Could not start this render.');watched.set(data.id,kind);await refresh();
      }catch(e){status(kind,e.message,false,true);}
    });
  }
  switchMode(location.hash.slice(1)||'clips');refresh();
})();
