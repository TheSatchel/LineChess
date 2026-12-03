from backend.core import Point
from backend.rules.chains import longest_chain


DIRECTIONS = ((1, 0), (1, 1), (0, 1), (-1, 1),
              (-1, 0), (-1, -1), (0, -1), (1, -1))


def choose_move(room, player_id):
    """在附近试几笔，优先接长自己的线，其次吃掉对手的线。"""
    own_lines = [line for line in room.lines.values() if line.owner_id == player_id]
    target = Point(0, 0)
    for line in reversed(room.lines.values()):
        if line.owner_id != player_id:
            target = Point((line.start.x + line.end.x) // 2, (line.start.y + line.end.y) // 2)
            break

    player = room.players[player_id]
    last_end = player.last_line_end
    starts = [last_end] if last_end is not None else [
        Point(target.x + dx, target.y + dy) for dx, dy in DIRECTIONS
    ]
    best = None
    best_score = None
    for start in starts:
        for step in sorted({1, 2, 3, player.stroke_limit}):
            for dx, dy in DIRECTIONS:
                end = Point(start.x + step * dx, start.y + step * dy)
                line, captured, _ = room.preview_line(player_id, start, end)
                if line is None:
                    continue
                score = (
                    longest_chain([*own_lines, line]),
                    len(captured),
                    -((end.x - target.x) ** 2 + (end.y - target.y) ** 2),
                    -step,
                )
                if best_score is None or score > best_score:
                    best, best_score = (start, end), score
    if best is not None:
        return best

    if last_end is not None:
        end = room.open_end(player_id)
        return (last_end, end) if end is not None else None

    # 每条旧线至多挡住一个水平高度，首笔可另选高度。
    for y in range(len(room.lines) + 1):
        start, end = Point(0, y), Point(1, y)
        line, _, _ = room.preview_line(player_id, start, end)
        if line is not None:
            return start, end
    return None
