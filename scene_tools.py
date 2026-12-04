"""Optional PySceneDetect integration. Runs locally without API credits."""
from pathlib import Path


def _detect(media: Path) -> list[float]:
    from scenedetect import open_video, SceneManager
    from scenedetect.detectors import AdaptiveDetector
    video = open_video(str(media))
    manager = SceneManager()
    manager.auto_downscale = True
    manager.add_detector(AdaptiveDetector(min_scene_len=15))
    manager.detect_scenes(video=video, show_progress=False)
    return [start.get_seconds() for start, _ in manager.get_scene_list() if start.get_seconds() > 0]


def adaptive_scene_times(media: Path) -> list[float]:
    import json
    import subprocess
    import sys
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(media)],
                            capture_output=True, check=True, timeout=180, text=True)
    return json.loads(result.stdout)


if __name__ == '__main__':
    import json
    import sys
    print(json.dumps(_detect(Path(sys.argv[1]))))
