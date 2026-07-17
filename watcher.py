import hashlib
import logging
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(threadName)s] - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# 需要绝对过滤的临时文件后缀（下载中/写入中/编辑器临时产物）
TEMP_SUFFIXES = {
    ".crdownload",
    ".part",
    ".tmp",
    ".temp",
    ".download",
    ".partial",
}

# 常见临时/锁文件前缀
TEMP_PREFIXES = (
    "~$",
    ".~",
)

# 默认白名单：仅作为兜底，实际应优先使用配置传入的 allowed_extensions
DEFAULT_VALID_EXTENSIONS = {
    ".doc",
    ".docx",
    ".pdf",
    ".txt",
    ".rtf",
    ".odt",
    ".ods",
    ".odp",
    ".pages",
    ".numbers",
    ".key",
    ".sav",
    ".dta",
    ".xlsx",
    ".xls",
    ".csv",
    ".tsv",
    ".py",
    ".js",
    ".ts",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".toml",
    ".ini",
    ".sql",
    ".ipynb",
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".wmv",
    ".flv",
    ".webm",
    ".m4v",
    ".rmvb",
    ".3gp",
    ".mp3",
    ".wav",
    ".flac",
    ".aac",
    ".m4a",
    ".ogg",
    ".wma",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".bmp",
    ".heic",
    ".ico",
    ".tif",
    ".tiff",
    ".ppt",
    ".pptx",
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".iso",
    ".cab",
    ".md",
    ".xmind",
    ".exe",
    ".msi",
    ".bat",
    ".cmd",
    ".com",
    ".scr",
    ".ps1",
    ".vbs",
    ".jar",
}


def _normalize_extensions(extensions: Optional[Iterable[str]]) -> set[str]:
    """统一后缀格式：去空白、转小写、补前导点。"""
    if not extensions:
        return set()
    normalized: set[str] = set()
    for ext in extensions:
        x = (ext or "").strip().lower()
        if not x:
            continue
        if not x.startswith("."):
            x = "." + x
        normalized.add(x)
    return normalized


def _normalize_path(path: str) -> str:
    """统一路径格式，避免大小写/分隔符差异导致去重失效。"""
    return os.path.normcase(os.path.abspath(path))


def _path_hash(path: str) -> str:
    """对标准化路径做哈希，满足“路径/哈希池”双重索引需求。"""
    normalized = _normalize_path(path)
    return hashlib.sha1(normalized.encode("utf-8", errors="ignore")).hexdigest()


class ProcessedPool:
    """
    已处理池（核心防重复触发机制）。

    设计要点：
    1. 同时保存路径与路径哈希，任何一个命中都视为“已处理”。
    2. 使用 TTL 自动清理，防止长时间运行后内存无限增长。
    3. 线程安全，适配 watchdog 多线程回调。
    """

    def __init__(self, ttl_seconds: int = 1800):
        self.ttl_seconds = ttl_seconds
        self._path_to_ts: dict[str, float] = {}
        self._hash_to_ts: dict[str, float] = {}
        self._fifo = deque()
        self._lock = threading.Lock()

    def add(self, path: str) -> None:
        now = time.time()
        norm = _normalize_path(path)
        phash = _path_hash(path)
        with self._lock:
            self._path_to_ts[norm] = now
            self._hash_to_ts[phash] = now
            self._fifo.append((now, norm, phash))
            self._cleanup_locked(now)

    def contains(self, path: str) -> bool:
        now = time.time()
        norm = _normalize_path(path)
        phash = _path_hash(path)
        with self._lock:
            self._cleanup_locked(now)
            return norm in self._path_to_ts or phash in self._hash_to_ts

    def _cleanup_locked(self, now: float) -> None:
        expire_before = now - self.ttl_seconds
        while self._fifo and self._fifo[0][0] < expire_before:
            _, norm, phash = self._fifo.popleft()
            ts_path = self._path_to_ts.get(norm)
            if ts_path is not None and ts_path < expire_before:
                self._path_to_ts.pop(norm, None)
            ts_hash = self._hash_to_ts.get(phash)
            if ts_hash is not None and ts_hash < expire_before:
                self._hash_to_ts.pop(phash, None)


_GLOBAL_PROCESSED_POOL = ProcessedPool()


def mark_path_as_processed(path: str) -> None:
    """
    供业务层调用：当软件自己移动文件后，务必调用本函数登记新路径。

    这样 watchdog 再监听到该路径事件时，会直接忽略，避免二次提示。
    """
    try:
        if not path:
            return
        _GLOBAL_PROCESSED_POOL.add(path)
        logging.info(f"已登记到已处理池: {path}")
    except Exception as exc:
        logging.exception(f"登记已处理路径失败: {path}, err={exc}")


def mark_paths_as_processed(paths: list[str]) -> None:
    """批量登记，适用于一次性移动多个文件。"""
    try:
        for path in paths:
            mark_path_as_processed(path)
    except Exception as exc:
        logging.exception(f"批量登记已处理路径失败: err={exc}")


def is_valid_file_event(
    file_path: str,
    allowed_extensions: Optional[set[str]] = None,
    exclude_patterns: Optional[set[str]] = None,
) -> bool:
    """
    文件事件过滤器：
    1. 屏蔽目录、隐藏临时文件、系统缓存路径。
    2. 屏蔽 .crdownload 等下载中临时后缀。
    3. 只放行白名单后缀，降低噪音和误触发。
    """
    try:
        if not file_path:
            return False

        base_name = os.path.basename(file_path)
        if not base_name:
            return False

        lower_name = base_name.lower()
        if base_name.startswith(".") or lower_name.startswith(TEMP_PREFIXES):
            return False

        path_lower = os.path.normpath(file_path).replace("\\", "/").casefold()
        path_parts = set(path_lower.split("/"))
        if path_parts.intersection({".cache", ".git", "node_modules"}):
            return False

        if exclude_patterns:
            for pat in exclude_patterns:
                p = (pat or "").strip().lower()
                if p and (p in lower_name or p in path_lower):
                    return False

        _, ext = os.path.splitext(lower_name)
        if ext in TEMP_SUFFIXES:
            return False

        effective_allowed = allowed_extensions if allowed_extensions is not None else DEFAULT_VALID_EXTENSIONS
        if ext not in effective_allowed:
            return False

        return True
    except Exception as exc:
        logging.exception(f"文件事件过滤异常，默认拦截: {file_path}, err={exc}")
        return False


def _can_open_for_append(file_path: str) -> bool:
    """检查文件是否仍被占用。若无法以 append 打开，通常说明文件仍被其他进程锁定。"""
    try:
        with open(file_path, "ab"):
            return True
    except (PermissionError, OSError):
        return False
    except Exception:
        return False


def wait_for_file_ready(
    file_path: str,
    poll_seconds: float = 1,
    timeout_seconds: float = 300,
    cancel_event: threading.Event | None = None,
) -> bool:
    """
    每秒轮询文件状态，直到“解除占用 + 写入稳定”。

    判定逻辑：
    1. 文件存在。
    2. 可以打开（初步认为无占用）。
    3. size 和 mtime 连续两次轮询保持一致（至少稳定 1 秒）。
    """
    last_signature = None
    stable_rounds = 0
    started_at = time.monotonic()

    while True:
        try:
            if cancel_event is not None and cancel_event.is_set():
                return False
            if time.monotonic() - started_at >= timeout_seconds:
                logging.warning("等待文件就绪超时，取消处理: %s", file_path)
                return False
            if not os.path.exists(file_path):
                logging.warning(f"等待就绪时文件消失，取消处理: {file_path}")
                return False

            stat_info = os.stat(file_path)
            signature = (stat_info.st_size, stat_info.st_mtime_ns)
            can_open = _can_open_for_append(file_path)

            if can_open and signature == last_signature:
                stable_rounds += 1
            else:
                stable_rounds = 0

            if can_open and stable_rounds >= 1:
                return True

            last_signature = signature
        except FileNotFoundError:
            logging.warning(f"轮询期间文件已不存在: {file_path}")
            return False
        except Exception as exc:
            logging.exception(f"轮询文件状态异常，将继续重试: {file_path}, err={exc}")

        time.sleep(poll_seconds)


@dataclass
class _BufferedItem:
    path: str
    ts: float


class ReadyBufferQueue:
    """
    缓冲队列：
    - 任一文件就绪后先进入队列，不立即通知上层。
    - 3 秒内若又有新文件加入，计时重置。
    - 达到静默窗口后合并出队，避免短时间内连续弹窗。
    """

    def __init__(self, emit_callback: Callable[[str], None], merge_seconds: int = 3):
        self.emit_callback = emit_callback
        self.merge_seconds = merge_seconds
        self._lock = threading.Lock()
        self._items: dict[str, _BufferedItem] = {}
        self._last_enqueue_time: float | None = None
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="watcher-buffer-queue",
            daemon=True,
        )
        self._thread.start()

    def add(self, file_path: str) -> None:
        try:
            norm = _normalize_path(file_path)
            with self._lock:
                self._items[norm] = _BufferedItem(path=file_path, ts=time.time())
                self._last_enqueue_time = time.time()
            logging.info(f"文件进入缓冲队列: {file_path}")
        except Exception as exc:
            logging.exception(f"加入缓冲队列失败: {file_path}, err={exc}")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                to_emit = []
                with self._lock:
                    if self._items and self._last_enqueue_time is not None:
                        silence = time.time() - self._last_enqueue_time
                        if silence >= self.merge_seconds:
                            to_emit = [v.path for v in self._items.values()]
                            self._items.clear()
                            self._last_enqueue_time = None

                if to_emit:
                    logging.info(f"缓冲窗口到期，合并出队 {len(to_emit)} 个文件")
                    for path in to_emit:
                        try:
                            self.emit_callback(path)
                        except Exception as emit_exc:
                            logging.exception(f"触发就绪回调失败: {path}, err={emit_exc}")
            except Exception as exc:
                logging.exception(f"缓冲队列线程异常: err={exc}")

            time.sleep(0.2)


class DownloadEventHandler(FileSystemEventHandler):
    """watchdog 事件处理器，负责过滤、轮询、去重、入缓冲队列。"""

    def __init__(
        self,
        ready_callback: Callable[[str], None],
        allowed_extensions: Optional[Iterable[str]] = None,
        exclude_patterns: Optional[Iterable[str]] = None,
    ):
        super().__init__()
        self.ready_callback = ready_callback
        self.buffer_queue = ReadyBufferQueue(ready_callback, merge_seconds=3)
        self._inflight_lock = threading.Lock()
        self._inflight_paths: set[str] = set()
        self.allowed_extensions = _normalize_extensions(allowed_extensions)
        if not self.allowed_extensions:
            self.allowed_extensions = set(DEFAULT_VALID_EXTENSIONS)
        self.exclude_patterns = {p.strip().lower() for p in (exclude_patterns or []) if p and p.strip()}
        self._last_modified_ts: dict[str, float] = {}
        self._modified_cooldown_seconds = 1.0
        self._stop_event = threading.Event()
        self._ready_workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="watcher-ready")

    def stop(self) -> None:
        self._stop_event.set()
        self._ready_workers.shutdown(wait=True, cancel_futures=True)
        try:
            self.buffer_queue.stop()
        except Exception as exc:
            logging.exception(f"停止缓冲队列失败: err={exc}")

    def _submit_candidate(self, file_path: str) -> None:
        """统一处理 created/moved 的目标文件路径。"""
        try:
            if not file_path:
                return
            if not is_valid_file_event(
                file_path,
                allowed_extensions=self.allowed_extensions,
                exclude_patterns=self.exclude_patterns,
            ):
                return

            # 关键防重：若命中已处理池，直接忽略。
            if _GLOBAL_PROCESSED_POOL.contains(file_path):
                logging.info(f"命中已处理池，忽略本次事件: {file_path}")
                return

            norm = _normalize_path(file_path)
            with self._inflight_lock:
                if norm in self._inflight_paths:
                    return
                self._inflight_paths.add(norm)

            self._ready_workers.submit(self._wait_and_enqueue, file_path, norm)
        except Exception as exc:
            logging.exception(f"提交候选文件异常: {file_path}, err={exc}")

    def _wait_and_enqueue(self, file_path: str, norm: str) -> None:
        try:
            logging.info(f"检测到文件事件，进入每秒轮询等待就绪: {file_path}")
            ready = wait_for_file_ready(
                file_path,
                poll_seconds=1,
                timeout_seconds=300,
                cancel_event=self._stop_event,
            )
            if not ready:
                return

            # 双重兜底：就绪后再次判断，防止等待期间被软件自身移动后又触发。
            if _GLOBAL_PROCESSED_POOL.contains(file_path):
                logging.info(f"就绪后命中已处理池，忽略: {file_path}")
                return

            self.buffer_queue.add(file_path)
        except Exception as exc:
            logging.exception(f"等待就绪或入队异常: {file_path}, err={exc}")
        finally:
            try:
                with self._inflight_lock:
                    self._inflight_paths.discard(norm)
                    self._last_modified_ts.pop(norm, None)
            except Exception as exc:
                logging.exception(f"清理 inflight 状态失败: {file_path}, err={exc}")

    def on_created(self, event):
        try:
            if event.is_directory:
                return
            self._submit_candidate(event.src_path)
        except Exception as exc:
            logging.exception(f"on_created 处理异常: err={exc}")

    def on_moved(self, event):
        """
        处理“临时文件 -> 正式文件”重命名场景（下载器常见）。
        目标路径在 event.dest_path。
        """
        try:
            if event.is_directory:
                return
            self._submit_candidate(event.dest_path)
        except Exception as exc:
            logging.exception(f"on_moved 处理异常: err={exc}")

    def on_modified(self, event):
        """兜底处理仅触发 modified 的文件写入场景（例如某些下载器/同步盘）。"""
        try:
            if event.is_directory:
                return
            file_path = event.src_path
            norm = _normalize_path(file_path)
            now = time.time()
            last = self._last_modified_ts.get(norm, 0.0)
            if now - last < self._modified_cooldown_seconds:
                return
            self._last_modified_ts[norm] = now
            self._submit_candidate(file_path)
        except Exception as exc:
            logging.exception(f"on_modified 处理异常: err={exc}")


def start_watcher(
    watch_dirs: list[str],
    ready_callback: Callable[[str], None],
    allowed_extensions: Optional[Iterable[str]] = None,
    exclude_patterns: Optional[Iterable[str]] = None,
):
    """
    启动监听器。

    保持与现有调用兼容：返回 Observer 对象。
    额外将处理器挂在 observer._autosorter_handler，供 stop_watcher 清理后台线程。
    """
    event_handler = DownloadEventHandler(
        ready_callback,
        allowed_extensions=allowed_extensions,
        exclude_patterns=exclude_patterns,
    )
    observer = Observer()

    for watch_dir in watch_dirs:
        try:
            if not os.path.exists(watch_dir):
                os.makedirs(watch_dir, exist_ok=True)

            # 待整理只监控根层散落文件。子目录代表用户已有的整理结构，
            # 其中的创建/修改事件不应重新进入待整理队列。
            observer.schedule(event_handler, path=watch_dir, recursive=False)
            logging.info(f"已部署根目录监控: {watch_dir}")
        except Exception as exc:
            logging.exception(f"监听目录部署失败: {watch_dir}, err={exc}")

    try:
        observer.start()
        setattr(observer, "_autosorter_handler", event_handler)
        return observer
    except Exception as exc:
        logging.exception(f"启动 watcher 失败: err={exc}")
        # 启动失败时释放内部线程，防止残留
        try:
            event_handler.stop()
        except Exception:
            pass
        raise


def stop_watcher(observer) -> None:
    """停止监听器并释放关联线程。"""
    if not observer:
        return

    try:
        observer.stop()
        observer.join(timeout=5)
    except Exception as exc:
        logging.exception(f"停止 observer 异常: err={exc}")

    try:
        handler = getattr(observer, "_autosorter_handler", None)
        if handler:
            handler.stop()
    except Exception as exc:
        logging.exception(f"停止 handler 异常: err={exc}")

    logging.info("监控已停止。")
