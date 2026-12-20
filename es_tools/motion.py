"""Review motion in an existing stationary camera recording, locally. No uploads or new recordings."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

PIXELS = 80 * 48
FPS = 2


def samples(stream):
  previous = stream.read(PIXELS)
  if len(previous) != PIXELS:
    raise ValueError("No complete frames")
  index = 0
  while frame := stream.read(PIXELS):
    if len(frame) != PIXELS:
      raise ValueError("Incomplete frame")
    index += 1
    # Subtract global brightness change and ignore small compression differences.
    shift = (sum(frame) - sum(previous)) / PIXELS
    changed = sum(abs((b - a) - shift) > 30 for a, b in zip(previous, frame)) / PIXELS
    previous = frame
    yield index / FPS, changed


def intervals(stream):
  start = last = None
  for t, fraction in samples(stream):
    if fraction >= 0.025:
      if start is None:
        start = t - 1 / FPS
      last = t
    elif start is not None and t - last >= 2:
      yield start, last
      start = last = None
  if start is not None:
    yield start, last


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("recording", type=Path)
  args = parser.parse_args()
  src = args.recording.resolve()
  ffmpeg = shutil.which("ffmpeg")
  if not ffmpeg or not src.is_file() or src.suffix.lower() not in (".hevc", ".ts", ".mp4"):
    parser.error("Install FFmpeg and select a local .hevc, .ts or .mp4 video.")
  command = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-threads", "2", "-filter_threads", "1", "-protocol_whitelist", "file"]
  if src.suffix.lower() == ".hevc":
    command += ["-r", "20"]
  command += ["-i", str(src), "-an", "-sn", "-dn", "-vf", "fps=2,scale=80:48", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]
  with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
    try:
      print("Possible motion, seconds from start. Review the footage to confirm.")
      for begin, end in intervals(process.stdout):
        print(f"{begin:.1f} to {end:.1f}")
      if process.wait():
        sys.exit("Could not decode the full recording.")
    except ValueError as error:
      sys.exit(str(error))
    finally:
      if process.poll() is None:
        process.kill()


if __name__ == "__main__":
  main()
