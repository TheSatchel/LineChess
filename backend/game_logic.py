from enum import Enum, auto

from backend.core import LineSegment, Point
from backend.rules import rule_manager
from backend.rules.chains import longest_chain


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
        self.last_line_end = None
        self.moves = 0

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "is_bot": self.is_bot,
            "status": self.status,
            "last_line_end": self.last_line_end.to_dict() if self.last_line_end else None,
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
        self.scores = {pid: 0 for pid in self.players}
        for player in self.players.values():
            player.last_line_end = None
            player.moves = 0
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

    def preview_line(self, player_id: str, start: Point, end: Point):
        """检查落笔并找出会被吃掉的线段。"""
        if self.state != RoomState.STARTED:
            return None, [], "当前没有进行中的棋局。"
        if any(p.status != "active" for p in self.players.values()):
            return None, [], "有玩家正在重连，请稍候。"
        if player_id != self.get_current_turn_player_id():
            return None, [], "请等待自己的回合。"
        if not start.is_grid_point() or not end.is_grid_point():
            return None, [], "请在有效的整数格点上落子。"
        if start == end:
            return None, [], "请选择两个不同的格点。"
        player = self.players[player_id]
        if player.last_line_end is not None and start != player.last_line_end:
            return None, [], "请从自己上一笔的终点接着画。"

        line = LineSegment(start, end, player.color, player_id)
        captured = []
        for existing in self.lines.values():
            if line.overlaps(existing):
                return None, [], "不能覆盖已有线段，请另选终点。"
            if existing.owner_id != player_id and line.intersects(existing):
                captured.append(existing)
        return line, captured, ""

    def add_line(self, player_id: str, start: Point, end: Point):
        line, captured, reason = self.preview_line(player_id, start, end)
        if line is None:
            return None, reason
        player = self.players[player_id]
        for old_line in captured:
            del self.lines[old_line.id]
        self.lines[line.id] = line
        player.last_line_end = end
        player.moves += 1
        self.move_count += 1
        self.last_move = {
            "player_id": player_id, "line_id": line.id, "captured_count": len(captured),
        }
        changed_players = {player_id} | {old.owner_id for old in captured}
        for pid in changed_players:
            self.scores[pid] = longest_chain(line for line in self.lines.values() if line.owner_id == pid)
        result = self.rule.check_win_condition(self, line)
        if result:
            self.winner_ids, self.finish_reason = result
            self.state = RoomState.FINISHED
        else:
            self.current_turn_index = (self.current_turn_index + 1) % len(self.players)
        return line.to_dict(), ""

    def get_state(self, player_id: str):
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
                "lines": [line.to_dict() for line in self.lines.values()],
                "scores": self.scores.copy(),
                "winner_ids": self.winner_ids.copy(),
                "finish_reason": self.finish_reason,
                "last_move": self.last_move,
            },
        }
