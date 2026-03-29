# Autosorter

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.8%2B-green.svg)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-orange.svg)

Autosorter 是一个基于 PyQt6 的桌面文件整理助手。

它会在后台监听常用目录（如下载、桌面等），当发现新文件时给出建议归档路径；推荐优先使用本地习惯数据，必要时可通过 OpenAI 兼容接口异步调用 LLM 做补充判断。

## 功能概览

- 实时目录监听，带缓冲合并，减少短时间连续弹窗。
- 文件事件去重池，避免重复处理同一路径。
- 支持按文件扩展名自动推荐归档目录（如 Word -> 文档、XLSX -> 表格）。
- 归档移动时自动处理重名冲突。
- 删除进入系统回收站，支持按原路径撤销恢复。
- 历史记录面板，可追溯移动、删除、撤销等操作。
- 首次启动引导（Onboarding），自动生成运行配置。
- 设置面板支持管理监听目录、缓冲时间、LLM Provider、API Key、模型等。

## 环境要求

- Python 3.8+
- Windows / Linux / macOS（当前默认体验更偏向 Windows）

## 安装与运行

1. 克隆项目并进入目录

```bash
git clone <your-repo-url>
cd Autosorter
```

2. 创建并激活虚拟环境

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Windows CMD:

```bat
.venv\Scripts\activate.bat
```

Linux/macOS:

```bash
source .venv/bin/activate
```

3. 安装依赖

```bash
pip install -r requirements.txt
```

4. 启动

```bash
python main.py
```

## 开发调试（免重复打包）

开发阶段无需每次修改后重新打包 exe。项目已提供自动重启脚本：

Windows：

```bat
dev_run.bat
```

该脚本会：

- 使用 `.venv` 环境运行 `main.py`。
- 监听源码与配置变更（`.py/.qss/.json/.ini`）。
- 检测到改动后自动重启应用，便于快速查看更新效果。

## 首次启动与配置文件

首次运行会触发引导并生成运行配置。项目中有两套配置文件：

- `config.ini`：本地行为配置（监听目录、主题、缓冲时间、后缀白名单等）。
- `config.json`：运行时配置（LLM provider、api_key、model、base_url、启动选项等）。

另外：

- `config/llm_providers.json`：内置 Provider 列表。

## 关键配置项说明

`config.ini` 主要字段：

- `[monitor].watch_dirs`：监听目录列表（逗号分隔）。
- `[monitor].exclude_patterns`：排除规则（逗号分隔）。
- `[monitor].allowed_extensions`：允许处理的后缀集合。
- `[archive].target_dir`：归档目标根目录。
- `[ui].theme`：主题（`light`/`dark`）。
- `[behavior].buffer_interval_ms`：弹窗缓冲时间（毫秒）。

`config.json` 的 LLM 配置示例：

```json
{
  "llm": {
    "provider": "openai",
    "api_key": "YOUR_API_KEY",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini"
  }
}
```

## 打包

### Windows 一键打包

```bat
build_win.bat
```

该脚本会：

- 安装/校验打包依赖。
- 清理旧的 `dist`/`build`/`Autosorter.spec`。
- 校验并生成 `app.ico`（通过 `icon_gen.py`）。
- 用 PyInstaller 生成单文件 `Autosorter.exe`。

### 跨平台打包脚本

```bash
python build.py
```

可选参数：

```bash
python build.py --skip-install
python build.py --dry-run
```

## 测试

当前 `tests/` 下的测试文件以占位用例为主，尚未形成完整自动化回归覆盖。

如果你正在补充测试，推荐先安装 `pytest` 并运行：

```bash
pip install pytest
pytest -q
```

## 项目结构（简要）

```text
Autosorter/
├── main.py                    # 托盘应用入口
├── watcher.py                 # 文件监听、过滤、去重、缓冲
├── executor.py                # 移动/删除/撤销执行
├── database.py                # SQLite 习惯与历史数据
├── onboarding.py              # 首次启动引导
├── settings_dialog.py         # 设置窗口
├── history_dialog.py          # 历史窗口
├── app/
│   ├── llm/                   # LLM 路由与适配层
│   ├── domain/                # 领域模型与服务
│   ├── infra/                 # 基础设施（数据库/持久化/系统）
│   ├── ui/                    # 新 UI 组件与窗口
│   └── workflows/             # 业务流程编排
├── config/
│   ├── default.ini
│   ├── user.ini
│   └── llm_providers.json
└── tests/
```

## 常见问题

1. 启动后没有弹窗

- 检查 `config.ini` 的 `watch_dirs` 是否有效。
- 检查文件后缀是否在 `allowed_extensions` 白名单中。
- 检查是否命中排除规则（如 `.tmp`、`node_modules` 等）。

2. LLM 推荐未生效

- 检查 `config.json` 中 `api_key`、`base_url`、`model` 是否正确。
- 网络异常时会自动降级到本地推荐/兜底路径。

3. 打包后图标丢失

- 确认根目录存在合法的 `app.ico`。
- 优先使用 `build.py` 或 `build_win.bat` 进行标准打包流程。

## License

MIT
