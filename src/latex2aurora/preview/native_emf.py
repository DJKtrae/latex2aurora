from __future__ import annotations

import math
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from .emf import emf_size_points

_XLINK = "http://www.w3.org/1999/xlink"
_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_PATH_TOKEN = re.compile(rf"[AaCcHhLlMmQqSsTtVvZz]|{_NUMBER}")
_TRANSFORM = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")
_EMF_UNITS_PER_PX = 14.0

Matrix = tuple[float, float, float, float, float, float]
Point = tuple[float, float]
Command = tuple[str, tuple[Point, ...]]


class NativeEmfError(RuntimeError):
    """Raised when the built-in SVG subset cannot safely produce an EMF."""


@dataclass
class _Style:
    fill: int | None = 0
    stroke: int | None = None
    stroke_width: float = 1.0
    fill_opacity: float = 1.0
    stroke_opacity: float = 1.0

    def merged(self, values: dict[str, str]) -> "_Style":
        style = _Style(self.fill, self.stroke, self.stroke_width, self.fill_opacity, self.stroke_opacity)
        for key, value in values.items():
            if key == "fill":
                style.fill = _color(value)
            elif key == "stroke":
                style.stroke = _color(value)
            elif key == "stroke-width":
                style.stroke_width = _float(value, "stroke-width")
            elif key == "fill-opacity":
                style.fill_opacity = _float(value, "fill-opacity")
            elif key == "stroke-opacity":
                style.stroke_opacity = _float(value, "stroke-opacity")
            elif key == "opacity":
                opacity = _float(value, "opacity")
                style.fill_opacity *= opacity
                style.stroke_opacity *= opacity
        return style


def _float(value: str, name: str) -> float:
    match = re.search(_NUMBER, value)
    if not match:
        raise NativeEmfError(f"invalid SVG {name}: {value!r}")
    number = float(match.group())
    if not math.isfinite(number):
        raise NativeEmfError(f"invalid SVG {name}: {value!r}")
    return number


def _css_px(value: str, name: str) -> float:
    value = value.strip().lower()
    match = re.fullmatch(rf"({_NUMBER})\s*([a-z]*)", value)
    if not match:
        raise NativeEmfError(f"invalid SVG {name}: {value!r}")
    number = float(match.group(1))
    unit = match.group(2)
    factors = {"": 1.0, "px": 1.0, "pt": 96.0 / 72.0, "pc": 16.0, "in": 96.0, "cm": 96.0 / 2.54, "mm": 96.0 / 25.4}
    if unit not in factors:
        raise NativeEmfError(f"unsupported SVG {name} unit: {value!r}")
    return number * factors[unit]


def _color(value: str) -> int | None:
    value = value.strip().lower()
    if value in {"none", "transparent"}:
        return None
    names = {"black": 0x000000, "white": 0xFFFFFF, "red": 0x0000FF, "green": 0x008000, "blue": 0xFF0000}
    if value in names:
        return names[value]
    if value.startswith("#"):
        digits = value[1:]
        if len(digits) == 3:
            digits = "".join(char * 2 for char in digits)
        if len(digits) != 6 or not re.fullmatch(r"[0-9a-f]{6}", digits):
            raise NativeEmfError(f"unsupported SVG color: {value!r}")
        red, green, blue = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
        return red | green << 8 | blue << 16
    match = re.fullmatch(r"rgb\(([^)]*)\)", value)
    if match:
        values = [part.strip() for part in match.group(1).split(",")]
        if len(values) != 3:
            raise NativeEmfError(f"unsupported SVG color: {value!r}")
        channels = []
        for part in values:
            if part.endswith("%"):
                channels.append(round(float(part[:-1]) * 2.55))
            else:
                channels.append(round(float(part)))
        if any(channel < 0 or channel > 255 for channel in channels):
            raise NativeEmfError(f"unsupported SVG color: {value!r}")
        red, green, blue = channels
        return red | green << 8 | blue << 16
    raise NativeEmfError(f"unsupported SVG color: {value!r}")


def _style_values(element: ElementTree.Element) -> dict[str, str]:
    values: dict[str, str] = {}
    if element.get("style"):
        for item in element.get("style", "").split(";"):
            if ":" in item:
                key, value = item.split(":", 1)
                values[key.strip()] = value.strip()
    for key in ("fill", "stroke", "stroke-width", "fill-opacity", "stroke-opacity", "opacity"):
        if key in element.attrib:
            values[key] = element.attrib[key]
    return values


def _multiply(left: Matrix, right: Matrix) -> Matrix:
    a, b, c, d, e, f = left
    g, h, i, j, k, l = right
    return (
        a * g + c * h,
        b * g + d * h,
        a * i + c * j,
        b * i + d * j,
        a * k + c * l + e,
        b * k + d * l + f,
    )


def _point(matrix: Matrix, point: Point) -> Point:
    a, b, c, d, e, f = matrix
    x, y = point
    return a * x + c * y + e, b * x + d * y + f


def _transform(value: str | None) -> Matrix:
    result: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not value:
        return result
    cursor = 0
    matches = list(_TRANSFORM.finditer(value))
    if not matches:
        raise NativeEmfError(f"invalid SVG transform: {value!r}")
    for match in matches:
        if value[cursor : match.start()].strip(" ,"):
            raise NativeEmfError(f"invalid SVG transform: {value!r}")
        name, raw_args = match.groups()
        args = [_float(item, name) for item in re.split(r"[\s,]+", raw_args.strip()) if item]
        lower = name.lower()
        if lower == "matrix" and len(args) == 6:
            current = tuple(args)  # type: ignore[assignment]
        elif lower == "translate" and len(args) in {1, 2}:
            current = (1.0, 0.0, 0.0, 1.0, args[0], args[1] if len(args) == 2 else 0.0)
        elif lower == "scale" and len(args) in {1, 2}:
            current = (args[0], 0.0, 0.0, args[1] if len(args) == 2 else args[0], 0.0, 0.0)
        elif lower == "rotate" and len(args) in {1, 3}:
            angle = math.radians(args[0])
            cos_angle, sin_angle = math.cos(angle), math.sin(angle)
            current = (cos_angle, sin_angle, -sin_angle, cos_angle, 0.0, 0.0)
            if len(args) == 3:
                cx, cy = args[1:]
                current = _multiply(_multiply((1.0, 0.0, 0.0, 1.0, cx, cy), current), (1.0, 0.0, 0.0, 1.0, -cx, -cy))
        elif lower == "skewx" and len(args) == 1:
            current = (1.0, 0.0, math.tan(math.radians(args[0])), 1.0, 0.0, 0.0)
        elif lower == "skewy" and len(args) == 1:
            current = (1.0, math.tan(math.radians(args[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            raise NativeEmfError(f"unsupported SVG transform: {name}({raw_args})")
        result = _multiply(result, current)
        cursor = match.end()
    if value[cursor:].strip(" ,"):
        raise NativeEmfError(f"invalid SVG transform: {value!r}")
    return result


def _parse_path(value: str) -> list[Command]:
    tokens = _PATH_TOKEN.findall(value)
    if not tokens:
        raise NativeEmfError("empty SVG path")
    commands: list[Command] = []
    current: Point = (0.0, 0.0)
    start: Point = current
    cubic_control: Point | None = None
    quadratic_control: Point | None = None
    command: str | None = None
    index = 0
    first_move = False
    counts = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2}

    def number() -> float:
        nonlocal index
        if index >= len(tokens) or tokens[index].isalpha():
            raise NativeEmfError(f"invalid SVG path: {value!r}")
        result = float(tokens[index])
        index += 1
        return result

    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
            first_move = command in {"M", "m"}
        if command is None:
            raise NativeEmfError(f"invalid SVG path: {value!r}")
        upper = command.upper()
        if upper == "Z":
            commands.append(("Z", ()))
            current = start
            cubic_control = quadratic_control = None
            command = None
            continue
        if upper not in counts:
            raise NativeEmfError(f"unsupported SVG path command: {command}")
        values = [number() for _ in range(counts[upper])]
        relative = command.islower()
        x, y = current
        if upper == "M":
            nx, ny = values
            target = (x + nx, y + ny) if relative else (nx, ny)
            commands.append(("M", (target,)))
            current = start = target
            cubic_control = quadratic_control = None
            if first_move:
                command = "l" if relative else "L"
                first_move = False
            continue
        if upper == "L":
            nx, ny = values
            target = (x + nx, y + ny) if relative else (nx, ny)
            commands.append(("L", (target,)))
            current = target
        elif upper == "H":
            nx = values[0] + x if relative else values[0]
            current = (nx, y)
            commands.append(("L", (current,)))
        elif upper == "V":
            ny = values[0] + y if relative else values[0]
            current = (x, ny)
            commands.append(("L", (current,)))
        elif upper == "C":
            points = [(values[i], values[i + 1]) for i in range(0, 6, 2)]
            if relative:
                points = [(x + px, y + py) for px, py in points]
            commands.append(("C", tuple(points[0:3])))
            cubic_control, quadratic_control, current = points[1], None, points[2]
        elif upper == "S":
            x2, y2, nx, ny = values
            control1 = (2 * x - cubic_control[0], 2 * y - cubic_control[1]) if cubic_control else current
            control2 = (x + x2, y + y2) if relative else (x2, y2)
            target = (x + nx, y + ny) if relative else (nx, ny)
            commands.append(("C", (control1, control2, target)))
            cubic_control, quadratic_control, current = control2, None, target
        elif upper == "Q":
            cx, cy, nx, ny = values
            control = (x + cx, y + cy) if relative else (cx, cy)
            target = (x + nx, y + ny) if relative else (nx, ny)
            control1 = (x + (control[0] - x) * 2 / 3, y + (control[1] - y) * 2 / 3)
            control2 = (target[0] + (control[0] - target[0]) * 2 / 3, target[1] + (control[1] - target[1]) * 2 / 3)
            commands.append(("C", (control1, control2, target)))
            quadratic_control, cubic_control, current = control, None, target
        elif upper == "T":
            nx, ny = values
            control = (
                (2 * x - quadratic_control[0], 2 * y - quadratic_control[1])
                if quadratic_control
                else current
            )
            target = (x + nx, y + ny) if relative else (nx, ny)
            control1 = (x + (control[0] - x) * 2 / 3, y + (control[1] - y) * 2 / 3)
            control2 = (target[0] + (control[0] - target[0]) * 2 / 3, target[1] + (control[1] - target[1]) * 2 / 3)
            commands.append(("C", (control1, control2, target)))
            quadratic_control, cubic_control, current = control, None, target
        if upper not in {"C", "S"}:
            cubic_control = None
        if upper not in {"Q", "T"}:
            quadratic_control = None
    return commands


def _transform_commands(commands: list[Command], matrix: Matrix) -> list[Command]:
    result: list[Command] = []
    for command, points in commands:
        result.append((command, tuple(_point(matrix, point) for point in points)))
    return result


def _record(record_type: int, payload: bytes = b"") -> bytes:
    size = 8 + len(payload)
    padding = (-size) % 4
    return struct.pack("<II", record_type, size + padding) + payload + b"\0" * padding


def _rect_payload(width: int, height: int) -> bytes:
    return struct.pack("<iiii", 0, 0, width, height)


def _path_records(commands: list[Command], width: int, height: int, fill: bool, stroke: bool) -> bytes:
    records = [_record(59)]
    for command, points in commands:
        if command == "M":
            records.append(_record(27, struct.pack("<ii", round(points[0][0]), round(points[0][1]))))
        elif command == "L":
            records.append(_record(54, struct.pack("<ii", round(points[0][0]), round(points[0][1]))))
        elif command == "C":
            payload = _rect_payload(width, height) + struct.pack("<I", 3)
            payload += struct.pack("<iiiiii", *(round(value) for point in points for value in point))
            records.append(_record(5, payload))
        elif command == "Z":
            records.append(_record(61))
    records.append(_record(60))
    if fill and stroke:
        records.append(_record(63, _rect_payload(width, height)))
    elif fill:
        records.append(_record(62, _rect_payload(width, height)))
    elif stroke:
        records.append(_record(64, _rect_payload(width, height)))
    return b"".join(records)


class NativeEmfConverter:
    """Write the MicroTeX SVG subset directly as an EMF file."""

    name = "native_emf"

    def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
        try:
            root = ElementTree.parse(svg_path).getroot()
            return self._convert(root, Path(emf_path))
        except NativeEmfError:
            raise
        except (ElementTree.ParseError, OSError, ValueError, struct.error) as exc:
            raise NativeEmfError(f"cannot parse MicroTeX SVG: {exc}") from exc

    def _convert(self, root: ElementTree.Element, output_path: Path) -> tuple[float, float]:
        if _local(root.tag) != "svg":
            raise NativeEmfError("SVG root element is missing")
        view_box = _numbers(root.get("viewBox", ""))
        if len(view_box) == 4 and view_box[2] > 0 and view_box[3] > 0:
            min_x, min_y, view_width, view_height = view_box
        else:
            min_x = min_y = 0.0
            view_width = _css_px(root.get("width", "0"), "width")
            view_height = _css_px(root.get("height", "0"), "height")
        width_px = _css_px(root.get("width", str(view_width)), "width")
        height_px = _css_px(root.get("height", str(view_height)), "height")
        if width_px <= 0 or height_px <= 0 or view_width <= 0 or view_height <= 0:
            raise NativeEmfError("SVG has invalid dimensions")
        logical_width = max(1, round(width_px * _EMF_UNITS_PER_PX))
        logical_height = max(1, round(height_px * _EMF_UNITS_PER_PX))
        base = (
            logical_width / view_width,
            0.0,
            0.0,
            logical_height / view_height,
            -min_x * logical_width / view_width,
            -min_y * logical_height / view_height,
        )
        ids = {element.get("id"): element for element in root.iter() if element.get("id")}
        records: list[bytes] = [
            _record(17, struct.pack("<i", 8)),
            _record(9, struct.pack("<ii", logical_width, logical_height)),
            _record(11, struct.pack("<ii", logical_width, logical_height)),
            _record(35, struct.pack("<6f", 1 / _EMF_UNITS_PER_PX, 0.0, 0.0, 1 / _EMF_UNITS_PER_PX, 0.0, 0.0)),
            _record(18, struct.pack("<I", 1)),
            _record(19, struct.pack("<I", 2)),
            _record(20, struct.pack("<I", 13)),
            _record(24, struct.pack("<I", 0)),
        ]
        handles: dict[tuple[str, int, int], int] = {}
        next_handle = 1
        drawn = False

        def handle(kind: str, color: int, width: int = 0) -> int:
            nonlocal next_handle
            key = (kind, color, width)
            if key in handles:
                return handles[key]
            handle_value = next_handle
            next_handle += 1
            if kind == "pen":
                payload = struct.pack("<IIiiI", handle_value, 0, width, 0, color)
                records.append(_record(38, payload))
            else:
                records.append(_record(39, struct.pack("<IIII", handle_value, 0, color, 0)))
            handles[key] = handle_value
            return handle_value

        def emit(commands: list[Command], style: _Style, matrix: Matrix) -> None:
            nonlocal drawn
            fill = style.fill is not None and style.fill_opacity > 0
            stroke = style.stroke is not None and style.stroke_opacity > 0 and style.stroke_width > 0
            if not fill and not stroke:
                return
            transformed = _transform_commands(commands, matrix)
            pen = None
            brush = None
            if fill:
                brush = handle("brush", style.fill or 0)
                records.append(_record(37, struct.pack("<I", brush)))
            if stroke:
                scale_x = math.hypot(matrix[0], matrix[1])
                scale_y = math.hypot(matrix[2], matrix[3])
                width = max(1, round(style.stroke_width * (scale_x + scale_y) / 2))
                pen = handle("pen", style.stroke or 0, width)
                records.append(_record(37, struct.pack("<I", pen)))
            records.append(_path_records(transformed, logical_width, logical_height, fill, stroke))
            drawn = True

        def walk(element: ElementTree.Element, matrix: Matrix, style: _Style, stack: tuple[str, ...] = ()) -> None:
            tag = _local(element.tag)
            if tag in {"defs", "title", "desc", "metadata", "style"}:
                return
            current_matrix = _multiply(matrix, _transform(element.get("transform")))
            current_style = style.merged(_style_values(element))
            if tag == "use":
                href = element.get(f"{{{_XLINK}}}href") or element.get("href", "")
                if not href.startswith("#") or href[1:] not in ids:
                    raise NativeEmfError(f"unsupported SVG use reference: {href!r}")
                key = href[1:]
                if key in stack:
                    raise NativeEmfError(f"recursive SVG use reference: {key}")
                x = _float(element.get("x", "0"), "use x")
                y = _float(element.get("y", "0"), "use y")
                use_matrix = _multiply(current_matrix, (1.0, 0.0, 0.0, 1.0, x, y))
                walk(ids[key], use_matrix, current_style, stack + (key,))
                return
            if tag == "path":
                emit(_parse_path(element.get("d", "")), current_style, current_matrix)
                return
            if tag in {"rect", "line", "polyline", "polygon"}:
                commands = _primitive_commands(element, tag)
                emit(commands, current_style, current_matrix)
                return
            if tag not in {"svg", "g"}:
                raise NativeEmfError(f"unsupported SVG element: {tag}")
            for child in element:
                walk(child, current_matrix, current_style, stack)

        walk(root, base, _Style())
        if not drawn:
            raise NativeEmfError("SVG contains no drawable paths")
        records.extend(_record(40, struct.pack("<I", handle_value)) for handle_value in handles.values())
        eof = _record(14, struct.pack("<IIII", 0, 0, 0, 20))
        frame_width = width_px * 72.0 / 96.0
        frame_height = height_px * 72.0 / 96.0
        header = _header(
            logical_width,
            logical_height,
            frame_width,
            frame_height,
            len(records) + 1,
            108 + sum(len(record) for record in records) + len(eof),
            next_handle,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(header + b"".join(records) + eof)
        try:
            return emf_size_points(output_path)
        except (OSError, ValueError) as exc:
            raise NativeEmfError(f"Native EMF validation failed: {exc}") from exc


def _header(width: int, height: int, width_pt: float, height_pt: float, records: int, size: int, handles: int) -> bytes:
    data = bytearray(108)
    struct.pack_into("<II", data, 0, 1, 108)
    struct.pack_into("<iiii", data, 8, 0, 0, width, height)
    frame_width = max(1, round(width_pt / 72.0 * 25.4 * 100))
    frame_height = max(1, round(height_pt / 72.0 * 25.4 * 100))
    struct.pack_into("<iiii", data, 24, 0, 0, frame_width, frame_height)
    struct.pack_into("<IIIIHHIII", data, 40, 0x464D4520, 0x00010000, size, records, handles, 0, 0, 0, 0)
    struct.pack_into("<IIII", data, 72, max(1, round(width_pt / 72 * 96)), max(1, round(height_pt / 72 * 96)), max(1, round(width_pt / 72 * 25.4)), max(1, round(height_pt / 72 * 25.4)))
    struct.pack_into("<IIIii", data, 88, 0, 0, 0, max(1, round(width_pt / 72 * 25400)), max(1, round(height_pt / 72 * 25400)))
    return bytes(data)


def _primitive_commands(element: ElementTree.Element, tag: str) -> list[Command]:
    if tag == "rect":
        x = _float(element.get("x", "0"), "rect x")
        y = _float(element.get("y", "0"), "rect y")
        width = _float(element.get("width", "0"), "rect width")
        height = _float(element.get("height", "0"), "rect height")
        if width <= 0 or height <= 0:
            raise NativeEmfError("SVG rect has invalid dimensions")
        points = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
    elif tag == "line":
        return [("M", ((_float(element.get("x1", "0"), "line x1"), _float(element.get("y1", "0"), "line y1")),)), ("L", ((_float(element.get("x2", "0"), "line x2"), _float(element.get("y2", "0"), "line y2")),))]
    else:
        values = _numbers(element.get("points", ""))
        if len(values) < 4 or len(values) % 2:
            raise NativeEmfError(f"invalid SVG {tag} points")
        points = list(zip(values[::2], values[1::2]))
    return [("M", (points[0],))] + [("L", (point,)) for point in points[1:]] + ([ ("Z", ()) ] if tag == "polygon" or tag == "rect" else [])


def _numbers(value: str) -> list[float]:
    return [float(item) for item in re.findall(_NUMBER, value)]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]
