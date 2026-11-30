"""Pytest conversion of PDFCraft pdfcraft-geom's 15 inline Rust tests."""

from __future__ import annotations

import math
import struct

from technopdf.pdf.geometry import Homography, PageRect, Rotation, order_quad, usable_quads


def _close(a: tuple[float, float] | None, b: tuple[float, float]) -> bool:
    return a is not None and abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6


def test_rect_normalises() -> None:
    rect = PageRect.new(10.0, 20.0, 0.0, 5.0)
    assert (rect.x0, rect.y0, rect.width, rect.height) == (0.0, 5.0, 10.0, 15.0)


def test_rect_width_and_nan_normalization_keep_f32_semantics() -> None:
    rect = PageRect.new(2.0**-25, 0.0, 1.0, 1.0)
    assert rect.width == 1.0
    nan_rect = PageRect.new(math.nan, 1.0, 2.0, 4.0)
    assert (nan_rect.x0, nan_rect.x1, nan_rect.y0, nan_rect.y1) == (2.0, 2.0, 1.0, 4.0)


def test_rotation_normalises_negative_and_large_values() -> None:
    assert Rotation.from_degrees(-90) is Rotation.R270
    assert Rotation.from_degrees(450) is Rotation.R90
    assert Rotation.R90.swaps_axes


def test_maps_each_corner_onto_its_target() -> None:
    source = ((12.0, 30.0), (410.0, 5.0), (430.0, 610.0), (-4.0, 590.0))
    target = ((0.0, 0.0), (400.0, 0.0), (400.0, 600.0), (0.0, 600.0))
    transform = Homography.from_points(source, target)
    assert transform is not None
    for point, expected in zip(source, target, strict=True):
        assert _close(transform.apply(point), expected)


def test_a_rectangle_onto_itself_is_the_identity() -> None:
    rect = ((0.0, 0.0), (10.0, 0.0), (10.0, 20.0), (0.0, 20.0))
    transform = Homography.from_points(rect, rect)
    assert transform is not None
    assert _close(transform.apply((3.0, 7.0)), (3.0, 7.0))
    narrow = ((0.0, 0.0), (1e10, 0.0), (1e10, 1.0), (0.0, 1.0))
    narrow_transform = Homography.from_points(narrow, narrow)
    assert narrow_transform is not None
    assert _close(narrow_transform.apply((5e9, 0.5)), (5e9, 0.5))


def test_the_inverse_takes_points_back() -> None:
    source = ((50.0, 40.0), (300.0, 70.0), (320.0, 400.0), (30.0, 380.0))
    target = ((0.0, 0.0), (200.0, 0.0), (200.0, 300.0), (0.0, 300.0))
    forward = Homography.from_points(source, target)
    backward = Homography.from_points(target, source)
    assert forward is not None and backward is not None
    point = (120.0, 210.0)
    mapped = forward.apply(point)
    assert mapped is not None and _close(backward.apply(mapped), point)


def test_collinear_or_non_finite_points_have_no_transform() -> None:
    target = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    assert Homography.from_points(((0.0, 0.0), (1.0, 1.0), (2.0, 2.0), (3.0, 3.0)), target) is None
    assert Homography.from_points(target, ((0.0, 0.0), (1.0, 1.0), (2.75, 2.75), (3.0, 3.0))) is None
    assert Homography.from_points(target, ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.0, 1.0))) is None
    assert Homography.from_points(((0.0, 0.0),) * 4, target) is None
    assert Homography.from_points(((math.nan, 0.0), *target[1:]), target) is None
    assert Homography.from_points(((math.inf, 0.0), *target[1:]), target) is None


def test_corners_come_back_in_reading_order_whatever_the_input_order() -> None:
    top_left, top_right, bottom_right, bottom_left = (10.0, 12.0), (200.0, 5.0), (210.0, 300.0), (0.0, 290.0)
    expected = (top_left, top_right, bottom_right, bottom_left)
    for quad in (
        (bottom_right, top_left, bottom_left, top_right),
        (bottom_left, bottom_right, top_right, top_left),
        expected,
        (top_left, bottom_left, bottom_right, top_right),
        (top_right, bottom_left, top_left, bottom_right),
    ):
        assert order_quad(quad) == expected


def test_concave_degenerate_or_non_finite_quads_are_refused() -> None:
    assert order_quad(((0.0, 0.0), (100.0, 0.0), (20.0, 20.0), (0.0, 100.0))) is None
    assert order_quad(((0.0, 0.0), (50.0, 0.0), (100.0, 0.0), (0.0, 100.0))) is None
    assert order_quad(((0.0, 0.0), (100.0, 0.0), (100.0, 0.0), (0.0, 100.0))) is None
    assert order_quad(((0.0, 0.0), (10.0, 0.0), (20.0, 0.0), (30.0, 0.0))) is None
    assert order_quad(((5.0, 5.0),) * 4) is None
    assert order_quad(((math.nan, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))) is None


def test_foreshortened_tilted_and_large_scale_quads_order_correctly() -> None:
    top_left, top_right, bottom_right, bottom_left = (250.0, 300.0), (550.0, 300.0), (800.0, 500.0), (0.0, 500.0)
    assert order_quad((bottom_right, top_left, bottom_left, top_right)) == (
        top_left,
        top_right,
        bottom_right,
        bottom_left,
    )
    top_left, top_right, bottom_right, bottom_left = (20.0, 100.0), (80.0, 10.0), (140.0, 400.0), (80.0, 490.0)
    assert order_quad((top_right, bottom_left, top_left, bottom_right)) == (
        top_left,
        top_right,
        bottom_right,
        bottom_left,
    )
    top_left, top_right, bottom_right, bottom_left = (40.0, 0.0), (100.0, 10.0), (100.0, 200.0), (0.0, 60.0)
    assert order_quad((bottom_left, bottom_right, top_right, top_left)) == (
        top_left,
        top_right,
        bottom_right,
        bottom_left,
    )
    large = 1e160
    top_left, top_right, bottom_right, bottom_left = (0.0, 0.0), (large, 0.0), (large, large), (0.0, large)
    assert order_quad((bottom_left, top_right, bottom_right, top_left)) == (
        top_left,
        top_right,
        bottom_right,
        bottom_left,
    )


_A = (10.0, 20.0, 50.0, 20.0, 10.0, 40.0, 50.0, 40.0)
_B = (60.0, 70.0, 90.0, 70.0, 60.0, 80.0, 90.0, 80.0)


def test_finite_quads_are_all_usable() -> None:
    assert usable_quads((*_A, *_B)) == [_A, _B]
    assert usable_quads(()) == []


def test_an_all_nan_quad_is_unusable() -> None:
    assert usable_quads((math.nan,) * 8) == []


def test_one_non_finite_entry_makes_its_quad_unusable() -> None:
    for bad in (math.nan, math.inf, -math.inf, 1e300):
        quad = list(_A)
        quad[3] = bad
        assert usable_quads((*quad, *_B)) == [_B]


def test_usable_values_come_back_on_the_f32_grid() -> None:
    quad = list(_A)
    quad[0], quad[1] = 67_108_869.0, 0.1
    usable = usable_quads(quad)
    assert len(usable) == 1
    assert usable[0][0] == _as_f32_for_test(67_108_869.0)
    assert usable[0][1] == _as_f32_for_test(0.1)
    assert usable[0][0] != quad[0]


def _as_f32_for_test(value: float) -> float:
    return struct.unpack("!f", struct.pack("!f", value))[0]


def test_a_non_number_drops_its_quad_without_shifting_the_next() -> None:
    entries: list[float | None] = [*_A, *_B]
    entries[2] = None
    assert usable_quads(entries) == [_B]


def test_a_trailing_partial_group_is_dropped() -> None:
    assert usable_quads((*_A, *_B[:4])) == [_A]
