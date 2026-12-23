"""Draws objects the way Professional Draw prints it.

This follows PDraw 3.03's PostScript output and the prologue it sends: even-odd
fills, stepped gradients, and lines only where they have a width.
"""

import itertools
import math
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw

from pillow_prodraw import clip as model
from pillow_prodraw import geometry

PAPER = (255, 255, 255)
SUPERSAMPLE = 4
BAND_PIXELS = 1 << 24  # supersampled pixels to hold at once
MEASURE_TOLERANCE = model.UNITS_PER_INCH / 1000
MAX_STEPS = 256
MAX_DASHES = 20000  # in one contour: only a damaged file needs more


@dataclass
class Contour:
    points: list
    closed: bool


@dataclass
class Fill:
    contours: list
    colour: tuple
    gradient: model.Gradient | None
    bounds: tuple


@dataclass
class Stroke:
    polygons: list
    colour: tuple


def shapes(objects):
    """Group the contours of each compound object, such as a letter's."""
    group = []
    for item in objects:
        compound = item.flags & model.COMPOUND
        if group and (not compound or item.flags & model.COMPOUND_START):
            yield group
            group = []
        group.append(item)
        if not compound or item.flags & model.COMPOUND_END:
            yield group
            group = []
    if group:
        yield group


def _contours(item, tolerance):
    """The object's outline, as one contour or one per segment for SEPARATE lines."""
    shape = item.shape
    left, top = item.bounds[:2]
    if isinstance(shape, model.Ellipse):
        centre = (shape.centre[0] + left, shape.centre[1] + top)
        outline = Contour(geometry.ellipse_points(centre, shape.radii, shape.angle, tolerance), True)
        return outline, [outline]
    if isinstance(shape, model.Grid):
        corners = [(x + left, y + top) for x, y in shape.corners]
        outline = Contour(corners, True)
        sides = [Contour([corners[i], corners[(i + 1) % 4]], False) for i in range(4)]
        return outline, sides if item.line_style == model.SEPARATE else [outline]
    knots = [[(x + left, y + top) for x, y in knot] for knot in shape.knots]
    segments = [
        [start[0], *geometry.flatten_curve(start[0], start[2], end[1], end[0], tolerance)]
        for start, end in itertools.pairwise(knots)
    ]
    points = [knots[0][0]] if knots else []
    for segment in segments:
        points.extend(segment[1:])
    outline = Contour(points, bool(item.flags & model.CLOSED))
    if item.line_style == model.SEPARATE:
        return outline, [Contour(segment, False) for segment in segments]
    return outline, [outline]


def _grid_lines(item):
    left, top = item.bounds[:2]
    a, b, c, d = [(x + left, y + top) for x, y in item.shape.corners]

    def between(start, end, t):
        return (start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)

    for count, first, second in (
        (item.shape.rows, (a, d), (b, c)),
        (item.shape.columns, (a, b), (d, c)),
    ):
        for i in range(1, count - 1):
            t = i / (count - 1)
            yield Contour([between(*first, t), between(*second, t)], False)


def _dash_pattern(item, tolerance):
    pattern = []
    for on, off in zip(item.dashes[::2], item.dashes[1::2], strict=True):
        if on <= 0:
            break
        pattern += [on, max(0, off)]
    # Dashes too small to see are a solid line, and slow to draw.
    return pattern if sum(pattern) > tolerance else []


def _strokes(item, contours, tolerance):
    style = {model.ROUND: "round", model.BEVEL: "bevel"}.get(item.line_style, "miter")
    pattern = _dash_pattern(item, tolerance)
    for contour in contours:
        runs = [(contour.points, contour.closed)]
        if pattern and 1 < len(contour.points) and geometry.length(contour.points) < MAX_DASHES * sum(pattern):
            runs = [(run, False) for run in geometry.split_dashes(contour.points, contour.closed, pattern)]
        for points, closed in runs:
            yield from geometry.stroke(
                points,
                closed,
                item.line_width,
                join=style,
                round_caps=item.line_style == model.ROUND,
                tolerance=tolerance,
            )


def _paint(objects, tolerance):
    """The fills and strokes that make up a drawing, in order."""
    for group in shapes(objects):
        # A compound object is painted as its first contour is.
        first = group[0]
        outlines, lines = [], []
        for item in group:
            outline, segments = _contours(item, tolerance)
            outlines.append(outline)
            lines.extend(segments)
            if isinstance(item.shape, model.Grid):
                lines.extend(_grid_lines(item))
        if first.fill != model.NO_FILL:
            boxes = [item.bounds for item in group]
            bounds = (*(min(box[i] for box in boxes) for i in (0, 1)), *(max(box[i] for box in boxes) for i in (2, 3)))
            yield Fill(outlines, first.fill_colour, first.gradient, bounds)
        if first.line_width:
            yield Stroke(list(_strokes(first, lines, tolerance)), first.line_colour)


def measure(objects):
    """The bounds of the ink, in file units, or None if there isn't any."""
    xs, ys = [], []
    for paint in _paint(objects, MEASURE_TOLERANCE):
        polygons = paint.polygons if isinstance(paint, Stroke) else [contour.points for contour in paint.contours]
        for polygon in polygons:
            xs.extend(point[0] for point in polygon)
            ys.extend(point[1] for point in polygon)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def render(objects, bounds, size):
    """Draw an area of a drawing onto white paper of a given size in pixels."""
    width, height = size
    scale = (
        width * SUPERSAMPLE / max(1, bounds[2] - bounds[0]),
        height * SUPERSAMPLE / max(1, bounds[3] - bounds[1]),
    )
    paints = list(_paint(objects, 0.25 / max(scale)))
    image = Image.new("RGB", size, PAPER)
    rows = max(1, BAND_PIXELS // (width * SUPERSAMPLE * SUPERSAMPLE))
    for top in range(0, height, rows):
        band_height = min(rows, height - top)
        canvas = Image.new("RGB", (width * SUPERSAMPLE, band_height * SUPERSAMPLE), PAPER)
        # Pillow puts whole coordinates at pixel centres.
        shift = (-bounds[0] * scale[0] - 0.5, -bounds[1] * scale[1] - top * SUPERSAMPLE - 0.5)
        band = _Band(canvas, scale, shift)
        for paint in paints:
            band.stroke(paint) if isinstance(paint, Stroke) else band.fill(paint)
        image.paste(canvas.reduce(SUPERSAMPLE), (0, top))
    return image


class _Band:
    def __init__(self, canvas, scale, shift):
        self.canvas = canvas
        self.draw = ImageDraw.Draw(canvas)
        self.scale = scale
        self.shift = shift

    def place(self, points):
        (sx, sy), (dx, dy) = self.scale, self.shift
        return [(x * sx + dx, y * sy + dy) for x, y in points]

    def visible(self, points):
        """The pixels these points could touch, or None if they're elsewhere."""
        xs, ys = zip(*points, strict=True)
        box = (
            max(0, math.floor(min(xs)) - 1),
            max(0, math.floor(min(ys)) - 1),
            min(self.canvas.width, math.ceil(max(xs)) + 2),
            min(self.canvas.height, math.ceil(max(ys)) + 2),
        )
        return box if box[0] < box[2] and box[1] < box[3] else None

    def stroke(self, paint):
        for polygon in paint.polygons:
            points = self.place(polygon)
            if self.visible(points):
                self.draw.polygon(points, fill=paint.colour)

    def fill(self, paint):
        contours = [self.place(contour.points) for contour in paint.contours if len(contour.points) > 2]
        if not contours:
            return
        box = self.visible([point for contour in contours for point in contour])
        if box is None:
            return
        if len(contours) == 1 and paint.gradient is None:
            self.draw.polygon(contours[0], fill=paint.colour)
            return
        size = (box[2] - box[0], box[3] - box[1])
        mask = Image.new("1", size)
        for contour in contours:
            layer = Image.new("1", size)
            ImageDraw.Draw(layer).polygon([(x - box[0], y - box[1]) for x, y in contour], fill=1)
            mask = ImageChops.logical_xor(mask, layer)
        if paint.gradient is None:
            self.canvas.paste(paint.colour, box, mask)
            return
        blend = self.canvas.crop(box)
        draw = ImageDraw.Draw(blend)
        for polygon, colour in gradient_steps(paint, 0.25 / max(self.scale)):
            draw.polygon([(x - box[0], y - box[1]) for x, y in self.place(polygon)], fill=colour)
        self.canvas.paste(blend, box, mask)


def gradient_steps(paint, tolerance):
    """The bands of flat colour that make up a gradient, in painting order."""
    gradient = paint.gradient
    left, top, right, bottom = paint.bounds
    width, height = right - left, bottom - top
    steps = min(MAX_STEPS, max(1, gradient.steps))
    start, end = paint.colour, gradient.colour

    def colour(step):
        t = step / (steps - 1) if steps > 1 else 0
        return tuple(round(a + (b - a) * t) for a, b in zip(start, end, strict=True))

    if gradient.kind == model.RADIAL:
        centre = (left + (gradient.centre[0] + 1) * width / 2, top + (gradient.centre[1] + 1) * height / 2)
        radius = max(
            math.dist(centre, corner) for corner in ((left, top), (right, top), (left, bottom), (right, bottom))
        )
        for step in range(steps):
            ring = radius * (1 - step / steps)
            yield geometry.ellipse_points(centre, (ring, ring), 0, tolerance), colour(step)
        return

    angle = gradient.angle
    if 135 < angle <= 315:
        start, end = end, start
        angle -= 180
    elif angle > 315:
        angle -= 360
    if 45 < angle <= 135:
        # Bands run up the page from the bottom edge.
        lean = width / math.tan(math.radians(angle))
        near, far = (0, lean) if angle <= 90 else (-lean, 0)
        depth = (height + abs(lean)) / steps
        for step in range(steps):
            y0, y1 = bottom + near - step * depth, bottom + far - step * depth
            yield [(left, y0), (left, y0 - depth), (right, y1 - depth), (right, y1)], colour(step)
    else:
        # Bands run from the left edge.
        lean = height * math.tan(math.radians(angle))
        near, far = (-lean, 0) if angle > 0 else (0, lean)
        depth = (width + abs(lean)) / steps
        for step in range(steps):
            x0, x1 = left + near + step * depth, left + far + step * depth
            yield [(x0, top), (x0 + depth, top), (x1 + depth, bottom), (x1, bottom)], colour(step)
