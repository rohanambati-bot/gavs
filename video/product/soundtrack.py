"""Mix an original quiet instrumental bed under the narration and mark the dispute beats."""

import argparse
import json
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
PUBLIC = PROJECT / "public"
MEDIA = PROJECT.parent.parent / "web" / "public" / "jury-media"


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def mix(film: str, remux: bool) -> None:
    project_file = PUBLIC / f"{film}.json"
    data = json.loads(project_file.read_text())
    duration = data["duration"]
    blocked = next(scene for scene in data["scenes"] if scene["image"] == "17-blocked")
    drop = blocked["start"]
    end = drop + blocked["duration"]
    # Quiet A-minor tones with a slow rise and fall. Reduce the bed around the objection.
    bed = (
        ".014*(sin(2*PI*110*t)+.32*sin(2*PI*164.81*t)+.18*sin(2*PI*261.63*t))"
        f"*(.62+.20*sin(2*PI*t/12))*min(1,t/2)*min(1,max(0,({duration}-t)/2))"
        f"*if(between(t,{drop:.4f},{end:.4f}),.25,1)"
    )
    cue = f"if(between(t,{drop:.4f},{drop + .4:.4f}),.023*sin(2*PI*440*(t-{drop:.4f}))*exp(-10*(t-{drop:.4f})),0)"
    audio = PUBLIC / f"{film}-mix.wav"
    ffmpeg(
        "-i", str(PUBLIC / f"{film}-narration.wav"),
        "-f", "lavfi", "-i", f"aevalsrc='{bed}+{cue}':s=24000:d={duration}",
        "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "24000", str(audio),
    )
    data["audio"] = audio.name
    project_file.write_text(json.dumps(data, indent=2))
    if remux:
        original = MEDIA / f"{film}-en.mp4"
        temporary = MEDIA / f"{film}-en.mixing.mp4"
        ffmpeg("-i", str(original), "-i", str(audio), "-map", "0:v", "-map", "1:a",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(temporary))
        temporary.replace(original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--remux", action="store_true", help="Replace the audio in the finished MP4 exports")
    args = parser.parse_args()
    for name in ("impact", "walkthrough"):
        mix(name, args.remux)
