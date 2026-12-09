"""Makes the .wav twin of every song in assets\\press (2026-12-08, the user: "ship the theme songs as wav files").

Windows' own player (MCI, launcher_theme.Player) plays a .wav with no MP3 decoder; some PCs lack that decoder, and the
hidden PowerShell player used for them before was flagged by antivirus programs. The twins are IMA ADPCM, 22,050 Hz
stereo (about 5-6 MB a song; Windows decodes IMA ADPCM itself). Needs ffmpeg. Run after adding or changing a song:
    python make_wav_songs.py            (only the missing or older twins)
    python make_wav_songs.py --all      (every twin again)
"""
import os
import shutil
import subprocess
import sys

PRESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "press")


def main(argv):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg is not installed")
        return 1
    every = "--all" in argv
    made = 0
    for name in sorted(os.listdir(PRESS)):
        if not name.lower().endswith(".mp3"):
            continue
        src = os.path.join(PRESS, name)
        out = os.path.splitext(src)[0] + ".wav"
        if not every and os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(src):
            continue
        result = subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-i", src, "-ar", "22050", "-ac", "2",
                                 "-c:a", "adpcm_ima_wav", out])
        if result.returncode != 0:
            print(f"{name}: ffmpeg failed")
            continue
        made += 1
        print(f"{name} -> {os.path.basename(out)} ({os.path.getsize(out) // 1024} KB)")
    print(f"{made} twin(s) made")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
