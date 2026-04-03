import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_ICON = ROOT / "app.ico"
MAIN_FILE = ROOT / "main.py"
RUNTIME_CONFIG = ROOT / "config.json"


def run(cmd: list[str], cwd: Path) -> None:
    print("[RUN]", " ".join(cmd))
    subprocess.run(cmd, cwd=str(cwd), check=True)


def verify_icon(icon_path: Path) -> None:
    if not icon_path.exists():
        raise FileNotFoundError(f"未找到图标文件: {icon_path}")

    header = icon_path.read_bytes()[:4]
    if header != b"\x00\x00\x01\x00":
        raise ValueError(f"图标文件非法或损坏: {icon_path}")

    print(f"[OK] 使用图标: {icon_path} ({icon_path.stat().st_size} bytes)")


def clean_build_artifacts() -> None:
    for folder in (ROOT / "dist", ROOT / "build"):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            print(f"[CLEAN] removed {folder}")

    spec_file = ROOT / "Autosorter.spec"
    if spec_file.exists():
        spec_file.unlink(missing_ok=True)
        print(f"[CLEAN] removed {spec_file}")


def pyinstaller_command() -> list[str]:
    data_sep = ";" if os.name == "nt" else ":"
    add_data = f"{APP_ICON}{data_sep}."
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--noconsole",
        "--onefile",
        "--clean",
        "--name",
        "Autosorter",
        "--icon",
        str(APP_ICON),
        "--add-data",
        add_data,
        str(MAIN_FILE),
    ]


def move_output_for_windows() -> None:
    if os.name != "nt":
        return

    dist_exe = ROOT / "dist" / "Autosorter.exe"
    if dist_exe.exists():
        print(f"[OK] 输出文件已生成: {dist_exe}")
    else:
        print("[WARN] 未在 dist 目录找到 Autosorter.exe")


def copy_runtime_config_to_dist() -> None:
    dist_dir = ROOT / "dist"
    if not RUNTIME_CONFIG.exists():
        print(f"[WARN] 未找到运行时配置文件: {RUNTIME_CONFIG}")
        return

    dist_dir.mkdir(parents=True, exist_ok=True)
    target = dist_dir / "config.json"
    shutil.copy2(RUNTIME_CONFIG, target)
    print(f"[OK] 已复制运行时配置: {target}")


def install_deps() -> None:
    run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "pyinstaller",
            "PyQt6",
            "watchdog",
            "send2trash",
            "--quiet",
        ],
        cwd=ROOT,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="跨平台打包脚本（固定使用根目录 app.ico）")
    parser.add_argument("--skip-install", action="store_true", help="跳过依赖安装")
    parser.add_argument("--dry-run", action="store_true", help="仅打印命令，不实际执行")
    args = parser.parse_args()

    try:
        verify_icon(APP_ICON)
        if not MAIN_FILE.exists():
            raise FileNotFoundError(f"入口文件不存在: {MAIN_FILE}")

        if not args.skip_install:
            print("[Step 1] Installing / verifying dependencies...")
            if not args.dry_run:
                install_deps()

        print("[Step 2] Cleaning old build files...")
        if not args.dry_run:
            clean_build_artifacts()

        print("[Step 3] Packaging with PyInstaller...")
        cmd = pyinstaller_command()
        if args.dry_run:
            print("[DRY-RUN]", " ".join(cmd))
            return 0

        run(cmd, cwd=ROOT)
        copy_runtime_config_to_dist()
        move_output_for_windows()
        print("[DONE] Build finished.")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())