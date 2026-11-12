# latex2aurora v0.2 — Pandoc + MicroTeX + Native EMF + Aurora OLE

这是 `latex2aurora` 的**唯一主链路**，旧 v0.1（pdflatex + pdfcrop + Inkscape）已隔离到 `_backup_2026-11-12/legacy_v0.1/`，不再参与构建与运行。

**当前验证状态**：用 365 个公式的完整 EJOR-25 论文做端到端压力测试，365/365 成功，365 个全部由 Native EMF 渲染，0 回退、0 失败，行内基线指标全部来自 MicroTeX 精确测量。

主链路：

```text
.tex / .md
   ↓
Pandoc
   ├─ 文档主体 → DOCX / OMML
   └─ Math AST → 原始 LaTeX
                    ↓
             ┌──────┴────────┐
             │               │
             ▼               ▼
      Aurora OLE Builder   MicroTeX
             │               ↓
             │              SVG
             │               ↓
             │        Native SVG→EMF
             │               │
             │        失败时回退 Inkscape
             │               ↓
             │              EMF
             └──────┬────────┘
                    ↓
             替换 Pandoc OMML
                    ↓
               final.docx
```

转换过程**不启动 Microsoft Word，不启动 Aurora，不使用 COM，也不使用 GUI 自动化**。

## 1. 运行依赖

### 必需

- Python 3.11+
- Pandoc
- 仓库内置的 MicroTeX Linux headless runtime（`vendor/microtex/`）
- Inkscape（仅 Native EMF 失败时的回退，正常转换不需要）

### 不再需要

- TeX Live
- `pdflatex`
- `pdfcrop`
- Microsoft Word（转换端）
- Aurora（转换端）
- `pywin32`
- `pywinauto`

Aurora 只在最终 Windows 用户**双击公式继续编辑**时需要安装并注册 `Equation.Ribbit`。

## 2. MicroTeX

MicroTeX 官方 Linux headless CLI 支持：

```bash
./LaTeX -headless \
  '-input=\frac{a+b}{c}' \
  -output=formula.svg \
  -textsize=12 \
  -padding=0
```

`-textsize` 单位是 pt，所以程序可以直接把 Pandoc DOCX 中解析到的 Word 字号传给 MicroTeX。

本项目已把可用的 MicroTeX runtime 内置在：

```text
vendor/microtex/
├─ LaTeX                 # headless 渲染器
├─ microtex_metrics       # 精确基线指标，可选但推荐
└─ res/                   # 字体与资源
```

`latex2aurora` 默认把 MicroTeX 可执行文件所在目录作为工作目录，因此 `vendor/microtex/res/` 会被自动找到。若要使用自己编译的 MicroTeX，用 `--microtex` 与 `--microtex-cwd` 覆盖即可。

预览默认使用内置 Native EMF 后端，不调用 Inkscape；Native 无法转换某个 SVG 时自动回退到 Inkscape。

## 3. 精确行内基线

MicroTeX 的 `TeXRender` API 本身提供：

```text
getWidth()
getHeight()
getDepth()
getBaseline()
```

但官方 headless CLI 不直接输出这些指标。

因此本项目提供：

```text
tools/microtex_metrics.cpp
```

把它链接到 MicroTeX 的 `LaTeX` target 后，会输出 JSON，例如：

```json
{
  "width_pt": 42,
  "height_pt": 14,
  "depth_pt": 3,
  "baseline_pt": 11
}
```

程序随后使用：

```text
Word w:position = -round(depth_pt × 2)
```

进行行内公式基线校正。

如果没有安装 `microtex_metrics`，转换仍然可运行，第一版使用：

```text
depth_pt = font_size_pt × 0.20
```

作为明确的回退值；报告中的 `baseline_source` 会标记为 `ratio-fallback`，不会伪装成精确指标。

详见：

```text
tools/MICROTEX_METRICS_BUILD.md
```

## 4. 安装 Python 包

```bash
pip install -e .
```

测试：

```bash
pytest -q
```

快速验证（仓库自带示例）：

```bash
latex2aurora examples/demo.tex \
  -o /tmp/demo.docx \
  --microtex vendor/microtex/LaTeX \
  --microtex-metrics vendor/microtex/microtex_metrics
```

## 5. 转换 Markdown

```bash
latex2aurora paper.md \
  -o paper.docx \
  --microtex vendor/microtex/LaTeX
```

显式选择预览后端：

```bash
latex2aurora paper.md \
  --microtex vendor/microtex/LaTeX \
  --preview-renderer native \
  --external-tex off
```

`--preview-renderer` 支持 `native`、`native_emf` 和 `inkscape`。`--external-tex` 当前只允许保持为 `off`；外部 TeX 环境检测与路由不在本版本调用链中。

## 6. 转换 TeX

```bash
latex2aurora paper.tex \
  -o paper.docx \
  --microtex vendor/microtex/LaTeX
```

## 7. 推荐正式命令

```bash
latex2aurora paper.tex \
  -o paper.docx \
  --microtex vendor/microtex/LaTeX \
  --microtex-metrics vendor/microtex/microtex_metrics \
  --reference-doc reference.docx \
  --cache-dir .cache/formulas
```

## 8. 字号处理

字号不是写死的。

程序先读取 Pandoc DOCX 中公式位置对应的有效 Word 字号：

```text
Word 10.5 pt → MicroTeX 10.5 pt
Word 12 pt   → MicroTeX 12 pt
Word 14 pt   → MicroTeX 14 pt
```

同一个值也写入 Aurora OLE 的字号属性。

如 MicroTeX 数学字体与 Word 正文字体在视觉上略有差异，可用：

```bash
--visual-scale 0.98
```

做全局微调，而不改变正文样式。

## 9. 公式显示与编辑分离

最终 Word 中每个公式仍然由两个部分组成：

```text
word/embeddings/auroraOleXXXX.bin
    → Aurora 可编辑内容

word/media/aurora_formula_XXXX.emf
    → Word 页面矢量预览
```

所以：

- 打开 Word 不需要实时调用 Aurora；
- 页面显示依赖 EMF；
- 双击公式时 Windows 才把 OLE 交给 Aurora。

每条公式的报告会记录 `formula_engine`、`preview_renderer`、`preview_fallback` 和回退原因；报告根节点的 `preview_summary` 汇总 Native、Inkscape fallback 和失败数量。

## 10. MicroTeX 的边界

MicroTeX 的定位是数学公式渲染器，不是完整 TeX 引擎。复杂自定义宏、非常规 package 命令可能无法直接渲染。

当前项目原则：

1. 文档语法交给 Pandoc；
2. Aurora OLE 保存公式 LaTeX；
3. MicroTeX 只渲染单个 Math AST；
4. 遇到 MicroTeX 不支持的公式，明确报错并记录，不静默改写公式。

## 11. 许可证提醒

MicroTeX 主代码是 MIT License，但仓库中的字体和 XML 资源存在各自许可证。若未来要把 MicroTeX 二进制与 `res/` 一起内置到商业发行包，必须逐项核对对应资源许可证。

## 12. 项目结构

```text
.
├─ src/latex2aurora/        # 主实现：Pandoc / DOCX patch / Aurora OLE / MicroTeX / Native EMF
├─ tests/                   # 单元测试 + 端到端测试
├─ tools/                   # microtex_metrics 辅助程序源码与构建说明
├─ vendor/microtex/         # 内置 MicroTeX headless runtime（LaTeX + metrics + res）
├─ examples/                # demo.tex / demo.md，可直接转换验证
├─ docs/                    # v0.2 计划与 Native EMF 设计文档
├─ pyproject.toml
└─ README.md
```

## 13. 备份与旧链路

`_backup_2026-11-12/` 保存了本次清理前的全部内容：

```text
_backup_2026-11-12/
├─ original_repo_snapshot.tar.gz   # 整理前的完整快照
├─ legacy_v0.1/                    # 旧 v0.1 链路（pdflatex + pdfcrop + Inkscape）
├─ samples/EJORM2/                 # EJOR-25 论文源码、转换结果与报告
├─ archives/                       # 旧 zip 归档
└─ caches/                         # .cache / .omo / 旧 CodeGraph 索引等
```

旧 v0.1 链路仅作备份，不参与当前项目的安装、测试或转换。若需要重新启用，可从备份目录取回。

重新跑 365 公式压力验证：

```bash
latex2aurora "_backup_2026-11-12/samples/EJORM2/EJOR-25.tex" \
  -o /tmp/EJOR-25.docx \
  --microtex vendor/microtex/LaTeX \
  --microtex-metrics vendor/microtex/microtex_metrics
```
