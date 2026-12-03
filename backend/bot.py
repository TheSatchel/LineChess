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

    last_end = room.players[player_id].last_line_end
    starts = [last_end] if last_end is not None else [
        Point(target.x + dx, target.y + dy) for dx, dy in DIRECTIONS
    ]
    best = None
    best_score = None
    for start in starts:
        for step in (1, 2, 3):
            for dx, dy in DIRECTIONS:
                end = Point(start.x + step * dx, start.y + step * dy)
                line, captured, _ = room.preview_line(player_id, start, end)
                if line is None:
                    continue
                eaten = {old.id for old in captured}
                survivors = [old for old in own_lines if old.id not in eaten]
                score = (
                    longest_chain([*survivors, line]),
                    sum(old.owner_id != player_id for old in captured),
                    -((end.x - target.x) ** 2 + (end.y - target.y) ** 2),
                    -step,
                )
                if best_score is None or score > best_score:
                    best, best_score = (start, end), score
    if best is not None:
        return best

    # 常用方向都被挡住时，从线尾向盘内换一个坡度。
    start = last_end if last_end is not None else Point(0, 0)
    dx = -1 if start.x > 0 else 1
    dy = -1 if start.y > 0 else 1
    for step in range(1, len(room.lines) + 2):
        end = Point(start.x + dx, start.y + dy * step)
        line, _, _ = room.preview_line(player_id, start, end)
        if line is not None:
            return start, end
    return None
