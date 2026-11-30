"""Source-guided geometry primitives from PDFCraft's pinned `pdfcraft-geom` crate.

PDF page coordinates use bottom-left origin and y-up; `order_quad` consumes y-down display
coordinates. Projective math uses Python floats (IEEE-754 binary64), while `PageRect` and
`usable_quads` explicitly preserve the upstream binary32 normalization behavior.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum
from typing import cast

type Point = tuple[float, float]


def _as_f32(value: float) -> float:
    """Round a Python float to binary32 like Rust's `as f32` conversion."""
    try:
        return cast(float, struct.unpack("!f", struct.pack("!f", value))[0])
    except OverflowError:
        return math.copysign(math.inf, value)


def _f32_min(first: float, second: float) -> float:
    """Match Rust `f32::min`, which returns the numeric operand when only one is NaN."""
    if math.isnan(first):
        return second
    if math.isnan(second):
        return first
    if first == second == 0.0:
        return -0.0 if math.copysign(1.0, first) < 0 or math.copysign(1.0, second) < 0 else 0.0
    return min(first, second)


def _f32_max(first: float, second: float) -> float:
    """Match Rust `f32::max`, including NaN and signed-zero behavior."""
    if math.isnan(first):
        return second
    if math.isnan(second):
        return first
    if first == second == 0.0:
        return 0.0 if math.copysign(1.0, first) > 0 or math.copysign(1.0, second) > 0 else -0.0
    return max(first, second)


@dataclass(frozen=True, slots=True)
class PageRect:
    """Normalized axis-aligned rectangle in PDF user-space points."""

    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0

    @classmethod
    def new(cls, x0: float, y0: float, x1: float, y1: float) -> PageRect:
        """Normalize coordinates and store values at the upstream binary32 precision."""
        x0, y0, x1, y1 = (_as_f32(v) for v in (x0, y0, x1, y1))
        return cls(_f32_min(x0, x1), _f32_min(y0, y1), _f32_max(x0, x1), _f32_max(y0, y1))

    @property
    def width(self) -> float:
        return _as_f32(self.x1 - self.x0)

    @property
    def height(self) -> float:
        return _as_f32(self.y1 - self.y0)


class Rotation(IntEnum):
    """Quarter-turn page rotation, normalized like PDF `/Rotate`."""

    R0 = 0
    R90 = 90
    R180 = 180
    R270 = 270

    @classmethod
    def from_degrees(cls, degrees: int) -> Rotation:
        """Normalize signed or arbitrarily large degrees to a quarter turn."""
        normalized = degrees % 360
        return cls(normalized) if normalized in (90, 180, 270) else cls.R0

    @property
    def swaps_axes(self) -> bool:
        return self in (Rotation.R90, Rotation.R270)


@dataclass(frozen=True, slots=True)
class Homography:
    """Row-major 3×3 projective transform normalized to a final coefficient of 1."""

    coefficients: tuple[float, float, float, float, float, float, float, float, float]

    @classmethod
    def from_points(
        cls, source: tuple[Point, Point, Point, Point], target: tuple[Point, Point, Point, Point]
    ) -> Homography | None:
        """Build a transform mapping four point pairs, or return None if degenerate."""
        if any(not math.isfinite(value) for point in (*source, *target) for value in point):
            return None

        matrix: list[list[float]] = [[0.0] * 9 for _ in range(8)]
        for index, ((x, y), (u, v)) in enumerate(zip(source, target, strict=True)):
            matrix[2 * index] = [x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u]
            matrix[2 * index + 1] = [0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v]
        solved = _solve8(matrix)
        if solved is None:
            return None
        transform = cls((*solved, 1.0))

        for point, expected in zip(source, target, strict=True):
            actual = transform.apply(point)
            if actual is None:
                return None
            scale = 1.0 + max(abs(expected[0]), abs(expected[1]))
            if abs(actual[0] - expected[0]) > 1e-6 * scale or abs(actual[1] - expected[1]) > 1e-6 * scale:
                return None
        return transform

    def apply(self, point: Point) -> Point | None:
        """Map a point, or return None when its image is non-finite or at infinity."""
        x, y = point
        h = self.coefficients
        w = h[6] * x + h[7] * y + h[8]
        if not math.isfinite(w) or abs(w) < 1e-12:
            return None
        u = (h[0] * x + h[1] * y + h[2]) / w
        v = (h[3] * x + h[4] * y + h[5]) / w
        return (u, v) if math.isfinite(u) and math.isfinite(v) else None


def _solve8(matrix: list[list[float]]) -> tuple[float, float, float, float, float, float, float, float] | None:
    """Gauss-Jordan elimination with max-absolute partial pivoting."""
    for column in range(8):
        pivot = max(range(column, 8), key=lambda row: abs(matrix[row][column]))
        if abs(matrix[pivot][column]) < 1e-12:
            return None
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        pivot_row = matrix[column].copy()
        for row_index, row in enumerate(matrix):
            if row_index == column:
                continue
            factor = row[column] / pivot_row[column]
            if factor != 0.0:
                for item_index in range(9):
                    row[item_index] -= factor * pivot_row[item_index]

    result: list[float] = []
    for index, row in enumerate(matrix):
        value = row[8] / row[index]
        if not math.isfinite(value):
            return None
        result.append(value)
    return tuple(result)  # type: ignore[return-value]


def _bounds(points: tuple[Point, ...]) -> tuple[float, float, float, float] | None:
    if not points or any(not math.isfinite(value) for point in points for value in point):
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def order_quad(points: tuple[Point, Point, Point, Point]) -> tuple[Point, Point, Point, Point] | None:
    """Order a convex y-down quadrilateral as top-left, top-right, bottom-right, bottom-left."""
    limits = _bounds(points)
    if limits is None:
        return None
    min_x, min_y, max_x, max_y = limits
    span, rise = max_x - min_x, max_y - min_y
    size = max(span, rise)
    if span <= 0.0 or rise <= 0.0 or not math.isfinite(size):
        return None

    def normalize(point: Point) -> Point:
        return ((point[0] - min_x) / size, (point[1] - min_y) / size)

    normalized = [normalize(point) for point in points]
    center_x = sum(point[0] for point in normalized) / 4.0
    center_y = sum(point[1] for point in normalized) / 4.0
    ordered = sorted(
        points,
        key=lambda point: math.atan2(normalize(point)[1] - center_y, normalize(point)[0] - center_x),
    )

    def score(index: int) -> float:
        top_left, top_right, bottom_left = ordered[index], ordered[(index + 1) % 4], ordered[(index + 3) % 4]
        return (top_left[0] - min_x + bottom_left[0] - min_x) / span + (
            top_left[1] - min_y + top_right[1] - min_y
        ) / rise

    first = min(range(4), key=score)
    ordered = ordered[first:] + ordered[:first]
    nq = [normalize(point) for point in ordered]

    def cross(origin: Point, a: Point, b: Point) -> float:
        return (a[0] - origin[0]) * (b[1] - origin[1]) - (a[1] - origin[1]) * (b[0] - origin[0])

    turns = [cross(nq[index], nq[(index + 1) % 4], nq[(index + 2) % 4]) for index in range(4)]
    area = sum(turns) / 2.0
    if all(turn > 1e-9 for turn in turns) and area > 1e-6:
        return tuple(ordered)  # type: ignore[return-value]
    return None


def usable_quads(
    entries: Iterable[float | None],
) -> list[tuple[float, float, float, float, float, float, float, float]]:
    """Return complete finite quadrilaterals rounded to binary32; discard invalid groups/tails."""
    values = list(entries)
    quads: list[tuple[float, float, float, float, float, float, float, float]] = []
    for start in range(0, len(values) - 7, 8):
        group = values[start : start + 8]
        if any(value is None for value in group):
            continue
        rounded = tuple(_as_f32(value) for value in group if value is not None)
        if len(rounded) == 8 and all(math.isfinite(value) for value in rounded):
            quads.append(rounded)
    return quads
