import argparse
import hashlib
import importlib.util
import importlib.metadata as metadata
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parent
APP_ICON = ROOT / "app.ico"
MAIN_FILE = ROOT / "main.py"
PROVIDERS_FILE = ROOT / "config" / "llm_providers.json"
VERSION_FILE = ROOT / "version_info.txt"
RUNTIME_DISTRIBUTIONS = (
    "PyQt6", "Send2Trash", "watchdog", "requests", "keyring",
    "pypdf", "Pillow", "rapidocr", "onnxruntime", "PyMuPDF",
)


def run(cmd: list[str], cwd: Path) -> None:
    print("[RUN]", " ".join(cmd))
    subprocess.run(cmd, cwd=str(cwd), check=True)


def verify_icon(icon_path: Path) -> None:
    if not icon_path.exists():
        raise FileNotFoundError(f"未找到图标文件：{icon_path}")
    if icon_path.read_bytes()[:4] != b"\x00\x00\x01\x00":
        raise ValueError(f"图标文件无效或已损坏：{icon_path}")
    print(f"[OK] 使用图标：{icon_path}（{icon_path.stat().st_size} bytes）")


def clean_build_artifacts() -> None:
    for folder in (ROOT / "dist", ROOT / "build"):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            print(f"[CLEAN] 已移除 {folder}")
    spec_file = ROOT / "Autosorter.spec"
    if spec_file.exists():
        spec_file.unlink(missing_ok=True)
        print(f"[CLEAN] 已移除 {spec_file}")


def pyinstaller_command() -> list[str]:
    data_sep = ";" if os.name == "nt" else ":"
    rapidocr_spec = importlib.util.find_spec("rapidocr")
    if rapidocr_spec is None or not rapidocr_spec.submodule_search_locations:
        raise FileNotFoundError("未安装 RapidOCR，无法打包离线 OCR 模型")
    rapidocr_root = Path(next(iter(rapidocr_spec.submodule_search_locations)))
    command = [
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
        f"{APP_ICON}{data_sep}.",
        "--add-data",
        f"{ROOT / 'assets'}{data_sep}assets",
        "--add-data",
        f"{PROVIDERS_FILE}{data_sep}config",
        "--add-data",
        f"{rapidocr_root / 'config.yaml'}{data_sep}rapidocr",
        "--add-data",
        f"{rapidocr_root / 'default_models.yaml'}{data_sep}rapidocr",
        "--add-data",
        f"{rapidocr_root / 'models'}{data_sep}rapidocr/models",
    ]
    if os.name == "nt":
        command.extend(["--version-file", str(VERSION_FILE)])
    # RapidOCR exposes several optional inference engines. Autosorter uses ONNX
    # Runtime only; excluding the others avoids bundling gigabytes of unrelated
    # ML frameworks and prevents their DLL hooks from destabilising the build.
    for optional_backend in (
        "torch", "torchvision", "transformers", "openvino",
        "paddle", "paddleocr", "tensorflow", "keras",
        "rapidocr.inference_engine.pytorch",
        "rapidocr.inference_engine.openvino",
    ):
        command.extend(["--exclude-module", optional_backend])
    command.append(str(MAIN_FILE))
    return command


def verify_output_exists() -> Path:
    executable = ROOT / "dist" / ("Autosorter.exe" if os.name == "nt" else "Autosorter")
    if not executable.is_file():
        raise FileNotFoundError(f"未找到打包输出：{executable}")
    print(f"[OK] 输出文件已生成：{executable}")
    return executable


def _dependency_closure(root_names: tuple[str, ...]) -> list[metadata.Distribution]:
    queue = list(root_names)
    found: dict[str, metadata.Distribution] = {}
    while queue:
        requested = queue.pop(0)
        try:
            dist = metadata.distribution(requested)
        except metadata.PackageNotFoundError:
            print(f"[WARN] 无法收集许可信息，依赖未安装：{requested}")
            continue
        canonical = (dist.metadata.get("Name") or requested).lower().replace("_", "-")
        if canonical in found:
            continue
        found[canonical] = dist
        for raw_requirement in dist.requires or []:
            requirement = Requirement(raw_requirement)
            if requirement.marker and not requirement.marker.evaluate():
                continue
            queue.append(requirement.name)
    return sorted(found.values(), key=lambda item: (item.metadata.get("Name") or "").lower())


def collect_release_notices() -> None:
    """Ship exact installed license files and a reproducible dependency inventory."""
    dist_dir = ROOT / "dist"
    license_dir = dist_dir / "licenses"
    license_dir.mkdir(parents=True, exist_ok=True)
    inventory = ["Autosorter runtime dependency inventory", "Generated from the exact build environment.", ""]
    for dist in _dependency_closure(RUNTIME_DISTRIBUTIONS):
        name = dist.metadata.get("Name") or "unknown"
        version = dist.version
        expression = dist.metadata.get("License-Expression") or dist.metadata.get("License") or "See bundled notice"
        inventory.append(f"{name}=={version} | {expression}")
        package_dir = license_dir / f"{name}-{version}"
        copied = 0
        for entry in dist.files or []:
            entry_path = Path(str(entry))
            lowered = "/".join(entry_path.parts).lower()
            filename = entry_path.name.lower()
            if "licenses/" not in lowered and not filename.startswith(("license", "copying", "notice")):
                continue
            source = Path(dist.locate_file(entry))
            if not source.is_file():
                continue
            package_dir.mkdir(parents=True, exist_ok=True)
            destination = package_dir / entry_path.name
            if destination.exists():
                destination = package_dir / f"{copied}-{entry_path.name}"
            shutil.copy2(source, destination)
            copied += 1
        if copied == 0:
            inventory.append(f"  WARNING: no installed license file discovered for {name}")

    (license_dir / "THIRD_PARTY_INVENTORY.txt").write_text("\n".join(inventory) + "\n", encoding="utf-8")
    for document in ("LICENSE", "THIRD_PARTY_LICENSES.md", "DISTRIBUTION_LICENSE.md"):
        source = ROOT / document
        if source.exists():
            shutil.copy2(source, dist_dir / document)
    print(f"[OK] 发行许可与依赖清单已写入：{license_dir}")


def write_release_checksum(executable: Path) -> Path:
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    checksum_file = executable.with_name(f"{executable.name}.sha256")
    checksum_file.write_text(f"{digest}  {executable.name}\n", encoding="ascii")
    print(f"[OK] SHA-256 校验清单已生成：{checksum_file}")
    return checksum_file


def write_release_archive(executable: Path) -> Path:
    """Create a Windows distribution archive containing every required notice."""
    dist_dir = executable.parent
    archive = dist_dir / "Autosorter-windows-x64.zip"
    required_files = [
        executable,
        executable.with_name(f"{executable.name}.sha256"),
        *(dist_dir / name for name in ("LICENSE", "THIRD_PARTY_LICENSES.md", "DISTRIBUTION_LICENSE.md")),
    ]
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in required_files:
            bundle.write(path, path.name)
        for path in sorted((dist_dir / "licenses").rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(dist_dir).as_posix())
    print(f"[OK] 完整 Windows 发行包已生成：{archive}")
    return archive


def install_deps() -> None:
    run([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements-build.txt"), "--quiet"], ROOT)


def validate_inputs() -> None:
    verify_icon(APP_ICON)
    if not MAIN_FILE.exists():
        raise FileNotFoundError(f"入口文件不存在：{MAIN_FILE}")
    if not (ROOT / "assets").is_dir():
        raise FileNotFoundError("未找到 assets 资源目录")
    if not PROVIDERS_FILE.exists():
        raise FileNotFoundError(f"未找到 LLM provider 配置：{PROVIDERS_FILE}")
    if os.name == "nt" and not VERSION_FILE.exists():
        raise FileNotFoundError(f"未找到 Windows 版本资源：{VERSION_FILE}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Autosorter 可复现打包脚本")
    parser.add_argument("--skip-install", action="store_true", help="跳过依赖安装")
    parser.add_argument("--dry-run", action="store_true", help="仅打印命令，不执行构建")
    args = parser.parse_args()
    try:
        validate_inputs()
        if not args.skip_install and not args.dry_run:
            print("[Step 1] 安装并验证依赖…")
            install_deps()
        print("[Step 2] 清理旧构建文件…")
        if not args.dry_run:
            clean_build_artifacts()
        print("[Step 3] 使用 PyInstaller 打包…")
        command = pyinstaller_command()
        if args.dry_run:
            print("[DRY-RUN]", " ".join(command))
            return 0
        run(command, ROOT)
        executable = verify_output_exists()
        collect_release_notices()
        write_release_checksum(executable)
        archive = write_release_archive(executable)
        write_release_checksum(archive)
        print("[DONE] 构建完成。")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
