import os
import sys
import time
import signal
import subprocess
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer


WATCH_EXTS = {".py", ".qss", ".json", ".ini"}
IGNORE_DIR_NAMES = {
    ".git",
    ".venv",
    "build",
    "dist",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
}


class RestartOnChangeHandler(FileSystemEventHandler):
    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change

    def on_any_event(self, event):
        if event.is_directory:
            return

        path = Path(event.src_path)
        if path.suffix.lower() not in WATCH_EXTS:
            return

        parts = {p.lower() for p in path.parts}
        if any(name.lower() in parts for name in IGNORE_DIR_NAMES):
            return

        self.on_change(str(path))


class DevRunner:
    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.process = None
        self.last_restart = 0.0

    def start_app(self):
        if self.process and self.process.poll() is None:
            return

        cmd = [sys.executable, str(self.workspace / "main.py")]
        self.process = subprocess.Popen(cmd, cwd=str(self.workspace))
        print(f"[dev-runner] started pid={self.process.pid}")

    def stop_app(self):
        if not self.process:
            return
        if self.process.poll() is not None:
            return

        try:
            if os.name == "nt":
                self.process.terminate()
            else:
                self.process.send_signal(signal.SIGTERM)
            self.process.wait(timeout=5)
        except Exception:
            self.process.kill()
        finally:
            print("[dev-runner] stopped")

    def restart_app(self, reason: str):
        now = time.time()
        if now - self.last_restart < 0.6:
            return
        self.last_restart = now

        print(f"[dev-runner] change detected: {reason}")
        self.stop_app()
        self.start_app()


def main():
    workspace = Path(__file__).resolve().parents[1]
    runner = DevRunner(workspace)
    runner.start_app()

    event_handler = RestartOnChangeHandler(runner.restart_app)
    observer = Observer()
    observer.schedule(event_handler, str(workspace), recursive=True)
    observer.start()

    print("[dev-runner] watching source files; press Ctrl+C to stop")
    try:
        while True:
            if runner.process and runner.process.poll() is not None:
                code = runner.process.returncode
                print(f"[dev-runner] app exited with code {code}, waiting for file changes...")
                runner.process = None
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n[dev-runner] shutting down")
    finally:
        observer.stop()
        observer.join()
        runner.stop_app()


if __name__ == "__main__":
    main()
