import os
import sys
import shutil
import configparser
import io
import logging


def get_app_data_dir() -> str:
    """返回用户级持久数据目录（用于跨版本保留配置与状态）。"""
    override = os.environ.get("AUTOSORTER_DATA_DIR")
    if override:
        path = os.path.abspath(override)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "Autosorter")
    else:
        path = os.path.join(os.path.expanduser("~"), ".autosorter")
    os.makedirs(path, exist_ok=True)
    return path


def get_user_data_file(name: str) -> str:
    """Return a user-data path and migrate the legacy colocated file once."""
    target = os.path.join(get_app_data_dir(), name)
    legacy_dir = (
        os.path.dirname(os.path.abspath(sys.executable))
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__))
    )
    legacy = os.path.join(legacy_dir, name)
    if os.path.exists(legacy) and not os.path.exists(target):
        try:
            shutil.copy2(legacy, target)
        except Exception as exc:
            logging.warning("迁移旧用户文件失败 %s: %s", name, exc)
    return target

def _config_base_dir() -> str:
    get_user_data_file("config.ini")
    return get_app_data_dir()


# config.ini 始终放在用户数据目录，避免安装目录只读并支持跨版本保留。
CONFIG_FILE = os.path.join(_config_base_dir(), "config.ini")

DEFAULT_CONFIG = {
    "monitor": {
        "watch_dirs": "",           # 首次运行时由向导或 OS 路径填充
        "exclude_patterns": ".git,node_modules,.tmp,~$,Thumbs.db",
        "allowed_extensions": ".doc,.docx,.xls,.xlsx,.ppt,.pptx,.pdf,.wps,.et,.dps,.csv,.tsv,.txt,.md,.rtf,.odt,.ods,.odp,.pages,.numbers,.key,.epub,.mobi,.jpg,.jpeg,.png,.gif,.bmp,.webp,.svg,.heic,.ico,.tif,.tiff,.raw,.cr2,.nef,.psd,.ai,.mp4,.mkv,.avi,.mov,.wmv,.flv,.webm,.m4v,.rmvb,.3gp,.mp3,.wav,.flac,.aac,.m4a,.ogg,.wma,.aiff,.zip,.rar,.7z,.tar,.gz,.bz2,.xz,.iso,.cab,.py,.js,.ts,.jsx,.tsx,.vue,.html,.htm,.css,.scss,.less,.json,.yaml,.yml,.xml,.toml,.ini,.sql,.ipynb,.sh,.exe,.msi,.bat,.cmd,.com,.scr,.ps1,.psm1,.vbs,.jar,.db,.sqlite,.accdb,.parquet"
    },
    "archive": {
        "target_dir": ""            # 首次运行时填充
    },
    "ui": {
        "theme": "light"
    },
    "behavior": {
        "buffer_interval_ms": "1200",
        "toast_auto_close_seconds": "5",
        "dnd_on_startup": "false",
        "first_run": "true"
    }
}


def is_first_run() -> bool:
    """是否是第一次启动（配置文件不存在，或 first_run=true）"""
    if not os.path.exists(CONFIG_FILE):
        return True
    cfg = load_config()
    return cfg.getboolean("behavior", "first_run", fallback=True)


def load_config() -> configparser.ConfigParser:
    config = configparser.ConfigParser()
    config.read_dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_FILE):
        config.read(CONFIG_FILE, encoding="utf-8")
    return config


def atomic_write_text(path: str, content: str) -> None:
    temp_path = f"{path}.tmp"
    with open(temp_path, "w", encoding="utf-8", newline="") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp_path, path)


def save_config(config: configparser.ConfigParser) -> bool:
    try:
        buffer = io.StringIO()
        config.write(buffer)
        atomic_write_text(CONFIG_FILE, buffer.getvalue())
        logging.info(f"配置已保存至 {CONFIG_FILE}")
        return True
    except Exception as e:
        logging.error(f"配置保存失败: {e}")
        return False


def mark_onboarding_done(config: configparser.ConfigParser):
    if not config.has_section("behavior"):
        config.add_section("behavior")
    config.set("behavior", "first_run", "false")
    save_config(config)


# ---- 便捷 getter / setter ----

def get_watch_dirs(config: configparser.ConfigParser) -> list[str]:
    raw = config.get("monitor", "watch_dirs", fallback="")
    return [d.strip() for d in raw.split(",") if d.strip()]


def set_watch_dirs(config: configparser.ConfigParser, dirs: list[str]):
    if not config.has_section("monitor"):
        config.add_section("monitor")
    config.set("monitor", "watch_dirs", ",".join(dirs))


def get_target_dir(config: configparser.ConfigParser) -> str:
    return config.get("archive", "target_dir", fallback="")


def set_target_dir(config: configparser.ConfigParser, path: str):
    if not config.has_section("archive"):
        config.add_section("archive")
    config.set("archive", "target_dir", path)


def get_theme(config: configparser.ConfigParser) -> str:
    value = config.get("ui", "theme", fallback="light").strip().lower()
    if value not in {"light", "dark", "system"}:
        return "light"
    return value


def set_theme(config: configparser.ConfigParser, theme: str):
    if not config.has_section("ui"):
        config.add_section("ui")
    value = (theme or "light").strip().lower()
    if value not in {"light", "dark", "system"}:
        value = "light"
    config.set("ui", "theme", value)


def get_buffer_ms(config: configparser.ConfigParser) -> int:
    return config.getint("behavior", "buffer_interval_ms", fallback=1200)


def set_buffer_ms(config: configparser.ConfigParser, ms: int):
    if not config.has_section("behavior"):
        config.add_section("behavior")
    config.set("behavior", "buffer_interval_ms", str(ms))


def get_toast_auto_close_seconds(config: configparser.ConfigParser) -> int:
    val = config.getint("behavior", "toast_auto_close_seconds", fallback=5)
    return max(1, min(60, val))


def set_toast_auto_close_seconds(config: configparser.ConfigParser, seconds: int):
    if not config.has_section("behavior"):
        config.add_section("behavior")
    value = max(1, min(60, int(seconds)))
    config.set("behavior", "toast_auto_close_seconds", str(value))


def get_exclude_patterns(config: configparser.ConfigParser) -> list[str]:
    raw = config.get("monitor", "exclude_patterns", fallback="")
    return [p.strip() for p in raw.split(",") if p.strip()]


def set_exclude_patterns(config: configparser.ConfigParser, patterns: list[str]):
    if not config.has_section("monitor"):
        config.add_section("monitor")
    config.set("monitor", "exclude_patterns", ",".join(patterns))


def get_allowed_extensions(config: configparser.ConfigParser) -> set[str]:
    raw = config.get("monitor", "allowed_extensions", fallback=DEFAULT_CONFIG["monitor"]["allowed_extensions"])
    result: set[str] = set()
    # Treat an explicitly stored value as an exact whitelist.  The previous
    # union with defaults made it impossible to disable a file type.
    for p in raw.split(","):
        x = p.strip().lower()
        if not x:
            continue
        if not x.startswith("."):
            x = "." + x
        result.add(x)
    return result


def set_allowed_extensions(config: configparser.ConfigParser, extensions: list[str]):
    if not config.has_section("monitor"):
        config.add_section("monitor")
    cleaned: list[str] = []
    for ext in extensions:
        x = (ext or "").strip().lower()
        if not x:
            continue
        if not x.startswith("."):
            x = "." + x
        cleaned.append(x)
    config.set("monitor", "allowed_extensions", ",".join(cleaned))
