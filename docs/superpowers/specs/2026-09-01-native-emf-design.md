# V0.x Native EMF 预览渲染设计

> 历史文档：2026-11-12 清理后，v0.2 已提升到项目根目录；文中 `project/`、根目录 `src/` 的描述仅作历史参考。当前可运行链路以根目录 `README.md` 为准。

## 范围

本阶段只修改 `project/` 下的 v0.2 实现，将现有的
`MicroTeX → SVG → Inkscape → EMF` 调整为
`MicroTeX → SVG → Native SVG→EMF → EMF`，Native 失败时回退到 Inkscape。

以下内容冻结不动：

- Pandoc 公式 AST 收集和 Aurora OLE 生成逻辑；
- MicroTeX 的公式片段、字号、基线指标和资源调用；
- TeX Live、MiKTeX、TinyTeX 检测及外部 TeX 路由；
- 根目录 `src/` 的旧 v0.1 实现；
- Inkscape 依赖及旧转换器实现。

## 结构与数据流

`MicroTexRenderer` 继续负责调用 MicroTeX 生成 SVG 和获取指标，SVG 到 EMF 的职责拆为两个后端：

- `NativeEmfConverter`：内置、无新增 Python 依赖的 SVG 子集到 EMF 转换器；
- `InkscapeEmfConverter`：保留当前 Inkscape 转换逻辑，用作显式后端或 Native 失败回退。

路由默认使用 `native_emf`。Native 仅包围 SVG→EMF 阶段；MicroTeX 本身失败仍按现有行为报错，不被误判为 Native 回退。

Native 编码器先支持 MicroTeX 实际输出所需的 SVG 根节点、尺寸/viewBox、分组变换、路径及常用基础图元。遇到无法安全转换的元素或路径命令时明确失败，由路由交给 Inkscape。

## 配置与 CLI

`ConversionConfig` 增加：

- `preview_renderer: "native_emf" | "inkscape"`，默认 `native_emf`；
- `inkscape_fallback: bool`，默认 `True`；
- `external_tex_enabled: bool`，默认 `False`。

CLI 增加对应的 `--preview-renderer`、`--inkscape-fallback/--no-inkscape-fallback` 和 `--external-tex off|on`。外部 TeX 当前未实现；显式打开时立即失败，不执行环境检测、调用或安装。

## 结果与报告

`PreviewResult` 和 `FormulaPatchRecord` 记录：

- `formula_engine: "microtex"`；
- `preview_renderer: "native_emf" | "inkscape"`；
- `preview_fallback: bool`；
- `preview_fallback_reason: str | None`。

缓存首先按配置的主后端查询。Native 失败产生的回退结果只写入回退后端缓存，后续运行仍会重新尝试 Native，避免历史失败永久固定为 Inkscape。命中缓存时保留原始渲染来源元数据。

## 验证

新增测试覆盖：

- Native 输出合法 EMF 头和物理尺寸；
- Native 成功时不调用 Inkscape；
- Native 失败时调用 Inkscape 并记录原因；
- 缓存命中时保留渲染来源；
- CLI/config 默认值、显式开关和外部 TeX 禁用行为；
- 现有项目测试全部通过。

真实 365 公式回归继续使用现有基线数据；本阶段不宣称 Word 2010 视觉验收已完成，需在真实 Native 输出生成后另行验证。
