# Free tools for ClipZura

Installed and integrated:
- PySceneDetect (BSD-3-Clause): adaptive scene boundaries, isolated in a subprocess; FFmpeg fallback. https://github.com/Breakthrough/PySceneDetect
- Faster Whisper (MIT): existing local captions and Silero speech filtering. https://github.com/SYSTRAN/faster-whisper
- Kokoro ONNX: existing optional local narration; model files require separate setup. https://github.com/thewh1teagle/kokoro-onnx

Candidates, not installed or integrated:
- MediaPipe (Apache-2.0 source): face detection for reframing. Model license and Python wheel compatibility must be verified before enabling. https://github.com/google-ai-edge/mediapipe
- Silero VAD (MIT): standalone voice activity detection, if needed beyond Faster Whisper's existing filter. https://github.com/snakers4/silero-vad

Remotion has conditional commercial licensing; review before using it in a paid public product. No paid services or new large models were enabled.
