# Build the optional `microtex_metrics` helper on Linux

MicroTeX's public `TeXRender` API exposes `getHeight()`, `getDepth()`, `getWidth()` and `getBaseline()`. The official headless CLI does not print these values, so latex2aurora can optionally use the tiny helper in `microtex_metrics.cpp` for exact inline baseline alignment.

The easiest build path is to build it **inside the MicroTeX source tree** so it reuses the existing `LaTeX` CMake target and all platform dependencies.

1. Copy `microtex_metrics.cpp` into the MicroTeX root, for example `tools/microtex_metrics.cpp`.
2. Add the following lines near the end of MicroTeX's root `CMakeLists.txt`:

```cmake
add_executable(microtex_metrics tools/microtex_metrics.cpp)
target_link_libraries(microtex_metrics PRIVATE LaTeX)
```

3. Build MicroTeX normally on Linux:

```bash
mkdir -p build
cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
cmake --build . -j
```

4. Put `microtex_metrics` beside the generated `LaTeX` executable. latex2aurora auto-detects a sibling helper, or specify it explicitly:

```bash
latex2aurora input.md -o output.docx \
  --microtex /path/to/MicroTeX/build/LaTeX \
  --microtex-metrics /path/to/MicroTeX/build/microtex_metrics
```

If the helper is not installed, conversion still works; inline baseline uses `--fallback-depth-ratio` (default `0.20`) until exact metrics are available.
