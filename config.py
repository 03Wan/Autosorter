import os
import configparser
import logging

# config.ini 放在软件同目录下
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")

DEFAULT_CONFIG = {
    "monitor": {
        "watch_dirs": "",           # 首次运行时由向导或 OS 路径填充
<<<<<<< HEAD
        "exclude_patterns": ".git,node_modules,.tmp,~$,Thumbs.db",
        "allowed_extensions": ".doc,.docx,.xls,.xlsx,.ppt,.pptx,.pdf,.wps,.et,.dps,.csv,.txt,.md,.rtf,.jpg,.jpeg,.png,.gif,.bmp,.webp,.svg,.heic,.mp4,.mkv,.avi,.mov,.wmv,.flv,.webm,.m4v,.mp3,.wav,.flac,.aac,.m4a,.ogg,.zip,.rar,.7z,.tar,.gz,.py,.js,.ts,.json,.yaml,.yml,.xml"
=======
        "exclude_patterns": ".git,node_modules,.tmp,~$,Thumbs.db"
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    },
    "archive": {
        "target_dir": ""            # 首次运行时填充
    },
    "ui": {
        "theme": "light"
    },
    "behavior": {
<<<<<<< HEAD
        "buffer_interval_ms": "1200",
=======
        "buffer_interval_ms": "3000",
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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


def save_config(config: configparser.ConfigParser):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            config.write(f)
        logging.info(f"配置已保存至 {CONFIG_FILE}")
    except Exception as e:
        logging.error(f"配置保存失败: {e}")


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
    return config.get("ui", "theme", fallback="light")


def set_theme(config: configparser.ConfigParser, theme: str):
    if not config.has_section("ui"):
        config.add_section("ui")
    config.set("ui", "theme", theme)


def get_buffer_ms(config: configparser.ConfigParser) -> int:
<<<<<<< HEAD
    return config.getint("behavior", "buffer_interval_ms", fallback=1200)
=======
    return config.getint("behavior", "buffer_interval_ms", fallback=3000)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d


def set_buffer_ms(config: configparser.ConfigParser, ms: int):
    if not config.has_section("behavior"):
        config.add_section("behavior")
    config.set("behavior", "buffer_interval_ms", str(ms))


def get_exclude_patterns(config: configparser.ConfigParser) -> list[str]:
    raw = config.get("monitor", "exclude_patterns", fallback="")
    return [p.strip() for p in raw.split(",") if p.strip()]


def set_exclude_patterns(config: configparser.ConfigParser, patterns: list[str]):
    if not config.has_section("monitor"):
        config.add_section("monitor")
    config.set("monitor", "exclude_patterns", ",".join(patterns))
<<<<<<< HEAD


def get_allowed_extensions(config: configparser.ConfigParser) -> set[str]:
    raw = config.get("monitor", "allowed_extensions", fallback=DEFAULT_CONFIG["monitor"]["allowed_extensions"])
    result: set[str] = set()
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
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
