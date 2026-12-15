# latex2aurora — LaTeX / Markdown 转 Word Aurora OLE 公式工具（含 MCP Server 与 AI Skill）

把 `.tex` / `.md` 转成 Word（`.docx`），并将数学公式替换成可在 Windows Word 中**双击用 Aurora 编辑**的 `Equation.Ribbit` OLE 对象，同时嵌入高精度 EMF 矢量预览；也支持输出 Word 原生 OMML 公式（`--formula-format omml`）。

转换过程**不启动 Microsoft Word，不启动 Aurora，不使用 COM，也不使用 GUI 自动化**。Aurora 仅在最终 Windows 用户双击公式继续编辑时才需要安装并注册 `Equation.Ribbit`。

**当前版本（v0.3.0）能力与验证状态：**

- 默认 `pdflatex` 引擎：完整加载 preamble、宏包与自定义宏（已通过 365 公式论文实测，365/365 成功、0 失败）
- 支持 `\bm`、`\be`、`\RR` 等自定义宏与宏包命令
- 支持 Word 原生 OMML 模式（`--formula-format omml`）
- 内置一键环境自检（`latex2aurora --doctor`）、宏包预检（`--check-packages`）、用户 `tex-packages/` 目录、可选 `tlmgr` 自动装包（`--install-missing-packages`）
- 内置 MCP Server（`latex2aurora-mcp`）：6 个 Tool + 2 个 Resource，并附带配套 AI Skill（`skills/latex2aurora/SKILL.md`）
- 测试套件：`41+` 单元测试与端到端测试

---

## 主链路

默认预览引擎为 **pdflatex**（TinyTeX / TeX Live / MiKTeX），用于完整还原文档 preamble、宏包和自定义宏：

```text
.tex / .md
   ↓
Pandoc
   ├─ 文档主体 → DOCX / OMML
   └─ Math AST → 原始 LaTeX
                    ↓
       ┌────────────┴────────────┐
       ▼                         ▼
 Aurora OLE Builder        pdflatex（默认）
       │                         ↓
       │                      PDF → pdfcrop → Inkscape
       │                         ↓
       │                        EMF（矢量预览 + 精确基线）
       └────────────┬────────────┘
                    ↓
             替换 Pandoc OMML
                    ↓
               final.docx
```

可选快速路径为 **MicroTeX**（仅限 Linux x86_64，无 TeX 依赖，速度快，但仅支持 LaTeX 子集）。

---

## 1. 快速安装

### 方式零：让 AI Agent 一句话自动安装（最省心）

如果你正在使用带终端权限的 AI Agent（如 **Claude Code**、**Antigravity**、**Cursor**、**Codex** 等），直接把下面这句话发给它即可自动完成克隆、安装、配置 MCP + Skill、环境体检与示例验证：

```text
请帮我安装并配置 https://github.com/DJKtrae/latex2aurora ：按仓库 README 的指引克隆到本地、安装 Python 包（含 MCP）与配套 Skill，接入 latex2aurora-mcp，运行 latex2aurora --doctor 检查并帮我补齐缺少的系统依赖，最后用 examples/demo.tex 试跑验证转换成功。
```

<details>
<summary>Agent 自动安装步骤（供 AI 执行）</summary>

1. 克隆仓库到本地目录（例如 `~/tools/latex2aurora` 或当前工作目录），检测当前操作系统（Linux / macOS / Windows）。
2. 运行本机安装脚本并自动装好配套 Skill：
   - Linux / macOS：`bash scripts/install-local.sh --install-skill`（若宿主为 Claude Code，可加 `--register-claude-mcp`）
   - Windows（PowerShell）：`powershell -ExecutionPolicy Bypass -File scripts\install-local.ps1 -InstallSkill`（若宿主为 Claude Code，可加 `-RegisterClaudeMcp`）
3. 为当前客户端配置本地 stdio MCP 服务（`command: "latex2aurora-mcp"`）。
4. 运行 `latex2aurora --doctor --json` 检查 `readiness.pdflatex` 与 `hints`：
   - 若存在缺失的系统依赖（Pandoc / TinyTeX / Inkscape / Windows Strawberry Perl），向用户确认后按 `hints` 补装并复查 `--doctor`。
5. 使用自带样例验收：
   - 运行 `latex2aurora examples/demo.tex -o demo.docx`
   - 核查 `demo.report.json` 中 `failed == 0`，再向用户汇报安装结果与后续使用方法。

</details>

---

### 方式一：本机手动安装（支持 Windows / macOS / Linux）

#### 1) 克隆仓库并运行一键安装脚本

- **Linux / macOS**：
  ```bash
  git clone https://github.com/DJKtrae/latex2aurora.git
  cd latex2aurora
  bash scripts/install-local.sh --install-skill
  ```
  > 仅安装 Python 包与自检可不加 `--install-skill`；若使用 Claude Code，还可加 `--register-claude-mcp` 自动注册 MCP。
- **Windows（PowerShell）**：
  ```powershell
  git clone https://github.com/DJKtrae/latex2aurora.git
  cd latex2aurora
  powershell -ExecutionPolicy Bypass -File scripts\install-local.ps1 -InstallSkill
  ```
  > Windows 可加 `-InstallWingetDeps` 参数通过 `winget` 自动安装 Pandoc、Inkscape 与 Strawberry Perl（仍需自行安装 TinyTeX 或 MiKTeX），加 `-RegisterClaudeMcp` 可自动注册 Claude Code MCP。

也可直接手动通过 `pip` 安装：

```bash
# 仅 CLI
pip install -e .

# CLI + MCP Server（推荐给 AI 客户端使用）
pip install -e '.[mcp]'

# 或直接从 GitHub 安装
pip install "git+https://github.com/DJKtrae/latex2aurora.git[mcp]"
```

#### 2) 安装系统依赖

默认 `pdflatex` 模式需要以下程序（工具会自动探测各平台常见默认安装目录，即使暂未加入 `PATH` 也可自动找到）：

- **Python** 3.11+
- **Pandoc**
- **TeX 发行版**（含 `pdflatex`、`pdfcrop`、`kpsewhich`、`tlmgr`）：推荐 TinyTeX 或 TeX Live（Windows 亦可用 MiKTeX）
- **Inkscape**（用于 PDF → EMF 矢量转换）

> 只需要 Word 原生 OMML（`--formula-format omml`）时，仅需 **Python 3.11+ 与 Pandoc**，无需安装 TeX 或 Inkscape。

各平台参考安装命令：

- **Ubuntu / Debian**
  ```bash
  sudo apt-get update
  sudo apt-get install -y pandoc inkscape python3 python3-pip
  # TeX 推荐安装 TinyTeX：
  curl -fsSL "https://yihui.org/tinytex/install-bin-unix.sh" | sh
  # 或安装 apt 包：sudo apt-get install -y texlive-latex-extra texlive-extra-utils
  ```
- **macOS**
  ```bash
  brew install pandoc inkscape
  curl -fsSL "https://yihui.org/tinytex/install-bin-unix.sh" | sh
  # 或：brew install --cask mactex-no-gui
  ```
- **Windows**
  ```powershell
  winget install JohnMacFarlane.Pandoc
  winget install Inkscape.Inkscape
  winget install StrawberryPerl.StrawberryPerl   # pdfcrop 依赖 Perl
  # 再安装 TinyTeX（或 MiKTeX）：
  iwr "https://yihui.org/tinytex/install-bin-windows.bat" -OutFile install-tinytex.bat
  .\install-tinytex.bat
  ```
  > 注意：仓库自带的 `vendor/microtex/` 为 Linux 二进制，Windows 请使用默认 `pdflatex` 或 `omml` 模式。

#### 3) 环境自检与快速验证

```bash
# 检查所有依赖是否就绪（缺失项会直接给出对应系统的安装命令）
latex2aurora --doctor

# 转换自带示例
latex2aurora examples/demo.tex -o demo.docx

# 如需运行测试套件
pip install -e '.[dev]'
pytest -q
```

---

### 方式二：Docker 一键部署（可选：零本机 TeX / Pandoc / Inkscape 环境）

镜像已内置 Python、Pandoc、TinyTeX、Inkscape、Xvfb 和项目本身。

> Ubuntu 24.04 如尚未安装 Docker，可执行 `sudo bash scripts/install-docker.sh`，然后重新登录或运行 `newgrp docker`。

#### 启动 HTTP MCP 服务（默认 TinyTeX 镜像）

```bash
mkdir -p workspace
# Linux 宿主机需确保容器内 app 用户 (UID 1000) 对挂载目录有写权限：
sudo chown -R 1000:1000 workspace

docker compose up -d --build
```

启动后 MCP 服务监听在 `http://127.0.0.1:8000/mcp`，工作目录挂载在 `./workspace`（容器内对应 `/data`）。

#### 一次性 CLI 转换

将需要转换的 `paper.tex` 放入 `./workspace/` 后运行：

```bash
docker run --rm -v "$PWD/workspace:/data" latex2aurora:0.3.0-tinytex \
  latex2aurora /data/paper.tex -o /data/paper.docx
```

---

### 方式三：MicroTeX 快速模式（仅 Linux，无 TeX 依赖）

仓库 `vendor/microtex/` 中附带了 Linux x86_64 预编译的 `LaTeX` 与 `microtex_metrics` 二进制：

```bash
latex2aurora examples/demo.tex -o demo.docx \
  --preview-engine microtex \
  --microtex vendor/microtex/LaTeX \
  --microtex-metrics vendor/microtex/microtex_metrics
```

注意：MicroTeX 不加载 `.sty` 宏包与自定义 preamble，仅适合简单公式或无 TeX 环境快速预览。

---

## 2. CLI 使用指南

### 常用命令

```bash
# 检查本地工具链依赖
latex2aurora --doctor
latex2aurora --doctor --json

# 默认 pdflatex 模式（推荐）
latex2aurora paper.tex -o paper.docx

# 指定 Word 样式模板 + 预览缓存目录（二次转换显著加速）
latex2aurora paper.tex -o paper.docx \
  --reference-doc reference.docx \
  --cache-dir .cache/formulas

# 追加自定义宏文件
latex2aurora paper.tex -o paper.docx --macro-file macros.tex

# 转换前仅预检 preamble 宏包，不执行转换
latex2aurora paper.tex --check-packages

# 自动安装缺失的 CTAN 宏包（仅 TinyTeX / TeX Live 的 tlmgr 有效）
latex2aurora paper.tex -o paper.docx --install-missing-packages

# 输出 Word 原生可编辑公式（OMML，不生成 Aurora OLE）
latex2aurora paper.tex -o paper.docx --formula-format omml
```

### 预览引擎对比

| 特性 | `pdflatex`（默认） | `microtex`（可选，仅 Linux） |
|---|---|---|
| LaTeX 覆盖 | 完整 LaTeX，加载 preamble、宏包、自定义宏 | 子集，不加载 `.sty` |
| `\bm` / 自定义宏 | 原生支持 | 兼容层处理 `\bm`；其他宏可能红色报错 |
| 速度 | 较慢（每个公式编译一次，可用 `--cache-dir` 缓存） | 极快 |
| 依赖 | TinyTeX / TeX Live / MiKTeX + Inkscape | 内置 MicroTeX + Inkscape 回退 |
| 适用场景 | 正式论文、复杂宏、投稿文档 | 简单公式、无 TeX 环境、快速预览 |

### 自定义宏与 Preamble 处理

- `.tex` 的 preamble 会被浅提取：保留 `\usepackage`、`\newcommand`、`\def` 等，去掉 `\documentclass`，并剔除 `\biboptions`、`\journal`、`\bibliographystyle` 等预览环境不存在的期刊命令。
- `--macro-file macros.tex` 会**追加**到文档 preamble 之后（不覆盖原有 preamble），同时作用于 pdflatex 预览与 Aurora OLE 的 PID 107 preamble：
  ```latex
  % macros.tex
  \newcommand{\mysym}{\star}
  \newcommand{\RR}{\mathbb{R}}
  \def\A{\textbf{\textit{A}}}
  ```
- `--preamble-file custom.tex` 会**整体替换**原有 preamble。
- MicroTeX 模式不加载宏文件，复杂宏请使用 `pdflatex` 模式。

### 宏包预检与用户包目录

转换前会检查 preamble 中的 `\usepackage` / `\RequirePackage`，并分类为：

- `installed`：本机 TeX 环境已找到
- `auto_installable`：`tlmgr` 仓库中存在，可通过 `--install-missing-packages` 自动安装
- `manual`：仓库中未找到，需要用户手动提供 `.sty` / `.cls`

将私有 `.sty` / `.cls` 放入文档同目录的 `tex-packages/`（或通过 `--tex-package-dir DIR` 指定），程序会通过 `TEXINPUTS` 自动注入 `pdflatex`，无需手动 `mktexlsr`。配合 `--strict-packages` 可在存在 `manual` 缺失包时中止转换。

> 安全提示：`.sty` / `.cls` 是会被 TeX 执行的代码，请仅放入或上传可信文件。

### 精确行内基线与字号继承

- **行内基线**：`pdflatex` 模式在同一次 TeX 编译中测量公式 box 的 `width` / `height` / `depth`，并将 `depth` 写入 Word 行内偏移 `w:position = -round(depth_pt * 2)`；MicroTeX 模式优先调用 `microtex_metrics` 获取精确深度，缺失时回退到 `font_size_pt * 0.20` 并在报告中如实标记 `baseline_source = ratio-fallback`。
- **字号继承**：程序自动读取 Pandoc 生成的 DOCX 中公式所在位置的 Word 有效字号（如 `10.5 pt`、`12 pt`、`14 pt`），同步写入 Aurora OLE 的 PID 103 与预览渲染器；视觉大小略有偏差时可通过 `--visual-scale 0.98` 全局微调。

### 常用 CLI 参数速查

| 选项 | 作用 |
|---|---|
| `--doctor` / `--json` | 检查本地工具链依赖并输出报告（可选 JSON） |
| `--preview-engine pdflatex\|microtex` | 公式预览渲染引擎（默认 `pdflatex`） |
| `--formula-format aurora\|omml` | 输出 Aurora OLE 对象（默认）或 Word 原生 OMML |
| `--reference-doc` | 指定 Word 样式参考模板 |
| `--preamble-file` | 整体替换 preamble |
| `--macro-file` | 追加自定义宏文件 |
| `--tex-package-dir` | 用户 `.sty`/`.cls` 目录（注入 `TEXINPUTS`） |
| `--check-packages` | 仅检查 preamble 宏包状态并退出 |
| `--strict-packages` | 存在无法自动安装的缺失包时中止转换 |
| `--install-missing-packages` | 缺包时调用 `tlmgr install` 自动安装并重试 |
| `--pdflatex` / `--pdfcrop` / `--tlmgr` / `--pandoc` / `--inkscape` | 指定对应外部程序路径 |
| `--microtex` / `--microtex-cwd` / `--microtex-metrics` | 指定 MicroTeX 可执行文件与指标工具路径 |
| `--preview-renderer` / `--inkscape-fallback` | MicroTeX 模式的 EMF 后端选项 |
| `--cache-dir` | 公式预览磁盘缓存目录 |
| `--visual-scale` | 公式预览全局视觉缩放系数（默认 `1.0`） |
| `--fallback-font-size` | 解析不到 Word 字号时的回退字号（默认 `12.0` pt） |
| `--fallback-depth-ratio` | 无精确基线时的深度比例（默认 `0.20`） |
| `--report` | 指定转换报告 JSON 输出路径（默认 `<output>.report.json`） |

---

## 3. MCP Server 与配套 AI Skill（供 AI 调用）

安装 `.[mcp]` 后提供 `latex2aurora-mcp` 命令行入口，支持 `stdio`（本地客户端）和 `streamable-http` / `sse`（Docker 或远程服务端）。

### 方式 A：本地 stdio 接入（推荐搭配本机安装）

Claude Code 一键添加：

```bash
claude mcp add latex2aurora -- latex2aurora-mcp
```

或在通用 `.mcp.json` 中配置：

```json
{
  "mcpServers": {
    "latex2aurora": {
      "command": "latex2aurora-mcp"
    }
  }
}
```

### 方式 B：Docker HTTP MCP 接入

启动 `docker compose up -d --build` 后，MCP endpoint 为 `http://127.0.0.1:8000/mcp`。

Claude Code 接入：

```bash
claude mcp add --transport http latex2aurora http://127.0.0.1:8000/mcp
```

或 `.mcp.json`：

```json
{
  "mcpServers": {
    "latex2aurora": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

> 安全提示：`docker-compose.yml` 默认仅绑定 `127.0.0.1`。从其他机器访问时请通过 SSH 隧道（`ssh -L 8000:127.0.0.1:8000 user@your-server`）或带鉴权的反向代理/VPN，**不要直接把未鉴权的 MCP 端口暴露到公网**。

### 安装配套 AI Skill（`skills/latex2aurora/SKILL.md`）

配套 Skill 规范了 AI 调用流程：环境检查 → 宏包预检与宏文件兜底 → 转换 → 核查 `inspect_docx` 与失败公式自动修复。

- **Linux / macOS（符号链接，随仓库更新）**：
  ```bash
  # Antigravity / Codex / 通用 Agent Skills
  mkdir -p ~/.agents/skills
  ln -sfn "$PWD/skills/latex2aurora" ~/.agents/skills/latex2aurora

  # Claude Code
  mkdir -p ~/.claude/skills
  ln -sfn "$PWD/skills/latex2aurora" ~/.claude/skills/latex2aurora
  ```
- **Windows（PowerShell 复制到用户目录）**：
  ```powershell
  New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
  Copy-Item -Recurse -Force skills\latex2aurora "$HOME\.agents\skills\latex2aurora"

  New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
  Copy-Item -Recurse -Force skills\latex2aurora "$HOME\.claude\skills\latex2aurora"
  ```

### 暴露的 Tools 与 Resources

| Tool | 作用 |
|---|---|
| `check_environment` | 检查 `pandoc` / `pdflatex` / `pdfcrop` / `tlmgr` / `inkscape` / `perl` / `LaTeX` 可用性、模式就绪度与安装提示 |
| `convert_document` | 转换 `.tex`/`.md` 为 DOCX；支持 Aurora OLE / OMML、宏文件、用户包目录、自动装包 |
| `check_packages` | 预检 preamble 宏包：`installed` / `auto_installable` / `manual` |
| `install_tex_package` | 通过 base64 上传 `.sty`/`.cls`/字体文件到用户 TeX 包目录 |
| `inspect_docx` | 检查生成 DOCX 的 OLE / EMF / OMML 数量与报告摘要 |
| `inspect_aurora_ole` | 读取指定 DOCX 或 `.bin` 内 Aurora OLE 的 CLSID、FMTID、公式、preamble、字号 |

Resources：

- `latex2aurora://readme`：项目 README 文档
- `latex2aurora://config-schema`：`ConversionConfig` 字段与默认值 JSON

`convert_document` 示例参数：

```json
{
  "input_path": "paper.tex",
  "output_path": "paper.docx",
  "preview_engine": "pdflatex",
  "formula_format": "aurora",
  "macro_file": "macros.tex",
  "install_missing_packages": false
}
```

### MCP 环境变量

| 变量 | 本地默认 | Docker 镜像内默认 | 作用 |
|---|---|---|---|
| `LATEX2AURORA_MCP_TRANSPORT` | `stdio` | `streamable-http` | `stdio` / `sse` / `streamable-http` |
| `LATEX2AURORA_MCP_HOST` | `127.0.0.1` | `0.0.0.0` | HTTP 监听地址 |
| `LATEX2AURORA_MCP_PORT` | `8000` | `8000` | HTTP 端口 |
| `LATEX2AURORA_MCP_ALLOWED_ROOTS` | 空（不限） | `/data` | 允许读写的目录白名单（以系统路径分隔符拼接） |
| `LATEX2AURORA_TEX_PACKAGE_DIR` | `./tex-packages` | `/data/tex-packages` | 用户 `.sty`/`.cls` 存放目录 |
| `LATEX2AURORA_MCP_ALLOW_PACKAGE_INSTALL` | `1` | TinyTeX `1` / Full `0` | 是否允许通过 MCP 触发 `tlmgr` 装包 |

---

## 4. Docker 镜像变体与源码开发

### 镜像变体选择

| 变体 | 命令 | 特点 |
|---|---|---|
| TinyTeX（默认） | `docker compose up -d --build` | `Dockerfile.tinytex`，预装常用宏包并保留 `tlmgr` 与内置 `slashbox.sty` |
| TinyTeX slim | `docker compose -f docker-compose.yml -f docker-compose.slim.yml up -d --build` | 体积最小，不预装额外 TeX 宏包；配合持久化卷按需自动 `tlmgr install` |
| 完整 TeX Live | `docker compose -f docker-compose.yml -f docker-compose.full.yml up -d --build` | `Dockerfile`，包含完整 TeX Live（含 `dsfont` 等额外字体，约 3 GB） |

### 在容器内实时调试源码

`docker-compose.dev.yml` 将宿主机仓库挂载到容器 `/app` 并设置 `PYTHONPATH=/app/src`，可在本地无需完整安装 TeX 环境的情况下修改源码并测试：

```bash
# 方式一：VS Code 安装 Dev Containers 扩展后，执行 "Dev Containers: Reopen in Container"
# 方式二：手动启动开发容器（MCP 监听 127.0.0.1:8001）
docker compose -f docker-compose.dev.yml up -d
docker compose -f docker-compose.dev.yml watch
```

---

## 5. 公式格式与工作原理

### Aurora OLE 显示与编辑分离

最终 DOCX 中每个公式由两部分组成：

- `word/embeddings/auroraOleXXXX.bin`：Aurora OLE 对象（原始 LaTeX + preamble + 字号）
- `word/media/aurora_formula_XXXX.emf`：Word 页面展示用的矢量 EMF 预览图

因此打开 Word 不需要调用 Aurora，页面直接显示高精度矢量预览；仅在 Windows Word 中双击公式时，才由系统把 OLE 对象交给本机已安装的 Aurora 编辑。

每条公式的转换结果与回退原因都会记录在 `<output>.report.json` 中（单个公式渲染失败不会中断整篇文档，失败公式会保留为 Word OMML）。

### 其他格式支持情况

- **Word 原生 OMML**：使用 `--formula-format omml`（跳过 Aurora patcher，直接保留 Pandoc 生成的 OMML）。优点是不依赖 Aurora；缺点是 Pandoc/texmath 对复杂宏支持有限。
- **MathType**：暂不支持直接生成 MathType OLE，可先输出 OMML 再在 Word 中使用 MathType 的 Convert Equations 批量转换。

---

## 6. 项目结构

```text
.
├─ src/latex2aurora/        # Pandoc / DOCX patch / Aurora OLE / pdflatex / MicroTeX / doctor / MCP
├─ skills/latex2aurora/     # 配套 AI Skill（SKILL.md）
├─ tests/                   # 单元测试 + 端到端测试
├─ tools/                   # microtex_metrics 辅助程序源码与构建说明
├─ vendor/microtex/         # 可选 Linux x86_64 MicroTeX runtime（LaTeX + metrics + res）
├─ vendor/tex/              # vendored TeX 样式（如 slashbox.sty）
├─ examples/                # demo.tex / demo.md
├─ docs/                    # 计划与设计文档
├─ scripts/                 # install-local.sh / install-local.ps1 / install-docker.sh
├─ .devcontainer/           # VS Code Dev Container 配置
├─ Dockerfile               # 完整 TeX Live 镜像
├─ Dockerfile.tinytex       # TinyTeX 小体积镜像（compose 默认）
├─ docker-compose.yml       # HTTP MCP 服务（默认 TinyTeX）
├─ docker-compose.full.yml  # 切换到完整 TeX Live
├─ docker-compose.slim.yml  # 最小 TinyTeX + 运行时自动装包
├─ docker-compose.dev.yml   # 源码热同步开发容器
├─ pyproject.toml
└─ README.md
```

---

## 7. 已知边界与许可证提醒

- 当前 patcher 只处理 `word/document.xml` 主文档正文；脚注、尾注、页眉页脚中的公式尚未覆盖。
- 极长公式仍受 Aurora OLE 的 CFB 写入器容量限制。
- 整篇文档的解析上限取决于 Pandoc 的 LaTeX Reader；复杂文档类或自定义环境可能需要在 Pandoc 侧微调。
- Aurora 双击编辑需要目标 Windows 机器已安装并注册 `Equation.Ribbit`。
- **许可证提醒**：MicroTeX 主代码采用 MIT License，但 `vendor/microtex/res/` 中的字体和 XML 资源以及 `vendor/tex/slashbox.sty` 各自带有原始许可证。若计划将它们打包进商业闭源发行版，请逐项核对对应资源许可证。
