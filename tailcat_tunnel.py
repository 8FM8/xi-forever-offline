"""Tailcat peer-to-peer WireGuard tunnel manager for XI: Forever Offline co-op.

Replaces Tailscale with Tailcat (zero account, zero admin/root, zero firewall changes):
  - Host:    tailcat serve --key=<kit>/coop/tailcat-host.private.json --psk=true
                           [--udp-ports=54230] <coop_port>,54231,54230,54001,54002,51220,51240
  - Visitor: tailcat forward --bind=127.0.0.1 [--udp=54230] <tc-addr>
                             <local_coop>:<remote_coop> 54231 54230 54001 54002 51220 51240

Standard library only. Prefers a UDP-capable tailcat build (e.g. tailcat-sunshine.exe) because
FFXI's xi_map zone server uses UDP 54230.
"""
import atexit
import os
import re
import shutil
import socket
import subprocess
import threading
import time

TAILCAT_RELEASES = "https://github.com/tailscale/tailcat/releases"
VOICE_RELAY_PORT = 54101
GAME_TCP_PORTS = (54231, 54230, 54001, 54002, 51220, 51240, VOICE_RELAY_PORT)
GAME_UDP_PORTS = (54230,)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_TAILCAT_ADDR_RE = re.compile(r"^tc[A-Za-z0-9_\-]{30,300}$")
_UDP_CACHE: dict[str, bool] = {}


def is_tailcat_address(address: str | None) -> bool:
    """True when `address` is a Tailcat server address (starts with 'tc')."""
    return bool(_TAILCAT_ADDR_RE.fullmatch(str(address or "").strip()))


def find_tailcat(kit: str | None = None) -> str | None:
    """Locate a tailcat binary, preferring UDP-capable builds (tailcat-sunshine) when present."""
    candidates = []
    env_exe = os.environ.get("XIFO_TAILCAT_EXE", "").strip()
    if env_exe:
        candidates.append(env_exe)
    if kit:
        for rel in (
            os.path.join("coop", "tailcat-sunshine.exe"),
            os.path.join("coop", "tailcat-sunshine"),
            os.path.join("coop", "tailcat.exe"),
            os.path.join("coop", "tailcat"),
            "tailcat-sunshine.exe",
            "tailcat.exe",
        ):
            candidates.append(os.path.join(kit, rel))
    if os.name == "nt":
        candidates.extend([
            r"G:\llama\tailcat-sunshine\tailcat-sunshine.exe",
            r"G:\llama\tailcat\tailcat.exe",
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailcat", "tailcat.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tailcat", "tailcat.exe"),
        ])
    for name in ("tailcat-sunshine", "tailcat"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def supports_udp(exe: str | None, run=subprocess.run) -> bool:
    """True when `exe` supports --udp-ports (serve) and --udp (forward)."""
    if not exe:
        return False
    if exe in _UDP_CACHE:
        return _UDP_CACHE[exe]
    ok = False
    try:
        res = run([exe, "serve", "--help"], capture_output=True, text=True, errors="replace",
                  timeout=5, creationflags=NO_WINDOW)
        text = (res.stdout or "") + "\n" + (res.stderr or "")
        ok = "--udp-ports" in text
    except Exception:
        ok = False
    _UDP_CACHE[exe] = ok
    return ok


def host_key_path(kit: str) -> str:
    return os.path.join(kit, "coop", "tailcat-host.private.json")


def host_addr_path(kit: str) -> str:
    return os.path.join(kit, "coop", "tailcat-host.address.txt")


def saved_host_address(kit: str | None) -> str:
    """Last saved host tc... address from coop/tailcat-host.address.txt, or ''."""
    if not kit:
        return ""
    try:
        with open(host_addr_path(kit), encoding="utf-8-sig") as handle:
            addr = handle.read().strip().splitlines()[0].strip()
        return addr if is_tailcat_address(addr) else ""
    except (OSError, IndexError):
        return ""


def ensure_host_key(exe: str, kit: str, run=subprocess.run) -> str:
    """Create a persistent Tailcat host key in <kit>/coop/tailcat-host.private.json if missing."""
    key_path = host_key_path(kit)
    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    if os.path.isfile(key_path):
        return key_path
    res = run([exe, "genkey", f"--key={key_path}", "--fixed-region"], capture_output=True, text=True,
              errors="replace", timeout=15, creationflags=NO_WINDOW)
    if res.returncode != 0 or not os.path.isfile(key_path):
        detail = ((res.stderr or "") + " " + (res.stdout or "")).strip()[:200]
        raise RuntimeError(f"Could not generate Tailcat host key: {detail or 'genkey failed'}")
    return key_path


def _pick_free_port(preferred: int) -> int:
    """Return `preferred` if bindable on 127.0.0.1, else an OS-assigned free TCP port."""
    for port in (int(preferred), 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
        except OSError:
            continue
    return int(preferred)


def _port_open(port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _stop_proc(proc) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception:
        pass


class TailcatHost:
    """Manages a host's `tailcat serve` process exposing co-op + FFXI game ports."""

    def __init__(self):
        self.proc = None
        self.address = ""
        self.exe = ""
        self.udp_enabled = False
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, kit: str, coop_port: int, allow: str = "", log=print, wait: float = 15.0) -> str:
        with self._lock:
            if self.running() and self.address:
                return self.address
            self.stop_unlocked()
            exe = find_tailcat(kit)
            if not exe:
                raise RuntimeError(
                    "Tailcat was not found on this PC. Put tailcat.exe (or UDP-capable tailcat-sunshine.exe) "
                    "in the coop/ folder, add it to PATH, or set XIFO_TAILCAT_EXE."
                )
            key_path = ensure_host_key(exe, kit)
            addr_file = host_addr_path(kit)
            try:
                os.remove(addr_file)
            except OSError:
                pass
            tcp_ports = ",".join(str(p) for p in [int(coop_port), *GAME_TCP_PORTS])
            cmd = [exe, f"--key={key_path}", "serve", "--psk=true"]
            if allow:
                cmd.append(f"--allow={allow}")
            udp_ok = supports_udp(exe)
            if udp_ok:
                cmd.append("--udp-ports=" + ",".join(str(p) for p in GAME_UDP_PORTS))
            else:
                log("Tailcat: this tailcat binary does not support --udp-ports; UDP 54230 (xi_map) needs a UDP-capable build (e.g. tailcat-sunshine).")
            cmd.append(tcp_ports)

            env = dict(os.environ, TAILCAT_ADDR_FILE=addr_file)
            log_dir = os.path.join(kit, "logs")
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, "tailcat-host.log")
            log_fh = open(log_path, "ab")
            try:
                self.proc = subprocess.Popen(
                    cmd, stdout=log_fh, stderr=subprocess.STDOUT, env=env,
                    creationflags=NO_WINDOW, **({} if os.name == "nt" else {"start_new_session": True}),
                )
            finally:
                log_fh.close()
            self.exe = exe
            self.udp_enabled = udp_ok

            deadline = time.time() + wait
            addr = ""
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Tailcat server exited early (code {self.proc.returncode}); see logs/tailcat-host.log.")
                addr = saved_host_address(kit)
                if addr:
                    break
                time.sleep(0.25)
            if not addr:
                self.stop_unlocked()
                raise RuntimeError("Tailcat started, but did not publish a tc... address in time; see logs/tailcat-host.log.")
            self.address = addr
            log(f"Tailcat host tunnel ready (TCP {tcp_ports}" + (", UDP 54230" if udp_ok else "") + ").")
            return addr

    def stop_unlocked(self) -> None:
        _stop_proc(self.proc)
        self.proc = None
        self.address = ""

    def stop(self) -> None:
        with self._lock:
            self.stop_unlocked()


class TailcatForwarder:
    """Manages a visitor's `tailcat forward` process tunneling a host's tc... address to 127.0.0.1."""

    def __init__(self):
        self.proc = None
        self.target_addr = ""
        self.remote_coop_port = 0
        self.local_coop_port = 0
        self.udp_enabled = False
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def ensure(self, tc_addr: str, remote_coop_port: int, kit: str | None = None,
               log=print, wait: float = 12.0) -> tuple[str, int]:
        tc_addr = str(tc_addr or "").strip()
        remote_coop_port = int(remote_coop_port)
        with self._lock:
            if (self.running() and self.target_addr == tc_addr
                    and self.remote_coop_port == remote_coop_port and _port_open(self.local_coop_port)):
                return "127.0.0.1", self.local_coop_port
            self.stop_unlocked()
            exe = find_tailcat(kit)
            if not exe:
                raise RuntimeError(
                    "Tailcat was not found on this PC. Put tailcat.exe (or UDP-capable tailcat-sunshine.exe) "
                    "in the coop/ folder, add it to PATH, or set XIFO_TAILCAT_EXE."
                )
            local_coop = _pick_free_port(remote_coop_port)
            udp_ok = supports_udp(exe)
            cmd = [exe, "forward", "--bind=127.0.0.1"]
            if udp_ok:
                cmd.append("--udp=" + ",".join(str(p) for p in GAME_UDP_PORTS))
            else:
                log("Tailcat: this tailcat binary does not support --udp; UDP 54230 (xi_map) needs a UDP-capable build (e.g. tailcat-sunshine).")
            cmd.append(tc_addr)
            cmd.append(f"{local_coop}:{remote_coop_port}")
            for port in GAME_TCP_PORTS:
                if port != remote_coop_port:
                    cmd.append(str(port))

            log_fh = subprocess.DEVNULL
            if kit:
                log_dir = os.path.join(kit, "logs")
                os.makedirs(log_dir, exist_ok=True)
                log_fh = open(os.path.join(log_dir, "tailcat-visitor.log"), "ab")
            try:
                self.proc = subprocess.Popen(
                    cmd, stdout=log_fh, stderr=subprocess.STDOUT,
                    creationflags=NO_WINDOW, **({} if os.name == "nt" else {"start_new_session": True}),
                )
            finally:
                if log_fh is not subprocess.DEVNULL:
                    log_fh.close()
            self.target_addr = tc_addr
            self.remote_coop_port = remote_coop_port
            self.local_coop_port = local_coop
            self.udp_enabled = udp_ok

            deadline = time.time() + wait
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Tailcat forward exited early (code {self.proc.returncode}).")
                if _port_open(local_coop):
                    log(f"Tailcat visitor tunnel ready on 127.0.0.1:{local_coop}" + (" (+ UDP 54230)." if udp_ok else "."))
                    return "127.0.0.1", local_coop
                time.sleep(0.2)
            self.stop_unlocked()
            raise RuntimeError("Tailcat visitor tunnel did not open in time.")

    def stop_unlocked(self) -> None:
        _stop_proc(self.proc)
        self.proc = None
        self.target_addr = ""
        self.remote_coop_port = 0
        self.local_coop_port = 0

    def stop(self) -> None:
        with self._lock:
            self.stop_unlocked()


_VISITOR_TUNNEL = TailcatForwarder()
atexit.register(_VISITOR_TUNNEL.stop)


def ensure_visitor_tunnel(tc_addr: str, remote_coop_port: int, kit: str | None = None,
                          log=print, wait: float = 12.0) -> tuple[str, int]:
    return _VISITOR_TUNNEL.ensure(tc_addr, remote_coop_port, kit=kit, log=log, wait=wait)


def stop_visitor_tunnel() -> None:
    _VISITOR_TUNNEL.stop()
