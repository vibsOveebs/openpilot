"""Make an approximate road/cabin panorama from a local comma 3X segment."""
import argparse
from pathlib import Path
import shutil
import subprocess


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("segment", type=Path, help="one folder with ecamera.hevc and dcamera.hevc")
  parser.add_argument("output", type=Path, help="new MP4 file")
  args = parser.parse_args()
  ffmpeg = shutil.which("ffmpeg")
  if not ffmpeg:
    parser.error("Install FFmpeg with v360 and libx264 support.")
  out = args.output.resolve()
  if out.suffix.lower() != ".mp4" or out.exists() or not out.parent.is_dir():
    parser.error("Choose a new .mp4 path in an existing directory.")
  cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-n", "-xerror"]
  for name in ("ecamera.hevc", "dcamera.hevc"):
    src = (args.segment / name).resolve()
    if not src.is_file() or not src.stat().st_size:
      parser.error(f"Missing or empty {name}. Both recordings from the same segment are required.")
    cmd += ["-r", "20", "-f", "hevc", "-i", str(src)]

  # Approximate each lens with a 180 degree fisheye. Preserve the actual
  # image proportions and leave unseen areas black. Do not fill blind spots.
  square = "scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=960:960:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
  filters = (f"[0:v]{square}[road];[1:v]{square}[cabin];"
             "[road][cabin]hstack=inputs=2:shortest=1,"
             "v360=input=dfisheye:output=equirect:w=1920:h=960:ih_fov=180:iv_fov=180:yaw=180")
  cmd += ["-filter_complex", filters, "-an", "-map_metadata", "-1", "-c:v", "libx264",
          "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", str(out)]
  subprocess.run(cmd, check=True)
  print(f"Local panorama saved to {out}. Contains cabin video. For playback only.")


if __name__ == "__main__":
  main()
