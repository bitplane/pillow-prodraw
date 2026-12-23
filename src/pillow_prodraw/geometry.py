"""Turns curves and strokes into polygons, following PostScript's rules."""

import itertools
import math

MITER_LIMIT = 10
MAX_SEGMENTS = 500


def flatten_curve(p0, p1, p2, p3, tolerance):
    """Points along a cubic after p0, straying no further than the tolerance."""
    if p1 == p0 and p2 == p3:
        return [p3]
    bend = max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]) for a, b, c in ((p0, p1, p2), (p1, p2, p3)))
    count = min(MAX_SEGMENTS, max(1, math.ceil(math.sqrt(0.75 * bend / tolerance))))
    points = []
    for step in range(1, count):
        t = step / count
        u = 1 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        points.append(
            (
                a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1],
            )
        )
    points.append(p3)
    return points


def ellipse_points(centre, radii, angle, tolerance):
    radius = max(*radii, tolerance)
    count = min(MAX_SEGMENTS, max(12, math.ceil(math.pi / math.acos(max(0.0, 1 - tolerance / radius)))))
    cos, sin = math.cos(angle), math.sin(angle)
    points = []
    for step in range(count):
        turn = 2 * math.pi * step / count
        x, y = radii[0] * math.cos(turn), radii[1] * math.sin(turn)
        points.append((centre[0] + x * cos - y * sin, centre[1] + x * sin + y * cos))
    return points


def length(points):
    return sum(math.dist(start, end) for start, end in itertools.pairwise(points))


def split_dashes(points, closed, pattern):
    """The runs of a line that a dash pattern leaves drawn."""
    points = points + points[:1] if closed else points
    runs = []
    index, left, drawn = 0, pattern[0], True
    run = [points[0]]
    for start, end in itertools.pairwise(points):
        distance = math.dist(start, end)
        done = 0.0
        while distance - done > left:
            done += left
            t = done / distance
            cut = (start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)
            if drawn:
                runs.append([*run, cut])
            run = [cut]
            drawn = not drawn
            index = (index + 1) % len(pattern)
            left = pattern[index]
        left -= distance - done
        run.append(end)
    if drawn and len(run) > 1:
        runs.append(run)
    return runs


def stroke(points, closed, width, *, join="miter", round_caps=False, tolerance=1.0):
    """Polygons that together cover a stroked line."""
    points = [point for i, point in enumerate(points) if i == 0 or point != points[i - 1]]
    if closed and len(points) > 1 and points[0] == points[-1]:
        points.pop()
    half = width / 2
    if len(points) < 2:
        return [ellipse_points(points[0], (half, half), 0, tolerance)] if points and round_caps else []

    ends = points + points[:1] if closed else points
    normals = []
    polygons = []
    for (x0, y0), (x1, y1) in itertools.pairwise(ends):
        distance = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / distance * half, (x1 - x0) / distance * half
        normals.append((nx, ny))
        polygons.append([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])

    corners = range(len(points)) if closed else range(1, len(points) - 1)
    for i in corners:
        polygons.extend(_join(points[i], normals[i - 1], normals[i], half, join, tolerance))
    if round_caps and not closed:
        polygons.extend(ellipse_points(end, (half, half), 0, tolerance) for end in (points[0], points[-1]))
    return polygons


def _join(point, before, after, half, join, tolerance):
    x, y = point
    cross = before[0] * after[1] - before[1] * after[0]
    dot = before[0] * after[0] + before[1] * after[1]
    if abs(cross) < 1e-9 * half * half and dot > 0:
        return []
    if join == "round":
        return [ellipse_points(point, (half, half), 0, tolerance)]
    side = -1 if cross > 0 else 1  # the outside of the turn
    a = (x + side * before[0], y + side * before[1])
    b = (x + side * after[0], y + side * after[1])
    # The miter's length over the width is 1 / cos(half the turn).
    cos_squared = (1 + dot / (half * half)) / 2
    if join == "miter" and cos_squared * MITER_LIMIT**2 >= 1:
        scale = side / (2 * cos_squared)
        tip = (x + (before[0] + after[0]) * scale, y + (before[1] + after[1]) * scale)
        return [[point, a, tip, b]]
    return [[point, a, b]]
