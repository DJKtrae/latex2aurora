# latex2aurora v0.2 完整实施计划

> 历史文档：2026-11-12 清理后，v0.2 已提升到项目根目录；文中 `project/` 路径仅作历史参考。当前可运行链路以根目录 `README.md` 为准。

> 当前平台：Linux 开发 / 转换；Windows + Word + Aurora 仅用于最终人工验收。  
> 核心变化：公式预览从 `pdflatex → pdfcrop → Inkscape` 改为 `MicroTeX → SVG → Inkscape → EMF`。  
> 最终目标：`.tex/.md → Pandoc → DOCX → Aurora OLE 直写`，整个批量转换过程不控制 Word，也不控制 Aurora。

---

## 1. 最终主链路

```text
.tex / .md
    │
    ▼
Pandoc AST
    │
    ├── 文档内容 ───────────────┐
    │                           │
    └── Math 节点               │
         │                      │
         ├─ LaTeX               │
         ├─ inline/display      │
         └─ 文档顺序             │
                │               │
                ▼               ▼
          Formula Manifest   Pandoc DOCX
                                  │
                                  ▼
                               OMML
                                  │
                 ┌────────────────┘
                 ▼
         DOCX Aurora Patcher
                 │
        ┌────────┴────────┐
        ▼                 ▼
 Aurora OLE Builder    Preview Renderer
        │                 │
        │             MicroTeX
        │                 ↓
        │                SVG
        │                 ↓
        │             Inkscape
        │                 ↓
        │                EMF
        └────────┬────────┘
                 ▼
            final.docx
```

---

## 2. 明确删除的旧运行链路

正式版本不再使用：

```text
Word COM
Word.Application
Range / Selection 自动化
OLEObjects.Add
Aurora GUI 自动输入
pywinauto
SendKeys
鼠标键盘模拟
剪贴板搬运公式
WINWORD.EXE 生命周期管理
Aurora.exe 生命周期管理
```

同时不再用 TeX Live 作为公式预览依赖：

```text
pdflatex      删除
pdfcrop       删除
standalone.cls 删除
```

Aurora OLE 直写能力继续保留，因为它是最终可编辑公式的核心。

---

## 3. Pandoc 职责

Pandoc 只负责两件事：

### 3.1 解析文档

输入：

```text
.tex
.md
```

输出 Pandoc AST。

从 AST 直接收集：

```text
Math / InlineMath
Math / DisplayMath
```

不再自己扫描 `$...$`、`$$...$$`、`equation`、`align`。

### 3.2 生成基础 DOCX

Pandoc 先生成一个正常 Word：

```text
正文 / 标题 / 列表 / 表格 / 图片 → 正常 DOCX
数学公式 → OMML
```

之后 patcher 只替换 OMML，不重做整份 Word。

---

## 4. OMML 与 AST 的对应

已验证 Pandoc 的 Word 输出：

```text
InlineMath  → <m:oMath>
DisplayMath → <m:oMathPara>
```

因此采用文档顺序一一对应：

```text
AST Math #1  ↔ DOCX Math #1
AST Math #2  ↔ DOCX Math #2
...
```

不再使用 `AURORA_PLACEHOLDER_XXXX`。

验收：

```text
AST 数量 == DOCX OMML 数量
```

否则直接终止并报告映射错误。

---

## 5. Aurora OLE Builder

继续使用已经人工验证成功的直写路线：

```text
LaTeX
  ↓
Aurora Property Set
  ↓
Equation.Ribbit OLE
  ↓
word/embeddings/auroraOleXXXX.bin
```

关键：

```text
ProgID = Equation.Ribbit
PID 100 = LaTeX
PID 103 = font size
PID 107 = preamble
```

转换过程不需要 Aurora 安装。

---

## 6. MicroTeX 预览后端

### 6.1 输入

来自 Pandoc Math AST：

```text
latex
kind
word_font_size_pt
```

### 6.2 风格包装

MicroTeX headless CLI 没有单独的 inline/display 参数，因此显式包裹：

```text
inline  → \textstyle{...}
display → \displaystyle{...}
```

### 6.3 SVG 生成

正式调用：

```bash
/path/MicroTeX/build/LaTeX \
  -headless \
  '-input=\textstyle{x_i}' \
  -output=formula.svg \
  -textsize=12 \
  -foreground=black \
  -background=transparent \
  -padding=0 \
  -maxwidth=4096
```

### 6.4 SVG 转 EMF

```bash
inkscape formula.svg \
  --export-type=emf \
  --export-filename=formula.emf
```

EMF 写入：

```text
word/media/aurora_formula_XXXX.emf
```

---

## 7. 字号继承

公式字号必须跟随 Pandoc Word 的实际样式，而不是固定值。

流程：

```text
DOCX OMML
   ↓
查所在 run / paragraph / style
   ↓
解析 effective font size
   ↓
font_size_pt
   ├→ MicroTeX -textsize
   └→ Aurora PID 103
```

示例：

```text
正文 10.5 pt → MicroTeX 10.5 pt → Aurora 约 10/11 pt
正文 12 pt   → MicroTeX 12 pt   → Aurora 12
正文 14 pt   → MicroTeX 14 pt   → Aurora 14
```

`--visual-scale` 仅用于字体视觉大小的整体微调。

---

## 8. 行内公式基线

### 8.1 精确路线

MicroTeX 的 `TeXRender` API 已提供：

```text
getWidth()
getHeight()
getDepth()
getBaseline()
```

因此项目增加可选工具：

```text
tools/microtex_metrics.cpp
```

输出：

```json
{
  "width_pt": 42,
  "height_pt": 15,
  "depth_pt": 2.8,
  "baseline_pt": 12.2
}
```

Word：

```text
w:position = -round(depth_pt * 2)
```

### 8.2 回退路线

若 helper 未安装：

```text
inline depth = font_size × fallback_depth_ratio
```

默认：

```text
fallback_depth_ratio = 0.20
```

报告明确标记：

```text
baseline_source = microtex
```

或：

```text
baseline_source = ratio-fallback
```

不允许把估算值伪装成精确值。

### 8.3 DisplayMath

行间公式独立成段，不做 baseline 下移：

```text
baseline_shift = 0
paragraph alignment = center
```

---

## 9. 项目目录

```text
latex2aurora/
├── src/latex2aurora/
│   ├── cli.py
│   ├── config.py
│   ├── converter.py
│   ├── models.py
│   ├── preamble.py
│   │
│   ├── pandoc/
│   │   ├── runner.py
│   │   └── formulas.py
│   │
│   ├── aurora/
│   │   ├── cfb.py
│   │   ├── property_set.py
│   │   └── ole.py
│   │
│   ├── preview/
│   │   ├── microtex.py
│   │   └── emf.py
│   │
│   ├── docx/
│   │   ├── styles.py
│   │   └── patcher.py
│   │
│   └── assets/
│       └── aurora_template.bin
│
├── tools/
│   ├── microtex_metrics.cpp
│   └── MICROTEX_METRICS_BUILD.md
│
├── tests/
├── PLAN.md
└── README.md
```

---

## 10. Linux 开发环境

### 必需

```text
Python 3.11+
Pandoc
MicroTeX
Inkscape
```

MicroTeX 官方默认 Linux/CMake 构建依赖其 Cairo/GTK 平台实现；具体包名随发行版不同，以 MicroTeX README 为准。

运行时不需要：

```text
TeX Live
Word
Aurora
Wine
COM
```

---

## 11. 缓存

MicroTeX 和 Inkscape 都比纯字符串处理慢，因此公式预览必须缓存。

Key：

```text
SHA256(
  latex
  + kind
  + effective_font_size
  + visual_scale
  + renderer_version
  + metrics_mode
)
```

缓存：

```text
.cache/
├── <hash>.emf
└── <hash>.json
```

重复公式直接复用。

---

## 12. Preamble 策略

Aurora OLE 仍保存原项目 preamble。

MicroTeX 不执行完整 TeX preamble，因此预览输入以 **Pandoc Math AST 输出的公式** 为准。

对于 Pandoc 已展开的普通自定义宏：直接渲染。

对于 MicroTeX 不支持的宏：第一版明确失败，不静默替换。

后续可以增加：

```text
macro normalization layer
```

但不能重新发展成完整 TeX 引擎。

---

## 13. 错误处理

每个错误必须包含：

```text
formula index
source latex
kind
font size
stage
renderer
stderr
```

阶段：

```text
pandoc-ast
pandoc-docx
word-style
microtex-svg
svg-emf
aurora-ole
docx-patch
```

第一版遇到公式预览失败可以直接使转换失败并生成明确日志；第二版再做保留 OMML 的可选 fallback。

---

## 14. 自动测试

### Unit

```text
Pandoc Math AST
Word effective font size
Aurora OLE round-trip
EMF header size parser
MicroTeX command construction
baseline exact metrics parsing
baseline ratio fallback
```

### Integration

```text
.md → Pandoc → OMML → OLE+EMF → DOCX
.tex → Pandoc → OMML → OLE+EMF → DOCX
```

CI 中可以使用 fake MicroTeX headless binary，验证程序结构而不要求 CI 安装 MicroTeX。

### Real renderer test

Linux 开发机必须另跑：

```text
MicroTeX real binary
+ real formulas
+ Inkscape
```

测试：

```text
x^2+y^2=z^2
\frac{a+b}{c}
\sum_{i=1}^n x_i
\int_0^\infty e^{-x^2}\,dx
matrix
cases
```

---

## 15. Windows 最终验收

Linux 输出 DOCX 后复制到 Windows：

检查：

```text
Word 2010 可以打开
EMF 打开即正确显示
行内公式字号协调
行内基线协调
行间公式居中
双击 → Aurora
Aurora 中 LaTeX 正确
修改并关闭 → Word 刷新
```

Windows 只承担验收，不参与批量生成。

---

## 16. 性能测试

测试规模：

```text
10
100
500
1000 formulas
```

记录：

```text
Pandoc time
MicroTeX SVG time
Inkscape EMF time
OLE build time
DOCX patch time
cache hit rate
```

预计主要瓶颈：

```text
MicroTeX + Inkscape
```

因此缓存优先级高于并行化。

---

## 17. MicroTeX 许可证

MicroTeX 主代码 MIT。

但 MicroTeX README 明确说明 `res/` 中字体和 XML 资源存在独立许可证。

当前开发阶段：

```text
用户自行安装/构建 MicroTeX
```

后续若要随软件内置：

```text
逐项审计 res/fonts/license、greek、cyrillic 等资源许可证
```

再决定能否直接分发。

---

## 18. 当前完成状态

```text
[x] Pandoc .tex/.md 主链路
[x] Pandoc Math AST
[x] OMML 顺序映射
[x] Aurora OLE 直写
[x] Word 字号解析
[x] SVG → EMF
[x] MicroTeX CLI renderer 接口
[x] MicroTeX 字号继承
[x] baseline ratio fallback
[x] microtex_metrics helper 源码
[x] 公式缓存
[x] Linux 无 Word/Aurora 自动化
[x] 自动测试
[ ] 在用户 Linux 环境编译真实 MicroTeX
[ ] 用真实 MicroTeX 完成公式渲染回归
[ ] Windows Word 2010 最终视觉验收
```

---

## 19. 第一阶段完成定义

以下全部通过后，MicroTeX 后端可正式替代 TeX Live：

```text
1. Linux 下 .md → DOCX 成功
2. Linux 下 .tex → DOCX 成功
3. 不安装 TeX Live 也可以转换
4. 5 类基础公式 MicroTeX 渲染正常
5. EMF 在 Word 中显示正常
6. Aurora OLE 可双击编辑
7. 12 pt / 14 pt 正文下公式字号正确
8. exact metrics helper 下行内基线正确
9. 100 公式转换无异常
10. cache 命中后重复公式不重复渲染
```

---

## 20. 下一阶段

第一阶段完成后，再做：

```text
MicroTeX unsupported macro compatibility
批量 MicroTeX rendering
并行 Inkscape conversion
更完整 CFB writer
公式编号 / cross-reference 完整回归
Windows 打包
MicroTeX 资源许可证审计
```

不重新引入 Word/Aurora GUI 自动化。
