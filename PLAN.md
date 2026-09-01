# latex2aurora 正式重构与实现计划

> 目标版本：Direct Aurora OLE / Pandoc-first v1  
> 核心目标：`.tex` / `.md` 通过 Pandoc 转为 Word，公式最终替换为可双击 Aurora 编辑的 `Equation.Ribbit` OLE；转换过程**不启动、不控制 Word，也不启动、不控制 Aurora**。  
> 本计划同时覆盖：主链路、Aurora OLE、EMF 矢量预览、字号继承、行内公式基线、旧代码清理、测试与验收。

---

## 1. 最终产品定义

用户命令保持简单：

```powershell
latex2aurora paper.tex -o paper.docx
latex2aurora paper.md  -o paper.docx
```

最终链路：

```text
.tex / .md
    │
    ▼
Pandoc
    ├─ JSON AST：获取 Math 节点、LaTeX、inline/display 顺序
    └─ DOCX：负责正文、标题、列表、表格、图片、引用、样式
            │
            ▼
       临时 DOCX（公式为 OMML）
            │
            ▼
     Aurora DOCX Patcher
            │
      ┌─────┴─────┐
      ▼           ▼
Aurora OLE      EMF Preview
可编辑层         显示层
      │           │
      └─────┬─────┘
            ▼
       最终 DOCX
```

转换端只需要：

```text
Python
Pandoc
TeX Live：pdflatex + pdfcrop
Inkscape
```

转换时不需要：

```text
Microsoft Word
Aurora.exe
Word COM
Aurora GUI automation
pywinauto
SendKeys
鼠标/键盘模拟
```

目标电脑只有在用户**双击公式继续编辑**时才需要安装 Aurora，并让 `Equation.Ribbit` 正确注册。

---

## 2. 明确删除旧路线

正式重构后，以下能力不再属于主项目：

```text
Word.Application / pywin32 Word COM
Selection / Range 自动操作
OLEObjects.Add 自动插入
启动 Word / 保存 Word / Quit Word
启动 Aurora.exe
Aurora 窗口查找
pywinauto
SendKeys
剪贴板向 Aurora 输入 LaTeX
Refresh 按钮自动点击
GUI backend / COM backend / auto backend
Word/Aurora worker 生命周期管理
```

如果旧项目中存在类似文件，合并时直接删除，不保留 fallback：

```text
word/word_app.py
word/range_helper.py
word/ole_helper.py
aurora/editor.py
aurora/gui_backend.py
aurora/com_backend.py
aurora/refresh.py
```

旧代码只留在 Git 历史或单独 tag：

```text
legacy-word-aurora-automation
```

主分支不长期保留 `legacy/` 垃圾目录。

---

## 3. Pandoc 是唯一文档解析主引擎

### 3.1 不再自己解析整个 TeX / Markdown

普通正文、结构、图片、表格、标题、列表等全部交给 Pandoc。

公式也不再由旧 `equation_extractor.py` 扫描 `$...$`、`equation`、`align` 等。

统一：

```text
input.tex / input.md
        ↓
    Pandoc AST
        ↓
      Math
```

Pandoc AST 中：

```json
{"t":"Math","c":[{"t":"InlineMath"},"x^2+y^2"]}
```

或：

```json
{"t":"Math","c":[{"t":"DisplayMath"},"\\frac{a+b}{c}"]}
```

### 3.2 Formula 模型

内部统一变成：

```python
Formula(
    index=1,
    latex="x^2+y^2=z^2",
    kind="inline",
)
```

Aurora 需要定界符时再包装：

```text
inline  → $...$
display → \[ ... \]
```

### 3.3 一个需要明确接受的边界

Pandoc 的 LaTeX reader 可能展开宏。

例如源文件：

```latex
\newcommand{\RR}{\mathbb{R}}
$x\in\RR$
```

Pandoc AST 可能得到：

```latex
x\in\mathbb{R}
```

因此 v1 的 Aurora 对象保存的是**Pandoc 语义等价后的数学 LaTeX**，不保证与源文件逐字节一致。

如果未来“必须保留原始公式源码”成为硬要求，再单独增加 source-preserve 模式；v1 不为此重新引入完整公式 parser。

---

## 4. 为什么先让 Pandoc 生成 OMML

Pandoc 生成 DOCX 时会自动把数学变成：

```text
InlineMath  → <m:oMath>
DisplayMath → <m:oMathPara>
```

我们已经确认标准 Pandoc DOCX 中：

```text
行内公式：<m:oMath> 作为 <w:p> 的直接子节点
行间公式：<m:oMathPara> 作为 <w:p> 的直接子节点
```

因此无需任何旧式：

```text
AURORA_PLACEHOLDER_0001
AURORA_PLACEHOLDER_0002
```

公式映射直接按文档顺序：

```text
AST 第 1 个 Math ↔ DOCX 第 1 个 OMML
AST 第 2 个 Math ↔ DOCX 第 2 个 OMML
...
```

替换前必须检查：

```text
AST Math 数量 == DOCX OMML 数量
```

否则立即报错，禁止错位替换。

---

## 5. Aurora OLE 生成原理

已验证 Aurora Word 对象：

```text
ProgID = Equation.Ribbit
CLSID  = EBA04E50-7AB8-457A-A960-A406C06A7B6C
```

核心 Property Set：

```text
PID 1    = CodePage 1200 / UTF-16LE
PID 100  = LaTeX
PID 103  = Aurora 字号
PID 107  = LaTeX preamble
```

v1 继续采用已经实际验证的安全路线：

```text
真实 Aurora OLE 模板壳
        ↓
重建 Property Set
        ↓
生成新的 oleObject.bin
```

不要在第一版同时重写完整通用 CFB writer。

正式接口：

```python
build_aurora_ole(
    template,
    formula,
    font_size=12,
    preamble=preamble,
) -> bytes
```

输出直接写入：

```text
word/embeddings/auroraOle0001.bin
```

---

## 6. EMF 预览生成

EMF 与 Aurora 完全解耦。

```text
同一份 Math LaTeX
      │
      ├──→ Aurora OLE：编辑层
      │
      └──→ LaTeX Renderer：显示层
```

v1 使用已经验证的链路：

```text
LaTeX
  ↓
pdflatex
  ↓
PDF
  ↓
pdfcrop
  ↓
Inkscape
  ↓
EMF
```

优点：

- 全程矢量；
- Word 放大/打印不糊；
- 不需要 Aurora 来渲染；
- Linux 也能批量生成；
- 能读取 EMF rclFrame 得到真实物理宽高。

文件写入：

```text
word/media/aurora_formula_0001.emf
```

---

## 7. 公式字号必须跟随 Word 文本

这是 v1 的正式功能，不再写死 `9 pt` 或 `12 pt`。

流程：

```text
Pandoc 临时 DOCX
      ↓
定位 OMML
      ↓
查找公式所在段落
      ↓
优先读取相邻文字 run 的直接 w:sz
      ↓
若无直接字号：解析 paragraph style
      ↓
沿 w:basedOn 向上继承
      ↓
最后回落到 docDefaults
      ↓
得到 effective_font_size_pt
```

Word 中：

```xml
<w:sz w:val="28"/>
```

单位为半点：

```text
28 / 2 = 14 pt
```

这个字号同时提供给：

```text
Aurora OLE PID 103
EMF LaTeX \fontsize{14pt}{...}\selectfont
```

因此：

```text
Word 正文字号
      ↓
唯一 effective_font_size
      ├──→ Aurora 编辑字号
      └──→ EMF 显示字号
```

Aurora `PID 103` 当前按整数写入；遇到 10.5 pt 等半点字号时，v1 OLE 编辑层四舍五入为最近整数，而 EMF 仍使用精确字号。后续若确认 Aurora 支持更细粒度属性，再扩展。

---

## 8. 行内公式基线对齐

字号相同不等于基线相同。

v1 在 LaTeX 渲染时同时测量 TeX box：

```text
width
height
 depth
```

通过：

```latex
\setbox0=\hbox{...}
\the\wd0
\the\ht0
\the\dp0
```

得到：

```text
depth_pt
```

Word OLE 是内联对象，默认近似按对象底边参与基线布局。

因此行内公式采用：

```text
baseline_shift ≈ -depth_pt
```

Word `w:position` 单位是半点：

```python
position = -round(depth_pt * 2)
```

例如实测：

```text
14 pt 公式 x²+y²=z²
TeX depth ≈ 2.80 pt
Word w:position = -6
即下移 3 pt
```

### 行间公式

DisplayMath：

```text
不做 baseline shift
w:position = 0
段落 w:jc = center
```

---

## 9. 视觉字号校准

“物理 12 pt”已经同步，但不同数学字体的视觉 x-height 可能有轻微差异。

因此保留：

```text
visual_scale
```

默认：

```text
1.00
```

人工 Word 2010 验收后，如果普遍略大或略小，只需要：

```powershell
--visual-scale 0.98
```

或：

```powershell
--visual-scale 1.02
```

不要把校准写死在代码里。

v1 只解决**字号和基线**；数学字体家族完全匹配（如 Cambria Math）属于 P2，可通过 XeLaTeX/LuaLaTeX renderer 增加。

---

## 10. Preamble 策略

### `.tex`

轻量提取：

```text
文件开头 → \begin{document} 之前
```

删除：

```latex
\documentclass{...}
```

保留：

```latex
\usepackage
\newcommand
\DeclareMathOperator
其他用户宏定义
```

然后与默认 Aurora preamble 合并。

这不是完整 TeX parser，只是公式渲染需要的浅层 preamble 提取。

### `.md`

默认使用内置 preamble。

特殊需要时：

```powershell
--preamble-file custom_preamble.tex
```

---

## 11. DOCX Patcher 职责

Patcher 是整个项目唯一接触 Word OOXML 的模块。

它负责：

```text
1. 解压/读取 DOCX ZIP
2. 解析 word/document.xml
3. 解析 word/styles.xml
4. 获取 OMML 公式节点
5. 解析公式有效字号
6. 生成 OLE + EMF
7. 替换 OMML
8. 添加 document.xml.rels 关系
9. 添加 [Content_Types].xml 类型
10. 写回 DOCX
```

每个公式建立两条 relationship：

```text
OLE relationship   → embeddings/auroraOle0001.bin
Image relationship → media/aurora_formula_0001.emf
```

最终 Word 对象：

```xml
<o:OLEObject
    Type="Embed"
    ProgID="Equation.Ribbit"
    ...
/>
```

---

## 12. 正式项目目录

```text
latex2aurora/
├── pyproject.toml
├── README.md
├── PLAN.md
│
├── src/
│   └── latex2aurora/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── config.py
│       ├── converter.py
│       ├── models.py
│       ├── preamble.py
│       │
│       ├── pandoc/
│       │   ├── runner.py
│       │   └── formulas.py
│       │
│       ├── aurora/
│       │   ├── cfb.py
│       │   ├── property_set.py
│       │   └── ole.py
│       │
│       ├── preview/
│       │   └── emf.py
│       │
│       ├── docx/
│       │   ├── styles.py
│       │   └── patcher.py
│       │
│       └── assets/
│           └── aurora_template.bin
│
└── tests/
    ├── fixtures/
    ├── test_formulas.py
    ├── test_ole.py
    ├── test_preview.py
    ├── test_styles.py
    └── test_end_to_end.py
```

不再建立：

```text
word_com/
gui/
automation/
aurora_gui/
```

---

## 13. 主转换函数

主逻辑应该保持非常短：

```python
ast = pandoc.read_ast(input)
formulas = collect_formulas(ast)

pandoc.to_docx(input, temporary_docx)

patcher.patch(
    temporary_docx,
    output_docx,
    formulas,
)
```

禁止 `converter.py` 自己处理：

```text
OMML XML细节
CFB sector
EMF header
Word style chain
```

这些必须留在各自模块。

---

## 14. 缓存

性能瓶颈主要是：

```text
pdflatex + Inkscape
```

不是 OLE Property Set 重建。

因此 v1 支持 EMF 缓存。

cache key：

```text
SHA256(
  latex
  + inline/display
  + font_size
  + preamble
  + visual_scale
  + renderer_version
)
```

输出：

```text
.cache/
  <hash>.emf
  <hash>.json
```

相同公式 + 相同字号 + 相同 preamble 只渲染一次。

---

## 15. 错误处理

### P0：严格模式

第一版默认严格：

```text
AST 数量 != OMML 数量
→ 立即终止
```

```text
某公式 pdflatex 失败
→ 立即给出具体公式序号和 TeX 输出
```

```text
OLE 超过当前 CFB prototype 容量
→ 明确报 Aurora OLE capacity error
```

不要静默把公式退化成图片，否则用户会误以为公式仍可编辑。

### P1：报告模式

每次可输出：

```text
output.report.json
```

包括：

```json
{
  "formula_count": 120,
  "formulas": [
    {
      "index": 1,
      "kind": "inline",
      "font_size_pt": 12.0,
      "width_pt": 34.2,
      "height_pt": 11.4,
      "depth_pt": 2.1,
      "baseline_shift_half_points": -4
    }
  ]
}
```

---

## 16. 测试体系

### A. Pandoc AST

必须覆盖：

```text
.md inline
.md display
.tex inline
.tex display
```

验收：

```text
顺序完全正确
inline/display 类型正确
```

### B. OLE Round-trip

```text
LaTeX
→ build_aurora_ole
→ inspect_aurora_ole
→ LaTeX一致
```

测试：

```text
简单公式
分式
积分
求和
矩阵
长公式
```

### C. EMF

验证：

```text
EMF header 合法
width > 0
height > 0
TeX depth >= 0
不同字号生成不同尺寸
```

### D. Word style resolver

测试：

```text
docDefaults
Normal
BodyText
basedOn
直接 w:sz
相邻 run 字号
```

### E. End-to-end

输入：

```text
正文 + inline + display
```

最终 DOCX 必须：

```text
OMML 数量 = 0
Equation.Ribbit OLE 数量 = Math 数量
EMF 数量 = Math 数量
OLE LaTeX 可反向解析
relationship 完整
Content Types 完整
```

---

## 17. Word 2010 人工验收矩阵

自动测试不能完全代替 Windows OLE Server 验收。

必须用 Word 2010 + Aurora 做：

| 场景 | 打开显示 | 行内基线 | 双击 Aurora | 内容正确 | 修改后刷新 |
|---|---|---|---|---|---|
| `x` | □ | □ | □ | □ | □ |
| `x^2+y^2=z^2` | □ | □ | □ | □ | □ |
| `\frac{a+b}{c}` | □ | N/A | □ | □ | □ |
| `\sum` | □ | □ | □ | □ | □ |
| `\int` | □ | □ | □ | □ | □ |
| matrix | □ | N/A | □ | □ | □ |
| cases | □ | N/A | □ | □ | □ |
| 长公式 | □ | □ | □ | □ | □ |

字号另外验证：

```text
10 pt
10.5 pt
11 pt
12 pt
14 pt
```

重点观察：

```text
行内公式是否明显高/低
公式视觉大小是否比正文偏大/偏小
```

若统一偏差，再只调整 `visual_scale`。

---

## 18. 性能测试

测试规模：

```text
10 formulas
100 formulas
500 formulas
1000 formulas
```

记录：

```text
Pandoc AST 时间
Pandoc DOCX 时间
OLE 生成时间
EMF 渲染时间
缓存命中率
DOCX patch 时间
总时间
输出文件大小
```

重点优化：

```text
EMF cache
后续可增加有限并行 renderer
```

第一版不要并行修改 DOCX。

---

## 19. v1 当前不做

为了保持主链路干净，以下不进入 P0：

```text
脚注/尾注中的公式
页眉/页脚中的公式
文本框中的公式
完整 CFB 通用 writer
MathType
OMML fallback
Aurora GUI fallback
Word COM fallback
Cambria Math 完整字体匹配
复杂公式编号/交叉引用重写
```

Pandoc 原有文档级引用能力继续由 Pandoc 负责。

后续若出现真实需求，再逐项扩展。

---

## 20. 分阶段实施

### Phase 0：冻结旧路线

- Git 打 tag；
- 禁止继续修 Word/Aurora GUI 自动化；
- 新开发只进入 Direct OLE 分支。

完成标准：

```text
旧 GUI/COM 不再被主 CLI import
```

### Phase 1：Pandoc-first 核心

实现：

```text
PandocRunner
collect_formulas
Formula model
```

完成标准：

```text
.tex / .md 都能得到稳定 Math Manifest
```

### Phase 2：Direct Aurora OLE

并入：

```text
cfb.py
property_set.py
ole.py
aurora_template.bin
```

完成标准：

```text
OLE round-trip 全通过
```

### Phase 3：字号感知 EMF

实现：

```text
WordStyleResolver
EmfRenderer(font_size)
TeX box metrics
baseline shift
cache
```

完成标准：

```text
10/12/14 pt 都能自动同步
```

### Phase 4：DOCX Patcher

实现：

```text
OMML document-order mapping
OLE/EMF relationship
Content Types
inline/display replacement
```

完成标准：

```text
最终 DOCX 中无原 OMML
每个 Math 都是 Aurora OLE
```

### Phase 5：CLI 与报告

命令：

```powershell
latex2aurora input.tex -o output.docx
```

增加：

```text
--reference-doc
--preamble-file
--cache-dir
--visual-scale
--report
```

### Phase 6：清理旧项目

测试通过后删除：

```text
Word COM
Aurora GUI
旧 placeholder 注入
旧 equation extractor（若只服务旧链路）
旧 backend 参数
旧 GUI/COM tests
pywin32 / pywinauto 依赖
```

重新整理 README 和 requirements。

---

## 21. Definition of Done

正式 v1 完成必须满足：

```text
[ ] .tex → DOCX
[ ] .md → DOCX
[ ] 不启动 Word
[ ] 不启动 Aurora
[ ] 不使用 COM
[ ] 不使用 GUI automation
[ ] Pandoc AST 与 DOCX OMML 数量严格对应
[ ] 行内公式成为 Equation.Ribbit OLE
[ ] 行间公式成为 Equation.Ribbit OLE
[ ] Word 打开时 EMF 显示正确
[ ] 双击公式 Aurora 可编辑
[ ] 公式字号自动跟随 Word 有效字号
[ ] 行内公式根据 TeX depth 自动基线偏移
[ ] 10 / 12 / 14 pt Word 2010 视觉验收通过
[ ] OLE round-trip 自动测试通过
[ ] EMF 自动测试通过
[ ] End-to-end 自动测试通过
[ ] 100 个公式稳定转换
[ ] 1000 个公式压力测试无公式错位
[ ] 旧 Word/Aurora 自动化代码从主分支删除
```

---

## 22. 当前实现进度

本计划对应的 v0.1 核心已经落地：

```text
[x] Pandoc AST Math 提取
[x] .tex / .md 输入识别
[x] Pandoc DOCX 主转换
[x] Direct Aurora OLE builder
[x] Equation.Ribbit OLE 模板资产
[x] EMF：pdflatex → pdfcrop → Inkscape
[x] EMF 物理尺寸解析
[x] TeX box depth 测量
[x] Word style / w:sz 字号解析
[x] Aurora PID103 字号同步
[x] 行内 baseline w:position 自动计算
[x] display 段落居中
[x] OMML → Aurora OLE + EMF 替换
[x] relationship / Content Types 写入
[x] EMF cache
[x] CLI
[x] conversion report
[x] Markdown end-to-end 测试
[x] TeX end-to-end 测试
```

当前自动测试基线：

```text
6 passed
```

并已用 14 pt reference.docx 实测：

```text
inline effective font size = 14.0 pt
display effective font size = 14.0 pt
inline TeX depth ≈ 2.80 pt
baseline w:position = -6（-3 pt）
```

下一项真正需要在用户 Windows 环境完成的是：

```text
Word 2010 + Aurora
字号 / 基线视觉验收
```

确认后再决定 `visual_scale` 是否需要从 1.00 做极小校准。
