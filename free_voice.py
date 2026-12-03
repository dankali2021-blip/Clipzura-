"""Run with local-ai/venv/bin/python. Entirely local Kokoro neural speech."""
import argparse
from pathlib import Path


def main():
    p=argparse.ArgumentParser()
    p.add_argument('text_file');p.add_argument('output')
    p.add_argument('--voice',default='am_michael',choices=['am_michael','am_fenrir','bm_george'])
    p.add_argument('--speed',type=float,default=1.06)
    args=p.parse_args()
    import soundfile as sf
    from kokoro_onnx import Kokoro
    root=Path(__file__).resolve().parent/'local-ai/kokoro'
    model=Kokoro(str(root/'kokoro-v1.0.onnx'),str(root/'voices-v1.0.bin'))
    audio,rate=model.create(Path(args.text_file).read_text(),voice=args.voice,speed=args.speed,
                            lang='en-gb' if args.voice.startswith('bm_') else 'en-us')
    sf.write(args.output,audio,rate)


if __name__=='__main__':main()
