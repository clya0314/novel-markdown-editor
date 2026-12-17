<p align="center">
  <img src="assets/pine-icon-macos.png" width="112" alt="松页 Pine Logo" />
</p>

# 松页 Pine · 极简 Markdown 编辑器 (Novel Markdown Editor)

一个**纯本地、零冗余、豆绿护眼**的轻量 Markdown 多文档编辑器。专为需要同时管理几十上百个 `.md` 文档、讨厌复杂配置、只想专注阅读与写作的人打造。

A **local-first, distraction-free, eye-care green** Markdown editor built for managing dozens of `.md` files effortlessly—no bloat, no cloud lock-in, no steep learning curve.

## 核心特性 / Features

- **无痕沉浸界面（macOS Dock 式交互）**：默认 100% 满屏纯正文、零常驻按钮；鼠标滑至**左侧边缘**浮出毛玻璃目录（支持筛选与右边框拖宽），滑至**顶部边缘**浮出无边框图标工具栏，移开自动收起。
- **跟随系统外观**：通过原生 `prefers-color-scheme` 与 macOS 动态窗口色自动同步系统浅色/深色（含日落日出自动切换）——浅色为柔和**豆绿护眼**，深色为**夜间深色 + 柔松绿强调色**，无需手动定时或切换。
- **所见即所得排版**：自动隐藏 `#` / `##` / `###` 等标题符号，标题层次分明；Markdown 表格（`| a | b |`）直接渲染为带边框的表格并可在格内编辑，保存时原样写回；支持 `# ` 实时转标题、字号 **`10–30px`** 与行距精细调节、字数与行数实时统计、停顿 0.5 秒自动保存、`Cmd+Z` / `Ctrl+Z` 撤销重做。
- **外部修改同步与冲突保护**：自动感知外部编辑器（如 AI 工具）对当前文档的改动；若发生并发冲突会暂停自动保存并提示选择版本，同时自动将双方内容备份到历史快照。
- **批量清理与查找替换**：支持**一键去多余空行**、清除行尾空格、跨文件批量查找替换（支持正则，**先预览改动再执行**）。
- **轻量历史快照（零发热）**：纯文本增量快照，有改动时每 3 分钟自动备份、批量操作前自动备份，随时预览并一键回退。
- **双击即开**：macOS 设为 `.md` 默认打开方式后，双击任意 `.md` 文件即可自动加载所在目录并定位到该文档；窗口透明标题栏与正文底色融合。

## 下载安装 / Download

前往 [Releases](https://github.com/clya0314/novel-markdown-editor/releases) 下载对应系统的安装包：
- **macOS**：下载 `NovelMarkdownEditor-macOS.zip`，解压后把 `松页.app` 拖入「应用程序」（首次打开若提示未公证，右键点「打开」即可）。
- **Windows**：下载 `NovelMarkdownEditor-Windows.exe`，双击直接运行。

## 本地源码运行 / Run from Source

```bash
python3 server.py
```
