#!/usr/bin/env python3
import os
import re
import shutil
import threading
from pathlib import Path
from openpilot.common.hardware.hw import Paths
from openpilot.common.swaglog import cloudlog
from openpilot.system.loggerd.config import get_available_bytes, get_available_percent
from openpilot.system.loggerd.uploader import listdir_by_creation
from openpilot.system.loggerd.xattr_cache import getxattr

MIN_BYTES = 5 * 1024 * 1024 * 1024
MIN_PERCENT = 10

DELETE_LAST = ['boot', 'crash']

PRESERVE_ATTR_NAME = 'user.preserve'
PRESERVE_ATTR_VALUE = b'1'
PRESERVE_COUNT = 5


# Current counter-based and legacy dated routes only.
SEGMENT = re.compile(r"(?:[0-9a-f]{8}--[0-9a-f]{10}|\d{4}-\d\d-\d\d--\d\d-\d\d-\d\d)--[0-9]{1,10}")


def has_preserve_xattr(d: str, root: str | None = None) -> bool:
  # Loggerd can mark a segment after the uploader has already scanned it.
  path = os.path.join(root or Paths.log_root(), d)
  try:
    return getxattr(path, PRESERVE_ATTR_NAME, cache=False) == PRESERVE_ATTR_VALUE
  except FileNotFoundError:
    return False
  except OSError:
    # An unreadable marker should never make the folder a higher priority for deletion.
    return True


def get_preserved_segments(dirs_by_creation: list[str], root: str | None = None) -> set[str]:
  preserved = set()
  count = 0
  for d in reversed(dirs_by_creation):
    date_str, _, seg_str = d.rpartition("--")
    if not date_str or not seg_str.isdecimal() or not has_preserve_xattr(d, root):
      continue
    seg_num = int(seg_str)
    for i in range(max(0, seg_num - 2), seg_num + 1):
      preserved.add(f"{date_str}--{i}")
    count += 1
    if count == PRESERVE_COUNT:
      break
  return preserved


def low_space(storage: str) -> bool:
  return (get_available_bytes(default=MIN_BYTES + 1, path_type=storage) < MIN_BYTES or
          get_available_percent(default=MIN_PERCENT + 1, path_type=storage) < MIN_PERCENT)


def unlocked(path: Path) -> bool:
  try:
    return not path.is_symlink() and path.is_dir() and not any(p.name.endswith(".lock") for p in path.iterdir())
  except OSError:
    return False


def candidates(root: str):
  # No arbitrary user directories, incomplete copies or symlinks.
  dirs = [d for d in listdir_by_creation(root)
          if (d in DELETE_LAST or SEGMENT.fullmatch(d)) and not (Path(root) / d).is_symlink()]
  preserved = get_preserved_segments(dirs, root)
  for name in sorted(dirs, key=lambda d: (d in DELETE_LAST, d in preserved)):
    path = Path(root) / name
    if unlocked(path):
      yield path


def reclaim_one(root: str) -> str | None:
  for path in candidates(root):
    try:
      cloudlog.info(f"deleting {path}")
      shutil.rmtree(path)
      return str(path)
    except OSError:
      cloudlog.exception(f"issue deleting {path}")
  return None


def deleter_step(*, allow_external: bool = True) -> tuple[bool, str | None]:
  if not low_space("internal"):
    return False, None

  root = Paths.log_root()
  external = Paths.log_root_external()
  if allow_external and Path(external).is_mount():
    for source in candidates(root):
      target = Path(external) / source.name
      if source.name in DELETE_LAST or os.path.lexists(target):
        break
      if low_space("external"):
        if not Path(external).is_mount() or reclaim_one(external) is None:
          break
        if low_space("external"):
          # One deletion per pass, then recheck the free space on both devices.
          return True, None
      if not Path(external).is_mount() or not unlocked(source):
        return True, None
      try:
        cloudlog.info(f"moving {source} to {target}")
        shutil.move(str(source), str(target))
        return True, str(source)
      except OSError:
        cloudlog.exception(f"issue moving {source} to {target}")
        return True, None
  # Keep recording even if external storage fills up or disappears.
  return True, reclaim_one(root)


def deleter_thread(exit_event: threading.Event):
  # If a removable drive is unavailable or cannot make progress, let the
  # internal ring recycle on the next pass instead of endlessly retrying a copy.
  allow_external = True
  while not exit_event.is_set():
    low, removed = deleter_step(allow_external=allow_external)
    allow_external = not low or removed is not None
    exit_event.wait((0.1 if removed else 1.0) if low else 30)


def main():
  deleter_thread(threading.Event())


if __name__ == "__main__":
  main()
