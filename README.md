# Autosorter

<p align="center">
  <img src="assets/app_icon.png" width="160" alt="Autosorter 应用图标">
</p>

[![CI](https://github.com/03Wan/Autosorter/actions/workflows/ci.yml/badge.svg)](https://github.com/03Wan/Autosorter/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/03Wan/Autosorter?display_name=tag)](https://github.com/03Wan/Autosorter/releases)
![License](https://img.shields.io/badge/source-MIT%20%7C%20binary-GPLv3-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-green.svg)
![UI](https://img.shields.io/badge/UI-PyQt6-orange.svg)

当前版本：v2.0.2

Autosorter 是一款桌面文件整理助手。当前正式支持范围是 Windows 10/11；macOS 和 Linux 仍属于实验性兼容范围。
它的目标不是“替你手动整理一次”，而是持续把文件流转变成一个可监控、可推荐、可撤销、可回滚的工作流。
程序会在后台监听新文件，给出归类建议，你可以一键处理，也可以进入工作台统一处理批量文件。

- 源代码：[GitHub 仓库](https://github.com/03Wan/Autosorter)
- 版本下载：[GitHub Releases](https://github.com/03Wan/Autosorter/releases)
- 问题反馈：[GitHub Issues](https://github.com/03Wan/Autosorter/issues)

## 平台支持

- Windows：完整功能支持，包含托盘、自启、桌面快捷方式、自动更新等。
- macOS：支持主功能、托盘/菜单栏工作流、扫描、历史、设置和更新检查。
- Linux：支持主功能、系统托盘工作流、扫描、历史、设置和更新检查。

说明：
- Windows 专属功能会在文档里单独标注。
- 不同桌面环境对托盘显示、自启能力、文件系统监听细节的支持可能略有差异。

## 功能总览

1. 文件监听与自动归类
- 支持监听多个目录。
- 支持按后缀白名单和排除规则过滤文件。
- 监听事件带缓冲合并，避免短时间内重复弹窗。
- 新文件到达后会触发推荐处理。

2. 弹窗交互与快速决策
- 可直接选择推荐目录进行归类。
- 可手动指定目录。
- 可一键删除到系统回收站。
- 可选择暂不处理，后续继续保留。

3. 工作台与批量操作
- 提供统一工作台。
- 支持扫描默认监听目录。
- 支持扫描指定文件夹。
- 支持批量查看、批量分发、批量处理。

4. 历史记录与撤销
- 记录 move、new、delete、undo、rename 等行为。
- 支持按历史记录筛选和检索。
- 支持从历史中撤销操作。

5. 智能推荐
- 默认使用本地规则和历史习惯推荐目录。
- 支持可选 LLM 推荐增强。
- LLM 推荐结果可异步回填到弹窗界面。

6. 主题与界面
- 支持浅色、深色、跟随系统三种主题。
- 托盘、工作台、历史、设置界面统一刷新。
- 支持拖出标签页形成独立窗口，再重新附回工作台。

7. 自动更新
- 启动后自动检查更新。
- 发现新版本时会通知用户。
- 用户可选择立即更新或稍后更新。
- 托盘菜单保留手动“检查更新”入口。

8. 系统集成
- Windows 下支持开机自启。
- Windows 下支持创建桌面快捷方式。
- 支持单实例运行。
- 支持系统托盘常驻运行。

9. 首次启动引导
- 首次运行会进入引导。
- 可配置监听目录、归档目录、LLM 参数和部分启动偏好。
- 引导结果会写入运行时配置。

## 工作流程

Autosorter 的主要工作方式如下：

1. 监听指定目录中的新文件。
2. 根据规则、历史和可选 LLM 生成推荐目录。
3. 通过弹窗或工作台让你确认操作。
4. 执行移动、删除、归档或批量处理。
5. 将结果写入历史，方便回溯和撤销。

## 快速开始

### 1. 创建虚拟环境

```powershell
python -m venv .venv
```

### 2. 安装依赖

Windows PowerShell：

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 启动程序

```powershell
python main.py
```

首次运行会进入引导流程。完成后即可开始监听和整理文件。

## 配置说明

Autosorter 使用两类配置，均保存在用户数据目录（Windows：`%LOCALAPPDATA%\Autosorter`），不会写入安装目录：

1. config.ini
- 监听目录
- 目标目录
- 主题
- 缓冲时间
- 弹窗行为

2. config.json
- 引导结果
- LLM 配置
- 启动/安装信息
- 更新源配置

LLM API Key 和私有更新源 access token 不写入 config.json，而是保存在操作系统凭据库中；配置文件只保存 `KEYRING` 标记。
启用智能分类时，API Key 与待分类文件名会通过 HTTPS 发送给所选服务商；文件内容不会发送。请按服务商隐私政策选择是否启用。

历史数据库为 `autosorter_habits.db`。程序每天创建一次一致性备份，保留最近 3 份，文件名为 `autosorter_habits.db.backup-YYYYMMDD`；数据库升级前还会创建一次 `autosorter_habits.db.pre-v2.bak`。

### 更新源配置

程序会读取用户数据目录 config.json 中的 update 段：

```json
{
  "update": {
    "provider": "github",
    "owner": "03Wan",
    "repo": "Autosorter",
    "access_token": "",
    "manifest_url": "",
    "asset_name": "Autosorter.exe",
    "check_timeout_seconds": 12,
    "trusted_download_hosts": [
      "github.com",
      "api.github.com",
      "objects.githubusercontent.com",
      "release-assets.githubusercontent.com"
    ],
    "max_package_mb": 200,
    "signer_subject": "你的 Authenticode 证书主题"
  }
}
```

字段说明：

- provider：更新源类型，当前使用 GitHub Releases。
- owner：仓库拥有者。
- repo：仓库名称。
- access_token：私有仓库时可填写访问令牌。
- manifest_url：自定义更新清单地址，填写后优先使用该接口。
- asset_name：发布附件文件名，默认是 Autosorter.exe。
- check_timeout_seconds：检查更新超时时间。
- trusted_download_hosts：允许下载清单和安装包的 HTTPS 域名。
- max_package_mb：更新包大小上限。
- signer_subject：Windows 数字签名证书主题；未配置时不会自动安装。

程序默认读取 [`03Wan/Autosorter`](https://github.com/03Wan/Autosorter) 的最新 GitHub Release。私有仓库可在系统凭据库中配置 GitHub Personal Access Token；公开仓库无需令牌。

更新检查逻辑：

- 启动后自动检查。
- 若发现新版本，会先验证清单是否包含 SHA-256。
- 下载地址必须使用 HTTPS 并属于可信域名。
- 下载后必须同时通过 SHA-256 和 Windows Authenticode 发布者验证。
- 任一验证失败时，更新包不会执行或替换现有程序。

## Windows 专属能力

- 开机自动后台启动。
- 创建桌面快捷方式。
- 自动更新替换当前可执行文件。

## 打包发布

推荐使用 Python 打包脚本：

```powershell
python build.py
```

或使用 Windows 批处理：

```bat
build_win.bat
```

打包产物：

- [dist/Autosorter.exe](dist/Autosorter.exe)
- `dist/Autosorter.exe.sha256`（供更新清单和离线校验使用）
- `dist/licenses/` 与发行许可文档

构建后先执行结构与完整性验收：

```powershell
python release_verify.py
```

正式对外发布前，必须先使用组织的代码签名证书签署 `Autosorter.exe`，再执行严格验收：

```powershell
$env:AUTOSORTER_SIGNER_SUBJECT='证书中的完整 Subject'
python release_verify.py --require-signature
```

严格验收会在签名缺失、无效或 Subject 不是精确匹配时失败。仓库不保存证书、私钥或证书密码。

项目方取得 Windows 代码签名证书后，可使用以下流程完成签名、重算哈希和严格验收：

```powershell
.\scripts\sign_release.ps1 `
  -CertificateThumbprint '证书 SHA-1 指纹（40 位十六进制）' `
  -SignerSubject '证书中的完整 Subject'
```

该脚本仅使用 Windows 证书存储或 HSM 中已有的私钥；不会把证书、私钥或密码写入仓库。签名失败或验证失败时会停止流程。

签名与严格验收通过后，可使用 GitHub CLI 创建或更新 Release，并上传程序及 SHA-256 文件：

```powershell
.\scripts\upload_github_release.ps1 -Tag 'v2.0.0'
```

发布脚本固定使用 [`03Wan/Autosorter`](https://github.com/03Wan/Autosorter)，执行前请先运行 `gh auth login`。
自动更新接口只读取已发布且非草稿的 Release；首次启用前请至少发布一个包含 `Autosorter.exe` 与 `Autosorter.exe.sha256` 的版本。

## 测试

```powershell
python -m pytest -q
```

## 常见问题

1. 检查更新时提示未配置更新源
- 检查用户数据目录是否存在 config.json。
- 确认 update.owner 和 update.repo 已填写，或者 manifest_url 可访问。

2. 检测到新版本但提示安全更新不可用
- 检查 GitHub Release 中的附件名是否与 asset_name 一致。
- 自定义清单必须返回 version、download_url、notes 和 sha256。
- 检查 trusted_download_hosts 与 signer_subject 是否匹配正式发布包。

3. 监听没有触发
- 检查监听目录是否存在。
- 检查后缀白名单是否包含目标文件类型。
- 检查排除规则是否误过滤。

4. macOS 或 Linux 行为不同
- 当前正式支持范围为 Windows 10/11；其他平台属于实验性兼容，不承诺回收站撤销和自动更新。

## 项目结构

```text
Autosorter/
├── main.py
├── config.py
├── database.py
├── executor.py
├── watcher.py
├── ui.py
├── app/
├── config/
├── scripts/
├── tests/
└── dist/
```

## 许可证

项目原创源码按 MIT License 提供。官方 PyQt6 可执行文件作为组合发行物按 GPL-3.0-only 分发；每次公开发布必须同步提供对应版本源码，并携带 `dist/licenses/`、`DISTRIBUTION_LICENSE.md` 与第三方许可清单。若无法履行 GPLv3 义务，发布方必须改用有效的 PyQt 商业许可证。
