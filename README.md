# Autosorter v1.3.0

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.8%2B-green.svg)
![UI](https://img.shields.io/badge/UI-PyQt6-orange.svg)

Autosorter 是一个基于 PyQt6 的桌面文件整理助手，支持实时监听、扫描整理、历史回滚和主题切换。

## v1.3.0 更新清单

-工作台标签栏 UI 与布局优化。
- 工作台入口行为拆分：
	- 右键“打开工作台”默认打开扫描、历史、设置三个标签。
	- 右键“工作台：扫描 / 历史记录 / 设置”仅打开对应单标签。
- 全部界面的最小化、最大化、关闭按钮补齐提示标签。
- 单独弹出的设置、扫描、历史窗口补齐最大化按钮能力。
- 扫描支持可执行文件类型：exe、msi、bat、cmd、com、scr、ps1、vbs、jar。
- 双击快捷方式触发二次启动时，不再弹“已在运行”提示框，仅唤起已运行实例。
- 扫描批量自动分发改为“按扩展名自动归类”。
- 扫描结果分组改为按扩展名大类展示（含“无后缀”）。
- 大类内文件排序增强：
	- 英文按首字母排序。
	- 中文按拼音首字母排序（无第三方依赖）。
- 扫描页新增“大类筛选”下拉框，并与文件名搜索联动过滤。
- 删除到回收站后的历史撤销流程修复：删除记录可进入撤销流程，回收站恢复逻辑增强。

## 核心功能

- 实时监听目录变化，支持缓冲合并，减少高频弹窗。
- 本地规则优先的文件整理建议，必要时可接入 LLM 补充判断。
- 扫描页支持批量勾选、按扩展名大类筛选、关键词检索。
- 一键删除至回收站，并支持撤销恢复。
- 历史记录可追溯移动、删除、撤销等操作。
- 引导页初始化配置，支持托盘常驻与工作台多标签操作。

## 环境要求

- Python 3.8+
- Windows / Linux / macOS（当前主要优化 Windows 体验）

## 快速开始

1. 克隆项目并进入目录

```bash
git clone <your-repo-url>
cd Autosorter
```

2. 创建虚拟环境

```bash
python -m venv .venv
```

3. 激活虚拟环境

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

4. 安装依赖

```bash
pip install -r requirements.txt
```

5. 运行应用

```bash
python main.py
```

## 配置说明

项目包含两类主要配置：

- config.ini：监听目录、后缀白名单、UI 主题、行为参数。
- config.json：LLM provider、API key、base URL、模型、启动偏好。

常用配置项：

- [monitor].watch_dirs：监听目录（逗号分隔）
- [monitor].allowed_extensions：允许处理后缀
- [monitor].exclude_patterns：排除规则
- [archive].target_dir：归档目标目录
- [ui].theme：light / dark
- [behavior].buffer_interval_ms：缓冲时间（毫秒）

## 打包为可执行文件

### Windows 一键打包

```bat
build_win.bat
```

该脚本会安装依赖、清理旧产物并生成单文件 Autosorter.exe。

### 跨平台打包脚本

```bash
python build.py
```

可选参数：

```bash
python build.py --skip-install
python build.py --dry-run
```

打包完成后，Windows 下会在项目根目录得到 Autosorter.exe。

## 测试

```bash
pytest -q
```

当前测试仍在持续补充中，建议对关键流程（扫描、移动、删除、撤销、主题切换）进行手动回归。

## 项目结构（简要）

```text
Autosorter/
├── main.py
├── ui.py
├── watcher.py
├── executor.py
├── database.py
├── settings_dialog.py
├── history_dialog.py
├── onboarding.py
├── app/
│   ├── core/
│   ├── domain/
│   ├── infra/
│   ├── llm/
│   ├── ui/
│   └── workflows/
├── config/
├── data/
└── tests/
```

## 常见问题

1. 启动后无整理提示

- 检查 config.ini 中 watch_dirs 是否有效。
- 检查 allowed_extensions 是否包含目标文件后缀。
- 检查 exclude_patterns 是否误排除目标目录。

2. LLM 推荐未触发

- 检查 config.json 的 provider、api_key、base_url、model。
- 网络异常时会自动回退到本地推荐策略。

3. 打包后图标异常

- 确认根目录存在有效 app.ico。
- 优先使用 build.py 或 build_win.bat 进行标准构建。

## License

MIT
