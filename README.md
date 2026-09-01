# latex2aurora — Pandoc + Direct Aurora OLE

本版本实现一条干净主链路：

```text
.tex / .md
   ↓
Pandoc AST：读取原始 Math LaTeX 与 inline/display 类型
   ↓
Pandoc DOCX：负责正文、标题、表格、图片、引用和 Word 样式
   ↓
DOCX Patcher：按公式顺序找到 OMML
   ↓
同一份 LaTeX 并行生成
   ├─ Aurora Equation.Ribbit OLE（可双击编辑）
   └─ EMF 矢量预览（Word 直接显示）
   ↓
替换 OMML
   ↓
最终 DOCX
```

**转换过程不启动 Word，也不启动/控制 Aurora。** 目标电脑只有在用户双击公式继续编辑时才需要安装 Aurora。

## 运行依赖

- Python 3.11+
- Pandoc
- TeX Live：`pdflatex`、`pdfcrop`
- Inkscape

Python：

```powershell
pip install -e .
```

## 使用

```powershell
latex2aurora paper.tex -o paper.docx
latex2aurora paper.md -o paper.docx
```

可选 Word 样式模板：

```powershell
latex2aurora paper.tex -o paper.docx --reference-doc reference.docx
```

启用公式预览缓存：

```powershell
latex2aurora paper.tex -o paper.docx --cache-dir .cache\formula
```

## 字号与行内基线

1. Pandoc 先生成临时 DOCX；
2. patcher 从公式所在段落/相邻文字解析有效 `w:sz`；
3. 同一个字号写入 Aurora `PID 103`；
4. EMF 渲染使用 `\fontsize{Xpt}{...}\selectfont`；
5. TeX 同时测量公式 box 的 `height/depth`；
6. 行内对象按 `depth` 自动设置 Word `w:position`，用于基线对齐；
7. 行间公式不做基线偏移，而是保持段落居中。

`--visual-scale` 可以在实际 Word 2010 视觉验收后做全局小幅校准，例如 `0.98` 或 `1.02`；默认 `1.0`。

## 当前边界

- Aurora OLE 仍使用已经验证的真实 Aurora 模板壳，然后重写 Property Set；
- 极端超长公式仍受当前一 FAT/MiniFAT 原型容量限制；
- 第一版 patch `word/document.xml` 主文档正文公式；脚注、尾注、页眉页脚中的公式作为下一阶段扩展；
- 自定义 LaTeX 宏：`.tex` 会浅提取 `\begin{document}` 前的 preamble；`.md` 可用 `--preamble-file` 明确提供；
- 字体“物理字号”已同步，数学字体家族仍由 TeX 渲染环境决定。若以后要求与 Cambria Math 等完全一致，再增加 XeLaTeX/LuaLaTeX renderer。
