"""Single, manually approved transfer to a listening phone on its own hotspot."""
import hashlib
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import re
import socket
import ssl
import struct
import subprocess
import threading
import time

PORT = 42183
LIMIT = 192 * 1024**2
VIEWS = {"Road": "fcamera.hevc", "Wide road": "ecamera.hevc", "Cabin": "dcamera.hevc"}
SEGMENT = re.compile(r"([0-9a-f]{8}--[0-9a-f]{10})--([0-9]{1,10})")


def clips(root, view):
  result = []
  for d in root.iterdir():
    match = SEGMENT.fullmatch(d.name)
    if not match or d.is_symlink() or not d.is_dir():
      continue
    clip = d / VIEWS[view]
    try:
      if (not clip.is_symlink() and clip.is_file() and 0 < clip.stat().st_size <= LIMIT and
          not any(p.name.endswith(".lock") for p in d.iterdir())):
        result.append(((match[1], int(match[2])), clip))
    except OSError:
      continue
  return [p for _, p in sorted(result, reverse=True)]


def gateway():
  routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "default", "dev", "wlan0"], timeout=2))
  address = IPv4Address(routes[0]["gateway"])
  if not any(address in IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    raise ValueError("No private hotspot")
  return str(address)


def read_exact(sock, size):
  buff = bytearray()
  while len(buff) < size:
    data = sock.recv(size - len(buff))
    if not data:
      raise ConnectionError()
    buff.extend(data)
  return bytes(buff)


def send_clip(sock, path, view, allowed):
  # Called only after visual peer verification and receiver consent. Remux
  # only the named HEVC stream. No microphone, GPS, thumbnails or route logs.
  if path.name != VIEWS[view] or not SEGMENT.fullmatch(path.parent.name) or path.is_symlink() or path.parent.is_symlink():
    raise ValueError("Invalid selection")
  if not allowed() or any(p.name.endswith(".lock") for p in path.parent.iterdir()):
    raise InterruptedError()
  args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-r", "20",
          "-f", "hevc", "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1",
          "-c:v", "copy", "-tag:v", "hvc1", "-movflags", "frag_keyframe+empty_moov+default_base_moof",
          "-f", "mp4", "pipe:1"]
  proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
  total = 0
  digest = hashlib.sha256()
  try:
    sock.sendall(bytes([list(VIEWS).index(view)]))
    while block := proc.stdout.read(65536):
      total += len(block)
      if not allowed() or total > LIMIT:
        raise InterruptedError()
      digest.update(block)
      sock.sendall(struct.pack(">I", len(block)) + block)
    if proc.wait(timeout=2) or not total or not allowed():
      raise ValueError("Remux failed")
    sock.sendall(struct.pack(">I", 0) + digest.digest())
    if read_exact(sock, 1) != b"K":
      raise ConnectionError()
  finally:
    proc.stdout.close()
    if proc.poll() is None:
      proc.kill()
      proc.wait()


class Transfer:
  def __init__(self):
    self.status = "Connecting to the phone hotspot"
    self.code = ""
    self.confirm = threading.Event()
    self.cancel = threading.Event()
    self.deadline = time.monotonic() + 180
    self.heartbeat = time.monotonic()
    self.done = False
    self.sock = None

  def allowed(self):
    now = time.monotonic()
    return not self.cancel.is_set() and now < self.deadline and now - self.heartbeat < .8

  def stop(self):
    self.cancel.set()
    sock = self.sock
    if sock:
      try:
        sock.shutdown(socket.SHUT_RDWR)
      except OSError:
        pass

  def run(self, path, view):
    try:
      # The phone uses a device-local certificate. Authenticate this very TLS
      # connection out of band by comparing its fingerprint plus a fresh nonce.
      ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
      ctx.minimum_version = ssl.TLSVersion.TLSv1_3
      ctx.check_hostname = False
      ctx.verify_mode = ssl.CERT_NONE
      with socket.create_connection((gateway(), PORT), timeout=5) as raw, ctx.wrap_socket(raw) as sock:
        self.sock = sock
        fingerprint = hashlib.sha256(sock.getpeercert(binary_form=True) + read_exact(sock, 32)).hexdigest().upper()
        self.status = "Match the code on both screens before sending"
        self.code = " ".join(fingerprint[i:i+4] for i in range(0, 16, 4))
        while not self.confirm.wait(.1):
          if not self.allowed():
            raise InterruptedError()
        if not self.allowed():
          raise InterruptedError()
        self.status = "Tap Accept on the phone"
        sock.settimeout(45)
        if read_exact(sock, 1) != b"Y" or not self.allowed():
          raise InterruptedError()
        sock.settimeout(6)
        self.status = "Sending one silent clip"
        send_clip(sock, path, view, self.allowed)
        self.status = "Saved privately on the phone"
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
      self.status = "Transfer stopped. Check hotspot and receiver."
    finally:
      self.done = True
      self.sock = None
