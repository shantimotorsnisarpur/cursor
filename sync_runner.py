"""Sync Runner for AutoWheel -> Turso automated background sync.
Handles process locking, timestamped logging, log rotation, and status tracking.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_FILE = DATA_DIR / "sync.log"
LOCK_FILE = DATA_DIR / "sync.lock"
STATUS_FILE = DATA_DIR / "sync_status.json"
MAX_LOG_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class FileLock:
    def __init__(self, path: Path):
        self.path = path
        self.acquired = False

    def __enter__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            # If lock is older than 30 minutes, consider it stale and clear it
            try:
                mtime = self.path.stat().st_mtime
                if (time.time() - mtime) > 1800:
                    self.path.unlink(missing_ok=True)
            except OSError:
                pass

        try:
            self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(self.fd, str(os.getpid()).encode())
            self.acquired = True
            return self
        except (OSError, FileExistsError):
            return None

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.acquired:
            try:
                os.close(self.fd)
                self.path.unlink(missing_ok=True)
            except OSError:
                pass


def rotate_log_if_needed():
    if LOG_FILE.exists():
        try:
            if LOG_FILE.stat().st_size > MAX_LOG_SIZE_BYTES:
                old_log = DATA_DIR / "sync.log.old"
                old_log.unlink(missing_ok=True)
                LOG_FILE.rename(old_log)
        except OSError:
            pass


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rotate_log_if_needed()

    with FileLock(LOCK_FILE) as lock:
        if not lock:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Another sync is currently in progress. Skipping.")
            return 0

        start_time = datetime.now()
        start_ts = time.time()
        start_str = start_time.strftime("%Y-%m-%d %H:%M:%S")

        with open(LOG_FILE, "a", encoding="utf-8") as log:
            log.write(f"\n==================================================\n")
            log.write(f"[{start_str}] AutoWheel ➔ Turso Sync Started (PID {os.getpid()})\n")
            log.write(f"==================================================\n")
            log.flush()

            # Redirect stdout and stderr to the log file during sync
            orig_stdout = sys.stdout
            orig_stderr = sys.stderr
            sys.stdout = log
            sys.stderr = log

            status_info = {
                "last_sync_start": start_str,
                "status": "running",
                "pid": os.getpid(),
            }
            try:
                STATUS_FILE.write_text(json.dumps(status_info, indent=2), encoding="utf-8")
            except Exception:
                pass

            success = False
            err_msg = ""
            try:
                # Import and run the sync script
                from sync_from_sqlserver import main as run_sync
                # Ensure sys.argv has default target turso
                sys.argv = ["sync_from_sqlserver.py", "--target", "turso"]
                run_sync()
                success = True
            except Exception as e:
                import traceback
                err_msg = str(e)
                traceback.print_exc(file=log)
            finally:
                sys.stdout = orig_stdout
                sys.stderr = orig_stderr

            duration = round(time.time() - start_ts, 1)
            end_time = datetime.now()
            end_str = end_time.strftime("%Y-%m-%d %H:%M:%S")

            status_str = "SUCCESS" if success else "FAILED"
            log.write(f"\n[{end_str}] AutoWheel ➔ Turso Sync {status_str} in {duration}s\n")
            if err_msg:
                log.write(f"Error: {err_msg}\n")
            log.write(f"--------------------------------------------------\n")
            log.flush()

            final_status = {
                "last_sync_start": start_str,
                "last_sync_end": end_str,
                "status": "success" if success else "failed",
                "duration_seconds": duration,
                "error": err_msg or None,
            }
            try:
                STATUS_FILE.write_text(json.dumps(final_status, indent=2), encoding="utf-8")
            except Exception:
                pass

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
