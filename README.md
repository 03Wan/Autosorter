# 🚀 Autosorter: 低压半自动文件管家 

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.8+-green.svg)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-orange.svg)

**Autosorter** 是一款专为“随性整理风格”设计的低压后台助手。
它会在不打扰您的前提下监听常用目录，给出本地习惯推荐；当命中较弱时，可异步调用 LLM（OpenAI 兼容接口）回填更智能的建议路径。

---

## ✨ 核心特性

<<<<<<< HEAD
- **🛡️ 安全操作**：移动支持重名自动追加 `(1)` 防冲突；删除进入可撤销暂存区，支持应用内撤回。
- **📋 操作追溯**：记录移动/新建归类/删除/撤销，支持历史筛选、批量撤销与单条撤销。
- **🔍 深度搜捕**：不仅监控实时变动，还支持**一键扫描**监控目录或**自定义文件夹**，批量捕获散落的文档与图片。
- **✅ 扫描交互增强**：支持按大类勾选联动、整行点击勾选、全选/全不选。
- **🧠 双层智能推荐**：本地习惯优先，弱命中时异步请求 LLM，避免 UI 卡顿。
- **⚙️ 高度可调**：提供完整的可视化设置面板，自由增删监控目录、调整缓冲时间（默认更快弹出）、切换明暗主题。
=======
- **🛡️ 安全操作**：删除走 `send2trash` 回收站策略；移动支持重名自动追加 `(1)` 防冲突。
- **📋 操作追溯**：记录移动/新建归类/删除/撤销，支持历史查看与撤销。
- **🔍 深度搜捕**：不仅监控实时变动，还支持**一键扫描**监控目录或**自定义文件夹**，批量捕获散落的文档与图片。
- **🧠 双层智能推荐**：本地习惯优先，弱命中时异步请求 LLM，避免 UI 卡顿。
- **⚙️ 高度可调**：提供完整的可视化设置面板，自由增删监控目录、调整缓冲时间、切换明暗主题。
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
- **🚀 开机即用**：首次运行自动引导，支持配置 API Key、Provider 与监听目录。

---

## 🛠️ 快速开始

### 方案 A：开发者模式 (源码运行)

1. **环境准备**：
   ```bash
   git clone https://gitee.com/Upp365/Autosorter.git
   cd Autosorter
   python -m venv .venv
   source .venv/Scripts/activate  # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **启动引擎**：
   ```bash
   python main.py
   ```

### 方案 B：普通用户模式 (EXE 运行)

1. 从 `Releases` 下载最新的 `Autosorter.exe`。
2. 双击运行，跟随**首次启动引导**完成 API Key 与监听目录配置。
3. 引擎将自动缩入右下角托盘，静默执行任务。

---

## 🧭 配置说明

- `config.ini`：本地基础行为配置（主题、缓冲时间、监控目录等）。
- `config.json`：运行时配置（首次引导生成，含 LLM provider/api_key/model/base_url）。
- `config/llm_providers.json`：可选模型服务商清单（OpenAI/DeepSeek/智谱等）。

---

## 📂 项目结构

```text
Autosorter/
├── app/                # 新架构目录（LLM、UI 资源、领域层等）
├── config/             # 运行配置模板（含 llm_providers.json）
├── data/               # 本地数据目录
├── tests/              # 测试目录
├── main.py             # 引擎主入口 & 托盘逻辑
├── ui.py               # 核心 UI 组件（玻璃拟态弹窗）
├── watcher.py          # 实时监听 + 去重池 + 缓冲合并
├── executor.py         # 移动/删除/撤销执行层
├── database.py         # 本地 SQLite 习惯与历史
├── onboarding.py       # 首启引导（生成 config.json）
├── settings_dialog.py  # 设置面板（Provider/API Key）
├── history_dialog.py   # 历史面板
├── config.py           # config.ini 读写
├── build_win.bat       # 一键打包脚本
└── requirements.txt    # Python 依赖
```

---

## ⚖️ 开源协议

本项目基于 **MIT License** 开源。您可以自由地使用、修改和分发，但请保留原作者署名。

---

**由 Antigravity 强力驱动 | 让您的数字空间重新井然有序**
