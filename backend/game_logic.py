from collections import deque
from enum import Enum, auto
from math import gcd

from backend.core import LineSegment, Point
from backend.rules import rule_manager
from backend.rules.chains import longest_chain


MIN_STROKE_LENGTH = 3


class RoomState(Enum):
    EMPTY = auto()
    WAITING = auto()
    STARTED = auto()
    FINISHED = auto()


class Player:
    def __init__(self, name: str, player_id: str, color: str, *, is_bot: bool = False):
        self.name = name
        self.id = player_id
        self.color = color
        self.is_bot = is_bot
        self.status = "active"
        self.reset_round()

    def reset_round(self):
        self.last_line_end = None
        self.moves = 0
        self.stroke_limit = MIN_STROKE_LENGTH

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "is_bot": self.is_bot,
            "status": self.status,
            "last_line_end": self.last_line_end.to_dict() if self.last_line_end else None,
            "stroke_limit": self.stroke_limit,
            "moves": self.moves,
        }


class Room:
    def __init__(self, id: str, name: str, rule_id: str, max_players: int,
                 turns_per_player: int = 10):
        self.id = id
        self.name = name
        self.rule = rule_manager.get_rule(rule_id)
        if not self.rule:
            raise ValueError("此玩法不存在。")
        if not 2 <= max_players <= 10:
            raise ValueError("每桌可容纳 2 至 10 人。")
        if turns_per_player < 1:
            raise ValueError("每人至少走一步。")
        self.max_players = max_players
        self.turns_per_player = turns_per_player
        self.players: dict[str, Player] = {}
        self.rematch()

    def rematch(self):
        """清空本局落子，保留已经入座的玩家及其顺序。"""
        self.lines: dict[str, LineSegment] = {}
        self.cut_queue: dict[str, deque[LineSegment]] = {}
        self.turn_cut_sources: deque[str] = deque()
        self.turn_cuts = []
        self.skipped_ids = []
        self.scores = {pid: 0 for pid in self.players}
        for player in self.players.values():
            player.reset_round()
        self.current_turn_index = 0
        self.move_count = 0
        self.winner_ids = []
        self.finish_reason = None
        self.last_move = None
        self._update_seats()

    def _update_seats(self):
        if len(self.players) == self.max_players:
            self.state = RoomState.STARTED
        elif self.players:
            self.state = RoomState.WAITING
        else:
            self.state = RoomState.EMPTY

    def add_player(self, player: Player):
        if player.id in self.players:
            self.players[player.id].status = "active"
            return True, ""
        if len(self.players) >= self.max_players:
            return False, "这个房间已经坐满了。"
        self.players[player.id] = player
        self.scores[player.id] = 0
        self._update_seats()
        return True, ""

    def resize(self, max_players):
        if self.state != RoomState.WAITING:
            return "请在开局前调整座位数。"
        if type(max_players) is not int or not 2 <= max_players <= 10:
            return "座位数请选择 2 至 10 人。"
        if max_players < len(self.players):
            return "座位数不能少于已入座人数，请先移出棋手。"
        self.max_players = max_players
        self._update_seats()
        return None

    def remove_player(self, player_id: str):
        if player_id not in self.players:
            return []
        del self.players[player_id]
        old_lines = list(self.lines)
        self.rematch()
        return old_lines

    def get_current_turn_player_id(self):
        if self.state == RoomState.STARTED:
            return list(self.players)[self.current_turn_index]
        return None

    @property
    def settling_cuts(self):
        return bool(self.turn_cut_sources)

    def preview_line(self, player_id: str, start: Point, end: Point):
        """检查落笔并找出会被吃掉的线段。"""
        if self.state != RoomState.STARTED:
            return None, [], "当前没有进行中的棋局。"
        if any(p.status != "active" for p in self.players.values()):
            return None, [], "有玩家正在重连，请稍候。"
        if self.settling_cuts:
            return None, [], "待切线正在结算，请稍候。"
        if player_id != self.get_current_turn_player_id():
            return None, [], "请等待自己的回合。"
        if not start.is_grid_point() or not end.is_grid_point():
            return None, [], "请在有效的整数格点上落子。"
        if start == end:
            return None, [], "请选择两个不同的格点。"
        player = self.players[player_id]
        if player.last_line_end is not None and start != player.last_line_end:
            return None, [], "请从自己上一笔的终点接着画。"
        if (end.x - start.x) ** 2 + (end.y - start.y) ** 2 > player.stroke_limit ** 2:
            return None, [], f"这一笔最长 {player.stroke_limit} 格，请选更近的终点。"

        line = LineSegment(start, end, player.color, player_id)
        hits = []
        for existing in self.lines.values():
            if line.overlaps(existing):
                return None, [], "不能覆盖已有线段，请另选终点。"
            if existing.owner_id != player_id:
                position = line.crossing_position(existing)
                if position is not None:
                    hits.append((position, existing))
        hits.sort(key=lambda hit: hit[0])
        return line, [old for _, old in hits], ""

    def open_end(self, player_id):
        """从当前线尾找一个合法格点。更短的同向线段优先。"""
        player = self.players[player_id]
        start = player.last_line_end
        for step in range(1, player.stroke_limit + 1):
            for offset in range(-step, step + 1):
                if step * step + offset * offset > player.stroke_limit ** 2 or gcd(step, offset) != 1:
                    continue
                for dx, dy in {(step, offset), (-step, offset), (offset, step), (offset, -step)}:
                    end = Point(start.x + dx, start.y + dy)
                    if not end.is_grid_point():
                        continue
                    line = LineSegment(start, end, player.color, player_id)
                    if not any(line.overlaps(old) for old in self.lines.values()):
                        return end
        return None

    def erase_cut(self, cutter, target):
        del self.lines[target.id]
        self.cut_queue.pop(target.id, None)
        self.players[target.owner_id].stroke_limit += 1
        attacker = self.players[cutter.owner_id]
        attacker.stroke_limit = max(MIN_STROKE_LENGTH, attacker.stroke_limit - 1)

    def first_pending_cut(self, source_id):
        pending = self.cut_queue.get(source_id)
        if pending is None:
            return None
        while pending and pending[0].id not in self.lines:
            pending.popleft()
        if pending:
            return pending[0]
        del self.cut_queue[source_id]
        return None

    def settle_next_cut(self):
        player_id = self.get_current_turn_player_id()
        # 每次只移除一段，棋房会在下一次结算之前同步棋盘。
        while self.turn_cut_sources:
            source_id = self.turn_cut_sources.popleft()
            target = self.first_pending_cut(source_id)
            if target is None or target.owner_id != player_id:
                continue
            self.cut_queue[source_id].popleft()
            if not self.cut_queue[source_id]:
                del self.cut_queue[source_id]
            source = self.lines[source_id]
            self.erase_cut(source, target)
            self.turn_cuts.append({"owner_id": target.owner_id, "cutter_id": source.owner_id})
            self.refresh_scores({player_id})
            break
        if not self.turn_cut_sources:
            self.advance_turn(include_current=True)

    def refresh_scores(self, players):
        for pid in players:
            self.scores[pid] = longest_chain(line for line in self.lines.values() if line.owner_id == pid)

    def finish_if_won(self, line=None):
        result = self.rule.check_win_condition(self, line)
        if result is None:
            return False
        self.winner_ids, self.finish_reason = result
        self.state = RoomState.FINISHED
        return True

    def advance_turn(self, *, include_current=False):
        blocked = 0
        while True:
            if not include_current:
                self.current_turn_index = (self.current_turn_index + 1) % len(self.players)
            player = self.players[self.get_current_turn_player_id()]
            if not include_current:
                for source_id in list(self.cut_queue):
                    target = self.first_pending_cut(source_id)
                    if target and target.owner_id == player.id:
                        self.turn_cut_sources.append(source_id)
                if self.turn_cut_sources:
                    return
            include_current = False
            if self.finish_if_won() or player.last_line_end is None or self.open_end(player.id) is not None:
                return

            self.skipped_ids.append(player.id)
            player.moves += 1
            self.move_count += 1
            if self.finish_if_won():
                return
            blocked += 1
            if blocked >= len(self.players) and not self.cut_queue:
                high = max(self.scores.values())
                self.winner_ids = [pid for pid, score in self.scores.items() if score == high]
                self.finish_reason = "blocked"
                self.state = RoomState.FINISHED
                return

    def add_line(self, player_id: str, start: Point, end: Point):
        line, captured, reason = self.preview_line(player_id, start, end)
        if line is None:
            return None, reason
        player = self.players[player_id]
        self.lines[line.id] = line
        changed_players = {player_id}
        if captured:
            first, *later = captured
            self.erase_cut(line, first)
            changed_players.add(first.owner_id)
            if later:
                self.cut_queue[line.id] = deque(later)
        player.last_line_end = end
        player.moves += 1
        self.move_count += 1
        self.last_move = {
            "player_id": player_id, "line_id": line.id, "captured_count": int(bool(captured)),
        }
        self.turn_cuts = []
        self.skipped_ids = []
        self.refresh_scores(changed_players)
        if not self.finish_if_won(line):
            self.advance_turn()
        return line.to_dict(), ""

    def get_state(self, player_id: str):
        pending = {line.id for group in self.cut_queue.values() for line in group}
        return {
            "type": "init_state",
            "payload": {
                "your_id": player_id,
                "room_id": self.id,
                "room_name": self.name,
                "room_state": self.state.name,
                "rule_id": self.rule.id,
                "max_players": self.max_players,
                "turns_per_player": self.turns_per_player,
                "move_count": self.move_count,
                "players": {pid: p.to_dict() for pid, p in self.players.items()},
                "turn": self.get_current_turn_player_id(),
                "settling_cuts": self.settling_cuts,
                "lines": [dict(line.to_dict(), pending_cut=line.id in pending) for line in self.lines.values()],
                "scores": self.scores.copy(),
                "winner_ids": self.winner_ids.copy(),
                "finish_reason": self.finish_reason,
                "last_move": self.last_move,
                "turn_cuts": self.turn_cuts,
                "skipped_ids": self.skipped_ids,
            },
        }
