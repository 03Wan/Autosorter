# Autosorter

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.8%2B-green.svg)
![UI](https://img.shields.io/badge/UI-PyQt6-orange.svg)

当前版本：v1.5.0

Autosorter 是一款跨平台桌面文件整理助手，面向 Windows、macOS 和 Linux。
它的目标不是“替你手动整理一次”，而是持续把文件流转变成一个可监控、可推荐、可撤销、可回滚的工作流。
程序会在后台监听新文件，给出归类建议，你可以一键处理，也可以进入工作台统一处理批量文件。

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

Autosorter 使用两类配置：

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

### 更新源配置

程序会读取根目录的 [config.json](config.json) 中的 update 段。
当前已为你配置好 Gitee 更新源：

```json
{
  "update": {
    "provider": "gitee",
    "owner": "Upp365",
    "repo": "Autosorter",
    "access_token": "",
    "manifest_url": "",
    "asset_name": "Autosorter.exe",
    "check_timeout_seconds": 12
  }
}
```

字段说明：

- provider：更新源类型，当前使用 gitee。
- owner：仓库拥有者。
- repo：仓库名称。
- access_token：私有仓库时可填写访问令牌。
- manifest_url：自定义更新清单地址，填写后优先使用该接口。
- asset_name：发布附件文件名，默认是 Autosorter.exe。
- check_timeout_seconds：检查更新超时时间。

更新检查逻辑：

- 启动后自动检查。
- 若发现新版本，会弹出提示。
- 用户确认后会下载更新并重启应用。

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

## 测试

```powershell
pytest -q
```

## 常见问题

1. 检查更新时提示未配置更新源
- 检查根目录是否存在 [config.json](config.json)。
- 确认 update.owner 和 update.repo 已填写，或者 manifest_url 可访问。

2. 检测到新版本但下载失败
- 检查 Gitee Release 中的附件名是否与 asset_name 一致。
- 如果仓库是私有的，请填写 access_token。
- 如果使用自定义接口，请确保返回 version、download_url、notes。

3. 监听没有触发
- 检查监听目录是否存在。
- 检查后缀白名单是否包含目标文件类型。
- 检查排除规则是否误过滤。

4. Windows 能用，macOS 或 Linux 行为不同
- 部分系统集成功能依赖桌面环境，托盘显示、自启和回收站行为可能略有差异。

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

MIT License
