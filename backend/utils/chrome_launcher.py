"""
Chrome Launcher - Shared helpers for launching real Chrome with CDP debugging.

Used by:
- google_auth.py: Launches Chrome with user's real profile for auth cookie extraction
- test_orchestrator.py: Launches Chrome per agent with temp profiles for Cloudflare bypass

Real Chrome (not Playwright Chromium) is required because Cloudflare fingerprints
and blocks Playwright's bundled browser regardless of injected cookies.
"""
import atexit
import asyncio
import json
import logging
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Module-level registry of active Chrome subprocesses for emergency cleanup
# (e.g., when browser_use calls os._exit on Windows Ctrl+C)
_active_chrome_procs: set[subprocess.Popen] = set()


def find_chrome_binary() -> Optional[str]:
    """Find the real Chrome executable on the system."""
    candidates = []
    if sys.platform == "win32":
        for base in [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application"),
        ]:
            if base:
                candidates.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
                candidates.append(os.path.join(base, "chrome.exe"))
    elif sys.platform == "darwin":
        candidates.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    else:
        # Linux / Unix
        candidates.extend([
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
            "/usr/local/bin/chrome",
        ])

    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def find_chrome_user_data_dir() -> Optional[Path]:
    """Find the user's real Chrome User Data directory."""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        if local_app_data:
            p = Path(local_app_data) / "Google" / "Chrome" / "User Data"
            if p.is_dir():
                return p
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
        if p.is_dir():
            return p
    else:
        p = Path.home() / ".config" / "google-chrome"
        if p.is_dir():
            return p
    return None


def get_active_profile_name(user_data_dir: Path) -> str:
    """Read Local State JSON to find the last-used Chrome profile name.

    Args:
        user_data_dir: Path to Chrome's User Data directory

    Returns:
        Profile folder name (e.g. "Profile 1", "Default")
    """
    local_state_path = user_data_dir / "Local State"
    try:
        data = json.loads(local_state_path.read_text(encoding="utf-8"))
        profile_name = data.get("profile", {}).get("last_used", "Default")
        if profile_name and (user_data_dir / profile_name).is_dir():
            return profile_name
    except Exception as e:
        logger.debug(f"Could not read Local State for active profile: {e}")
    return "Default"


def _copy_file_safe(src: Path, dst: Path) -> bool:
    """Copy a file that may be locked by another process (e.g., running Chrome).

    Tries multiple strategies:
    1. shutil.copy2 (fastest, works when file is not locked)
    2. Python open() read/write (works when file has shared-read access)
    3. Windows 'copy' command (handles some lock scenarios shutil can't)

    Args:
        src: Source file path
        dst: Destination file path

    Returns:
        True if copy succeeded, False otherwise
    """
    # Strategy 1: Standard copy
    try:
        shutil.copy2(str(src), str(dst))
        return True
    except (PermissionError, OSError):
        pass

    # Strategy 2: Manual read/write (works if Chrome allows shared reads)
    try:
        with open(src, "rb") as f:
            data = f.read()
        with open(dst, "wb") as f:
            f.write(data)
        return True
    except (PermissionError, OSError):
        pass

    # Strategy 3: Windows copy command (different file handle semantics)
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["cmd", "/c", "copy", "/Y", str(src), str(dst)],
                capture_output=True, timeout=5,
            )
            if result.returncode == 0 and dst.is_file():
                return True
        except Exception:
            pass

    return False


def _copy_sqlite_safe(src: Path, dst: Path) -> bool:
    """Copy a SQLite database that may be locked by Chrome.

    Uses SQLite's backup API as fallback, which works even when Chrome
    holds the database open (SQLite WAL mode allows concurrent readers).

    Args:
        src: Source SQLite database path
        dst: Destination path

    Returns:
        True if copy succeeded, False otherwise
    """
    # Strategy 1: Standard file copy
    try:
        shutil.copy2(str(src), str(dst))
        return True
    except (PermissionError, OSError):
        pass

    # Strategy 2: SQLite backup API (works with WAL-mode locks)
    try:
        src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
        dst_conn = sqlite3.connect(str(dst))
        src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()
        return True
    except Exception as e:
        logger.debug(f"SQLite backup failed for {src.name}: {e}")

    # Strategy 3: Manual read/write
    try:
        with open(src, "rb") as f:
            data = f.read()
        with open(dst, "wb") as f:
            f.write(data)
        return True
    except (PermissionError, OSError):
        pass

    # Strategy 4: Windows copy command
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["cmd", "/c", "copy", "/Y", str(src), str(dst)],
                capture_output=True, timeout=5,
            )
            if result.returncode == 0 and dst.is_file():
                return True
        except Exception:
            pass

    return False


def prepare_profile_with_cookies(temp_dir: str) -> bool:
    """Copy real Chrome profile data into an agent's temp profile directory.

    Copies fingerprint-relevant files from the user's real Chrome profile:
    - Local State (DPAPI encryption key for cookies)
    - {profile}/Network/Cookies + journal (cookie database)
    - {profile}/Preferences (language, locale, settings — affects Cloudflare fingerprint)
    - {profile}/Secure Preferences (signed prefs integrity)
    - {profile}/Web Data + journal (autofill, form data)
    - {profile}/Login Data + journal (saved logins)

    Since the same Windows user runs both Chrome and our agents, DPAPI
    decryption works automatically in the copied profile.

    Args:
        temp_dir: Path to the agent's temporary Chrome profile directory

    Returns:
        True if cookies were copied successfully, False otherwise
    """
    try:
        user_data_dir = find_chrome_user_data_dir()
        if not user_data_dir:
            logger.warning("Cannot copy cookies: Chrome User Data dir not found")
            return False

        # Verify essential source files exist
        local_state_src = user_data_dir / "Local State"

        if not local_state_src.is_file():
            logger.warning(f"Local State not found at {local_state_src}")
            return False

        # Destination paths — agent Chrome always uses "Default" as its profile
        dest_default = Path(temp_dir) / "Default"
        dest_network_dir = dest_default / "Network"
        dest_network_dir.mkdir(parents=True, exist_ok=True)

        # 1. Copy Local State (encryption key) — essential
        dest_local_state = Path(temp_dir) / "Local State"
        if not _copy_file_safe(local_state_src, dest_local_state):
            logger.warning("Failed to copy Local State (encryption key) — cookies won't decrypt")
            return False

        # 2. Copy cookies (SQLite DB) — essential
        #    Try active profile first, then fall back to other profiles.
        active_profile_name = get_active_profile_name(user_data_dir)
        profile_candidates = [active_profile_name]
        try:
            for entry in user_data_dir.iterdir():
                if not entry.is_dir():
                    continue
                if entry.name == "Default" or entry.name.startswith("Profile "):
                    if entry.name not in profile_candidates:
                        profile_candidates.append(entry.name)
        except Exception:
            pass

        profile_name = ""
        profile_dir = None
        cookies_src = None
        copied_cookie_db = False
        attempted_profiles = []

        for candidate in profile_candidates:
            candidate_dir = user_data_dir / candidate
            # Modern Chrome path
            candidate_cookies = candidate_dir / "Network" / "Cookies"
            # Legacy fallback path
            if not candidate_cookies.is_file():
                legacy_cookies = candidate_dir / "Cookies"
                if legacy_cookies.is_file():
                    candidate_cookies = legacy_cookies

            if not candidate_cookies.is_file():
                continue

            attempted_profiles.append(candidate)
            dest_cookies = dest_network_dir / "Cookies"
            if _copy_sqlite_safe(candidate_cookies, dest_cookies):
                profile_name = candidate
                profile_dir = candidate_dir
                cookies_src = candidate_cookies
                copied_cookie_db = True
                break

        if not copied_cookie_db or not profile_dir or not cookies_src:
            if attempted_profiles:
                logger.warning(
                    "Failed to copy Cookies DB from Chrome profiles "
                    f"{attempted_profiles} — no cookies to inject"
                )
            else:
                logger.warning("No Chrome profile with a Cookies DB was found")
            return False

        dest_cookies = dest_network_dir / "Cookies"
        cookie_parent_dir = cookies_src.parent
        for cookie_aux in ["Cookies-journal", "Cookies-wal", "Cookies-shm"]:
            aux_src = cookie_parent_dir / cookie_aux
            if aux_src.is_file():
                _copy_file_safe(aux_src, dest_network_dir / cookie_aux)

        # 3. Copy profile-level files that affect browser fingerprint
        #    These are small (<200KB each) and help Cloudflare recognize
        #    the browser as matching the original session.
        #    Non-essential: failures here are logged but don't abort.
        sqlite_files = {"Web Data", "Login Data"}
        profile_files = [
            "Preferences",           # language, locale, settings (~150KB)
            "Secure Preferences",    # signed prefs integrity (~40KB)
            "Web Data",              # autofill data (~500KB)
            "Web Data-journal",
            "Login Data",            # saved logins
            "Login Data-journal",
        ]
        copied_extras = []
        for fname in profile_files:
            src = profile_dir / fname
            if src.is_file():
                dst = dest_default / fname
                if fname in sqlite_files:
                    ok = _copy_sqlite_safe(src, dst)
                else:
                    ok = _copy_file_safe(src, dst)
                if ok:
                    copied_extras.append(fname)
                else:
                    logger.debug(f"Could not copy {fname} (non-essential, skipping)")

        # 4. Copy Network-level state files (transport security, HSTS pins)
        network_files = [
            "Network Persistent State",
            "TransportSecurity",
        ]
        for fname in network_files:
            src = profile_dir / "Network" / fname
            if src.is_file():
                if _copy_file_safe(src, dest_network_dir / fname):
                    copied_extras.append(f"Network/{fname}")

        logger.info(
            f"Copied profile into temp dir: profile={profile_name}, "
            f"cookies={'copied'}, "
            f"extras=[{', '.join(copied_extras)}]"
        )
        return True

    except Exception as e:
        logger.warning(f"Profile copy failed: {e}")
        return False


def find_free_port() -> int:
    """Find a free TCP port for Chrome's debugging interface."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def wait_for_port(port: int, timeout: float = 15.0) -> bool:
    """Wait for a TCP port to become reachable."""
    import time
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except (ConnectionRefusedError, OSError):
            await asyncio.sleep(0.5)
    return False


def launch_chrome(
    port: int,
    user_data_dir: str,
    url: str = "about:blank",
    headless: bool = False,
    user_agent: Optional[str] = None,
    extra_args: Optional[list] = None,
) -> subprocess.Popen:
    """Launch a real Chrome subprocess with remote debugging enabled.

    Args:
        port: Remote debugging port (unique per instance)
        user_data_dir: Chrome user data directory (temp dir for agents, real dir for auth)
        url: Initial URL to open (default: about:blank)
        headless: Whether to run in headless mode (uses --headless=new for Chrome 112+)
        user_agent: Custom user agent string
        extra_args: Additional Chrome command-line arguments

    Returns:
        subprocess.Popen handle for the Chrome process

    Raises:
        RuntimeError: If Chrome binary not found
    """
    chrome_path = find_chrome_binary()
    if not chrome_path:
        if sys.platform == "win32":
            msg = "Could not find Google Chrome. Expected: Program Files\\Google\\Chrome\\Application\\chrome.exe"
        elif sys.platform == "darwin":
            msg = "Could not find Google Chrome. Expected: /Applications/Google Chrome.app"
        else:
            msg = "Could not find Google Chrome or Chromium. Please install it (e.g. 'sudo apt install chromium-browser' or 'sudo request_install chrome')."

        raise RuntimeError(msg)

    args = [
        chrome_path,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={user_data_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
    ]

    if headless:
        args.append("--headless=new")

    if user_agent:
        args.append(f"--user-agent={user_agent}")

    if extra_args:
        args.extend(extra_args)

    # URL must be last argument
    args.append(url)

    logger.info(f"Launching Chrome: port={port}, profile={user_data_dir}, headless={headless}")
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _active_chrome_procs.add(proc)
    return proc


async def launch_chrome_and_wait(
    port: int,
    user_data_dir: str,
    url: str = "about:blank",
    headless: bool = False,
    user_agent: Optional[str] = None,
    extra_args: Optional[list] = None,
    timeout: float = 15.0,
) -> subprocess.Popen:
    """Launch Chrome and wait for the debug port to become ready.

    Convenience wrapper that combines launch_chrome() + wait_for_port().

    Returns:
        subprocess.Popen handle

    Raises:
        RuntimeError: If Chrome doesn't start or port doesn't open in time
    """
    proc = launch_chrome(
        port=port,
        user_data_dir=user_data_dir,
        url=url,
        headless=headless,
        user_agent=user_agent,
        extra_args=extra_args,
    )

    ready = await wait_for_port(port, timeout=timeout)
    if not ready:
        logger.warning(f"Chrome debug port {port} not ready after {timeout}s — proceeding anyway")

    return proc


def _kill_process_tree(pid: int) -> None:
    """Kill a process and all its children using psutil.

    Works cross-platform and handles Chrome's multi-process architecture
    (renderer, GPU, utility processes).
    """
    import psutil
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        parent.kill()
        for child in children:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(children, timeout=3)
    except psutil.NoSuchProcess:
        pass  # Already dead


def kill_chrome(proc: subprocess.Popen, timeout: int = 5) -> None:
    """Kill a Chrome subprocess and its entire process tree.

    Args:
        proc: Chrome subprocess to kill
        timeout: Seconds to wait for graceful termination before force-killing
    """
    try:
        _kill_process_tree(proc.pid)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    _active_chrome_procs.discard(proc)


def kill_all_tracked_chrome() -> None:
    """Kill all tracked Chrome subprocesses and their children.

    Used for emergency cleanup on hard exit (signal handlers, atexit).
    """
    for proc in list(_active_chrome_procs):
        try:
            _kill_process_tree(proc.pid)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    _active_chrome_procs.clear()


def _atexit_kill_chrome():
    """Last-resort cleanup: kill any Chrome processes still tracked at interpreter exit."""
    if _active_chrome_procs:
        kill_all_tracked_chrome()


atexit.register(_atexit_kill_chrome)


def cleanup_temp_profile(profile_dir: str) -> None:
    """Remove a temporary Chrome profile directory.

    Args:
        profile_dir: Path to the temp profile directory to remove
    """
    import shutil
    try:
        if os.path.isdir(profile_dir):
            shutil.rmtree(profile_dir, ignore_errors=True)
            logger.debug(f"Cleaned up temp profile: {profile_dir}")
    except Exception as e:
        logger.warning(f"Failed to clean up temp profile {profile_dir}: {e}")
