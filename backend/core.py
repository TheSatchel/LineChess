import math
import uuid
from dataclasses import dataclass, field
from fractions import Fraction


@dataclass(frozen=True)
class Point:
    x: int
    y: int

    def to_dict(self):
        return {"x": self.x, "y": self.y}

    def is_grid_point(self):
        # 浏览器能准确表示的整数格点。
        return all(type(v) is int and abs(v) <= 2**53 - 1 for v in (self.x, self.y))


def orientation(a, b, c):
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


@dataclass(frozen=True)
class LineSegment:
    start: Point
    end: Point
    color: str
    owner_id: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def length(self):
        return math.hypot(self.end.x - self.start.x, self.end.y - self.start.y)

    def to_dict(self):
        return {
            "start": self.start.to_dict(),
            "end": self.end.to_dict(),
            "color": self.color,
            "owner_id": self.owner_id,
            "id": self.id,
        }

    def crossing_position(self, other):
        """返回严格交点沿本线从起点到终点的位置比例。"""
        a, b = self.start, self.end
        c, d = other.start, other.end
        side_c, side_d = orientation(a, b, c), orientation(a, b, d)
        side_a, side_b = orientation(c, d, a), orientation(c, d, b)
        if side_c * side_d >= 0 or side_a * side_b >= 0:
            return None
        return Fraction(side_a, side_a - side_b)

    def intersects(self, other):
        """两条线的内部严格交叉时返回交点，触及端点不吃线。"""
        t = self.crossing_position(other)
        if t is not None:
            return Point(
                float(self.start.x + t * (self.end.x - self.start.x)),
                float(self.start.y + t * (self.end.y - self.start.y)),
            )

    def overlaps(self, other):
        """同一条直线上的公共部分有长度时，不能落子。"""
        a, b = self.start, self.end
        c, d = other.start, other.end
        if orientation(a, b, c) != 0 or orientation(a, b, d) != 0:
            return False
        if a.x != b.x:
            first, second = sorted((a.x, b.x)), sorted((c.x, d.x))
        else:
            first, second = sorted((a.y, b.y)), sorted((c.y, d.y))
        return max(first[0], second[0]) < min(first[1], second[1])
