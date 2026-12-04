# ClipZura local trial

ClipZura accepts authorized YouTube/Twitch links, public Google Drive videos, and local uploads (up to 512 MB). It runs on this computer and exports 1080×1920 MP4s, captions, and editable posting descriptions/hashtags. Clipping and speech recognition run locally. The optional Start-button workflow uses this Codex chat and the signed-in TikTok browser to post or save drafts; no browser credentials are stored in ClipZura.

## Start

On a fresh Mac clone, run `setup.command` once, then `start.command` and open http://127.0.0.1:8765. Setup creates `.venv`, installs the Python dependencies and FFmpeg through Homebrew if needed, and copies the example local configuration. Keep the Terminal process running; Ctrl+C stops it. Python 3.9 or newer, macOS Command Line Tools, and internet access are required for setup. The smaller Whisper caption model downloads automatically on first transcription, so the first clip takes longer. `yt-dlp` is installed in `.venv`; Deno is optional but may be needed if YouTube changes its verification rules.

Clipping, captions, and the basic 3D Mac renderer work after setup. The experimental ComfyUI/Wan and Kokoro voices require their separate large models in `local-ai/`; they are not downloaded by `setup.command`. Gemini and Claude features require their own connected accounts or keys. TikTok automation needs your chat ID and TikTok handle entered in `automation-config.json`, plus a signed-in TikTok browser. This clone is a local app, not a hosted website.

## Selecting short moments

**Find natural moments** is on by default. ClipZura scans the source's dialogue, quiet intervals, fades and scene changes, using public English YouTube captions when available and local speech recognition otherwise. Cartoon chapter markers keep excerpts inside one story.

**Let Claude help pick moments** sends up to 12 short transcript excerpts to Anthropic in one Claude Code request per batch. Claude ranks the moments and drafts descriptions and hashtags while ClipZura keeps the detected boundaries and overlap checks. It uses the signed-in Claude account's allowance. ClipZura uses its local selector if Claude is unavailable. Series and whole chapters keep their original order.

**Review framing and captions with Gemini** checks up to three frames per exported clip in one Gemini API request. Open **Gemini key setup** in Clip Studio and connect your key for the current app session. For terminal launches, you can also set `GEMINI_API_KEY` in the server environment. The review is optional, sends sampled still images to Google, and uses the configured project's quota. Watch the full clip for audio, timing, and context. If the review fails, the clips are still available.

Random length chooses an independent **15–120 second target per clip**. Each selected moment stays within two minutes, starts and ends at natural breaks, and does not cut through a timed word. Selection prefers a duration close to each target. It returns fewer clips when no other distinct, nonoverlapping moments fit, rather than falling back to a six-minute cartoon. The scan cannot understand every joke: preview the setup and payoff before posting. Source ranges and candidate scores remain in each job's `selection.json`.

**Whole chapters · longer videos** is optional and off by default. Select it to preserve full publisher chapters or individual cartoon stories; this mode can exceed two minutes. Intro/outro and advertisement chapters are excluded.

Random batch size is 1–6 clips. Series mode keeps selected moments in source order and uses Part N filenames and descriptions. Turn Find natural moments off for timed excerpts; Finish the moment then optionally extends the target to a pause or scene change.

## Framing and quality

Cartoon Reel (default) keeps the whole picture centered with black margins and clean white captions underneath. TikTok fill crops proportionally to fill the vertical screen. Fit whole video uses a blurred background. No captions suppresses on-screen text while retaining a downloadable transcript.

New exports use Lanczos resizing, gentle luminance sharpening before captions, and H.264 CRF 17 with the fast preset. Selected source sections use up to 2160p when available; only the analysis copy is low resolution. Existing clips and TikTok drafts are unchanged. Sharpening cannot restore absent source detail.

## Review and recovery

Finished batches have editable posting text and copy buttons. A `?job=<id>` URL reopens saved results, including older batches. Review captions, context, disclosures, and source permissions before posting.

The Dashboard shows finished batch and export totals from local job files, not social account analytics. Each new clip shows a 0–100 **moment score** derived from the local selector; it is a ranking aid, not a prediction of views or engagement. Open **Edit this clip** to trim or center zoom a rendered clip and export another MP4 without changing the original. Existing burned captions remain in that edit. This is a small editor, not a drag-and-drop timeline.

YouTube imports use bundled official yt-dlp and Deno (`ClipZura/deno`); keep both current as YouTube changes. Private, restricted, or login-required sources may not work. Failed jobs show recovery advice and save details in `jobs/<id>/error-log.txt`.

## Checks

Run `python3 -B -m unittest discover -s ClipZura -p 'test_selection.py' -v` from the parent workspace. Tests cover bounded short moments within long chapters, avoiding dialogue cuts, visual gags, optional whole chapter preservation, overlap suppression, and series ordering.

## Automatic Start-button workflow

The Automatic clips → TikTok panel queues one request only when Start is clicked. Choose classic cartoons or gaming, 1–6 clips, and public posting, drafts, or test mode. The Start & post button explicitly authorizes public posting of that batch to the TikTok account displayed in ClipZura. Test mode never uploads or publishes.

Background AI checks are off to save tokens. Click Start to queue one batch, then tell this Codex chat: **Run my ClipZura batch.** Codex follows `AUTOMATION_WORKFLOW.md`, finds a relevant source, calls ClipZura to do all clipping, reviews clips/captions, verifies every hashtag in TikTok, and records real posting receipts. Keep TikTok signed in.

`automation.py` provides durable queue commands for the worker. It validates counts, canonical source URLs, hashtag formatting, media hashes, Stop state, configured-account post URLs, and caption completeness. It records an attempt before uploading and prevents automatic duplicate attempts. An ambiguous result requires attention; existing posts are never deleted automatically. The UI displays the queue, planned descriptions/hashtags, preview links, and verified post links.

`batch_helper.py` verifies a selected public source, starts the local clip job, waits for its exports, prints compact batch status, asks Claude to review finished transcripts when enabled, prepares a reviewable post plan, and records verified draft receipts. It never logs in to TikTok or claims a draft was saved without its visible Studio title. The workflow verifies each distinct hashtag once per batch, reuses that observation for identical tags, and checks every final caption before saving. Claude also helps rank clip moments when selected; TikTok browser work stays in the signed-in Codex session.

## GitHub code backup

The repository excludes generated videos, source downloads, large AI models, binaries, the active TikTok account configuration, and all run history. Run `setup.command` after cloning. Keep API keys out of Git and connect Gemini from the local UI when needed.

Start/Stop require a per-server nonce and reject cross-origin requests. No general prompt or arbitrary shell-command endpoint is exposed. `automation-config.json` binds this local queue to its Codex chat and account. `auto-runs/worker-health.json` records the worker connection and its latest real check. Manual mode requires a message in this Codex chat to pick up a queued batch. Browser access and any required login/confirmation must be available to complete it. Standalone `codex exec` runs do not inherit this chat's browser access, so they are not used for publishing.

Run queue and selection checks with `python3 -B -m unittest discover -s ClipZura -p 'test_*.py' -v`.

## Three creative workspaces

- **Clip Studio:** existing link/upload clipping, random short moments, captions, part numbering and the manually triggered Codex posting queue.
- **TikTok Shop:** upload a real product photo or demo video and supply factual product details. ClipZura creates a portrait product showcase with local narration, captions, disclosure and editable posting text. A URL is saved with the caption; it does not import product assets or attach a TikTok Shop product. Attach the matching product and use TikTok's content disclosure setting when posting.
- **3D Stories:** original game-avatar animation with expressive faces, hair, clothing and a four-shot hair-color story. Kokoro provides free neural narration. ComfyUI can generate scenes for the other story starters. Day/evening lighting applies to game avatars; the generated AI scenes use their written prompts.

### Gemini story drafts

In 3D Stories, enter an idea and a Gemini API key, then click **Generate story with Gemini**. Only the idea is sent to Google; the key is sent directly from the local ClipZura server to the Gemini API and is not saved by ClipZura. The key remains in the browser field until the page is closed or refreshed. You can also set `GEMINI_API_KEY` in the server environment and leave the field empty. Google may charge according to the selected key's plan and quota; its free tier has limits. Gemini writes narration only: existing visual engines do not automatically recreate the scenes in a new story. Review the generated text and video.

The two new modes start local jobs immediately, without Codex polling or paid AI requests. Outputs are 1080×1920 H.264 MP4 with AAC narration, plus SRT, posting text and a shot list. Find completed exports in **Video library**. These modes export files; they do not publish to TikTok automatically.

`studio_jobs.py` stores durable jobs in `studio-jobs/`. Jobs render one at a time. `town_renderer.swift` uses macOS SceneKit/Metal; `start.command` builds the renderer when needed using the system Swift compiler. Samantha, Daniel and Karen use installed macOS voices. Audio and product media stay on this computer. The local 3D mode requires macOS with Metal and command line developer tools.

## Free local AI story engine

3D Stories now offers **ComfyUI / Wan 2.1** for generated visuals and **Kokoro** neural narration (Michael, Fenrir or George). **Game avatars + AI voice** is the faster default, using original procedural graphics with consistent characters. The avatar now walks down the street, approaches the other character, turns, and steps back at the reveal. Clothing is unbranded. Two original avatar looks are available: Classic town (sporty blue outfit and simple face) and Streetwear (textured hoodie, jeans, more detailed face and hair). Their design references are [Huss Hero](https://www.tiktok.com/@synelite1/video/7713656844664786215) and [eli](https://www.tiktok.com/@elii.rbl/video/7713777056558927118); no creator footage or character assets are included. Its authored actions support the hair-color story; editing narration does not invent new actions. Other new stories use ComfyUI, which is experimental. No paid API is used by the free engine. The models and isolated runtime live in `local-ai/`.

The compact Mac profile uses a 1.3B FP16 video model, a GGUF UMT5 text encoder, and CPU VAE decoding. Native AI frames are 384×672, then reframed and upscaled to a 1080×1920 MP4. The output card discloses native AI resolution. A measured 33-frame test took 20 minutes 42 seconds on this 16 GB M4 Mac. Its face was distorted, so that test is not presented as a finished story. Review generated faces and movement before attempting long stories. Each paragraph is one scene, with repeated character descriptions. Consistency is not guaranteed by text prompts alone.

The localhost ComfyUI server uses port 8188 with paid partner nodes disabled. ClipZura submits a fixed graph and saves every accepted prompt ID before polling. Existing requests are reused after an interruption. Progress and partial scenes are preserved in the job folder. **Stop this render** interrupts only that job's ComfyUI prompt and leaves completed scenes intact.

Model sources: [ComfyUI's official Wan workflow](https://comfyanonymous.github.io/ComfyUI_examples/wan/), [the GGUF encoder conversion](https://huggingface.co/city96/umt5-xxl-encoder-gguf), and [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx). The weights are free downloads; running them still uses local compute, memory and storage. The free Kokoro voices are not ElevenLabs voices.


## Reference character animation (in testing)

The new Reference AI engine uses four matching, unbranded character frames in `production/motion-revision/scene-pack.json`, rather than the earlier procedural avatar preview. The local image-to-video model, image encoder and four-step acceleration weights are recorded with verified checksums in `local-ai/reference-models-installed.json`. `reference_ai.py` submits a fixed image-conditioned ComfyUI graph and persists its request ID before checking progress.

The first motion test is still under review. New Reference AI renders stay disabled until `production/motion-revision/reference-review.json` records an approved result. Local rendering is slow on this 16 GB M4; a four-step setting does not mean a quick export. Native video is 384×672 at 16 fps, then reframed to the 1080×1920 export. The app discloses native resolution.

The preset has four authored visual shots. Keep one narration paragraph per shot; custom narration does not create new keyframes. Story captions use short, bold one- or two-word groups. The Mac voices and existing clipping and product-video workflows remain available.


## Multimodal AI evaluation
Enable **AI score video, audio and context with Gemini** after connecting Gemini. New batches send each complete rendered clip (2 fps, 540px proxy with AAC audio) and its transcript to Gemini 2.5 Flash. This uses Google quota, once per clip. Six validated rubric components total 100 points; the backend calculates the total. Results include evidence, improvements, clip-relative trim timestamps, platform recommendation and model identity. Successful AI evaluations rank first by score; failed/unrequested evaluations remain explicitly labeled local estimates. Existing clips are never relabeled as AI-reviewed. Compressed review media limits fine-detail quality judgement; context outside the selected clip is unavailable. No model can promise virality.
