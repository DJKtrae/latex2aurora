// Optional helper for exact inline baseline metrics.
// Build this inside a MicroTeX source/build tree and link it to the MicroTeX `LaTeX` target.
// It intentionally does not render graphics; it asks TeXRender for height/depth/baseline.

#include "latex.h"

#include <codecvt>
#include <cstdlib>
#include <iostream>
#include <locale>
#include <stdexcept>
#include <string>

using namespace tex;

static std::wstring utf8_to_wide(const std::string& value) {
    std::wstring_convert<std::codecvt_utf8<wchar_t>> converter;
    return converter.from_bytes(value);
}

static std::string value_after(int& i, int argc, char** argv, const std::string& name) {
    if (i + 1 >= argc) throw std::runtime_error("missing value for " + name);
    return argv[++i];
}

int main(int argc, char** argv) {
    try {
        std::string input;
        std::string resources = "res";
        std::string style = "inline";
        float text_size = 12.0f;
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            if (arg == "--input") input = value_after(i, argc, argv, arg);
            else if (arg == "--textsize") text_size = std::stof(value_after(i, argc, argv, arg));
            else if (arg == "--resources") resources = value_after(i, argc, argv, arg);
            else if (arg == "--style") style = value_after(i, argc, argv, arg);
            else if (arg == "--help") {
                std::cout << "microtex_metrics --input LATEX --textsize PT [--resources DIR] [--style inline|display]\n";
                return 0;
            }
        }
        if (input.empty()) throw std::runtime_error("--input is required");

        LaTeX::init(resources);
        auto* render = LaTeX::parse(utf8_to_wide(input), 4096, text_size, 0.0f, black);
        // Remove MicroTeX's default 0.18*textSize visual padding so depth reflects the math box.
        render->setInsets(Insets(), true);
        const double width = render->getWidth();
        const double height = render->getHeight();
        const double baseline_ratio = render->getBaseline();
        const double baseline = height * baseline_ratio;
        const double depth = height - baseline;
        std::cout
            << "{\"width_pt\":" << width
            << ",\"height_pt\":" << height
            << ",\"depth_pt\":" << depth
            << ",\"baseline_pt\":" << baseline
            << ",\"baseline_ratio\":" << baseline_ratio
            << ",\"text_size_pt\":" << text_size
            << ",\"style\":\"" << style << "\"}\n";
        delete render;
        LaTeX::release();
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 2;
    }
}
