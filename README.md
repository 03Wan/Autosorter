# Autosorter

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.8%2B-green.svg)
![UI](https://img.shields.io/badge/UI-PyQt6-orange.svg)

Autosorter 是一款桌面文件整理助手，核心目标是让「新文件到达」这件事变得可感知、可决策、可回滚。它通过目录监听、规则归类、可选 LLM 推荐和历史撤销机制，帮助你在不中断主工作流的前提下保持文件系统整洁。

当前版本：`v1.4.0`（见 `main.py` 中 `APP_VERSION`）

## 功能概览（完整）

1. 实时监听与即时弹窗
- 支持多目录后台监听。
- 通过缓冲合并机制降低高频事件造成的弹窗打扰。
- 新文件弹窗支持：一键按推荐归类、手动选择目录、一键删除（进回收站）、暂不处理。
- 支持弹窗自动关闭时长配置。

2. 智能推荐（规则 + 习惯 + 可选 LLM）
- 本地规则可按扩展名推荐目标目录。
- 结合历史操作习惯增强推荐稳定性。
- 可选接入 LLM，异步返回推荐目录并回填到弹窗。
- 支持多服务商配置（通过 `config/llm_providers.json`）。

3. 批量扫描与分发
- 支持“扫描默认监听目录”。
- 支持“扫描指定文件夹”。
- 扫描结果可在工作台中集中批量处理。
- 支持按推荐结果进行批量分发。

4. 删除与撤销安全
- 删除进入系统回收站，不执行直接物理删除。
- 支持成功提示弹窗中的快捷撤销。
- 支持从历史记录中单条撤销或按筛选结果批量撤销。
- 对回收站恢复提供兜底恢复逻辑，提升异常场景可恢复性。

5. 历史追踪与可审计
- 持久记录 `move`、`new`、`delete`、`undo`、`rename` 等操作。
- 历史面板支持筛选与检索。
- 可用于回溯整理行为和问题排查。

6. 工作台与多标签交互
- 提供统一工作台，内置扫描、历史、设置页。
- 标签页支持关闭、切换。
- 支持将标签拖出为独立窗口，再回附到工作台。

7. 系统托盘与后台运行
- 常驻系统托盘，支持单击/双击快速唤起工作台。
- 托盘菜单提供：打开工作台、立即扫描、扫描指定目录、退出等操作。
- 支持“勿扰模式（暂停弹窗）”和“监听开关（运行中/已暂停）”。

8. 首次启动引导
- 首次运行自动进入引导流程。
- 可在引导中配置监听目录、LLM 提供商和 API Key。
- 引导结果写入运行时配置，后续可在设置中继续调整。

9. 主题与设置热更新
- 支持 `light`、`dark`、`system` 三种主题模式。
- 托盘菜单、工作台、历史与设置面板统一跟随主题刷新。
- 设置保存后可热更新监听目录、缓冲时间、后缀白名单、排除规则等。

10. Windows 集成能力
- 支持开机自动后台启动（注册表 Run 项）。
- 支持一键创建桌面快捷方式。
- 打包版支持单实例运行，重复启动会唤起已运行实例工作台。

11. 打包与运行时一致性
- 提供一键打包脚本与通用打包脚本。
- 打包后运行配置优先使用可执行文件同目录，便于携带部署。
- 支持安装目标路径记录与后续自更新式覆盖启动。

## 技术栈

- Python
- PyQt6
- watchdog
- send2trash
- PyInstaller

## 运行环境

- Python 3.8+
- Windows / Linux / macOS（当前以 Windows 体验为主）

## 快速开始

1. 进入项目目录

```bash
cd Autosorter-masterv1.1.0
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

5. 启动应用

```bash
python main.py
```

## 配置文件说明

- `config/default.ini`：默认配置模板
- `config/user.ini`：用户本地配置
- `config/llm_providers.json`：LLM 服务商模板

常用配置项（`config/default.ini` / `config/user.ini`）：

- `[monitor].watch_dirs`：监听目录列表
- `[monitor].allowed_extensions`：允许处理的文件后缀
- `[monitor].exclude_patterns`：排除规则
- `[archive].target_dir`：默认归档目录
- `[ui].theme`：`light` / `dark` / `system`
- `[behavior].buffer_interval_ms`：事件缓冲时间（毫秒）
- `[behavior].toast_auto_close_seconds`：弹窗自动关闭时间（1-60 秒）

## LLM 推荐（可选）

如果你希望在弹窗中启用智能推荐：

1. 在配置中启用 LLM 相关选项。
2. 正确填写服务商参数（API Key、Base URL、Model）。
3. 确保网络连通。

相关代码位于：

- `app/llm/llm_router.py`
- `app/llm/adapters/`
- `app/llm/prompts/`

## 打包发布

Windows 一键脚本：

```bat
build_win.bat
```

通用打包脚本：

```bash
python build.py
```

可选参数：

```bash
python build.py --skip-install
python build.py --dry-run
```

默认产物：

- `dist/Autosorter.exe`

说明：

- 打包脚本会校验根目录 `app.ico`。
- 打包运行时配置优先使用可执行文件同目录（便于携带和迁移）。

## 测试

```bash
pytest -q
```

主要测试覆盖：

- `tests/test_history_undo.py`
- `tests/test_recycle_bin.py`
- `tests/test_llm_intent_inference.py`
- `tests/test_frameless_window.py`

## 项目结构（简要）

```text
Autosorter-masterv1.1.0/
├── main.py
├── config.py
├── watcher.py
├── executor.py
├── database.py
├── ui.py
├── app/
│   ├── core/
│   ├── domain/
│   ├── infra/
│   ├── llm/
│   ├── ui/
│   └── workflows/
├── config/
├── scripts/
└── tests/
```

## 常见问题

1. 监听后没有弹出建议
- 检查监听目录是否存在且可访问。
- 检查 `allowed_extensions` 是否包含目标文件后缀。
- 检查 `exclude_patterns` 是否误匹配。

2. LLM 推荐无返回或超时
- 检查 API Key / Base URL / Model。
- 检查网络和服务商可用性。

3. 打包版与源码版行为差异
- 打包版读取的是可执行文件同目录下的运行配置。
- 请确认该目录下 `config.json` 与初始化标记是否符合预期。

## 许可证

MIT License
