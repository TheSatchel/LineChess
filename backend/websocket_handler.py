import asyncio
import secrets
import time
import uuid
from dataclasses import dataclass, field

from fastapi import HTTPException, WebSocket, WebSocketDisconnect

from backend.bot import choose_move
from backend.game_logic import Player, Room, RoomState
from config import RECONNECT_TIMEOUT


COLORS = ("#274b8b", "#a64536", "#704990", "#995716", "#9a426c",
          "#4b5872", "#84452d", "#534ba0", "#475b93", "#754b66")
MIN_COLOR_DISTANCE = 80 ** 2


def color_distance(first, second):
    return sum((int(first[i:i + 2], 16) - int(second[i:i + 2], 16)) ** 2 for i in (1, 3, 5))


@dataclass
class Guest:
    player_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    name: str = "访客"
    color: str = COLORS[0]
    room_id: str | None = None
    pending_room: str | None = None
    last_seen: float = field(default_factory=time.monotonic)


@dataclass
class Table:
    room: Room
    members: dict[str, Guest] = field(default_factory=dict)
    sockets: dict[str, WebSocket] = field(default_factory=dict)
    disconnected: dict[str, float] = field(default_factory=dict)
    kicked: set[str] = field(default_factory=set)
    created: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    turn_task: asyncio.Task | None = None

    @property
    def host_id(self):
        return next(iter(self.members), None)

    def seat_color(self, preferred=None):
        used = {player.color for player in self.room.players.values()}
        available = [color for color in COLORS if color not in used]
        if not used:
            return preferred if preferred in available else COLORS[0]

        distances = {
            color: min(color_distance(color, existing) for existing in used) for color in available
        }
        if distances.get(preferred, 0) >= MIN_COLOR_DISTANCE:
            return preferred
        return max(available, key=distances.__getitem__)

    def summary(self):
        room = self.room
        return {
            "id": room.id, "name": room.name, "ruleId": room.rule.id,
            "maxPlayers": room.max_players, "currentPlayers": len(room.players),
            "roomState": room.state.name, "turnsPerPlayer": room.turns_per_player,
        }

    def seat(self, guest: Guest, socket: WebSocket):
        pid = guest.player_id
        player = self.room.players.get(pid)
        if player is None:
            player = Player(guest.name, pid, self.seat_color(guest.color.lower()))
        ok, reason = self.room.add_player(player)
        if not ok:
            raise HTTPException(409, reason)
        old_socket = self.sockets.get(pid)
        self.sockets[pid] = socket
        self.disconnected.pop(pid, None)
        self.members[pid] = guest
        guest.room_id = self.room.id
        guest.pending_room = None
        return old_socket

    def invite_bot(self, player_id):
        if player_id != self.host_id:
            return "请让房主邀请 AI。"
        if self.room.state != RoomState.WAITING:
            return "请在开局前为 AI 留一个空位。"
        names = {p.name for p in self.room.players.values() if p.is_bot}
        number = next(i for i in range(1, self.room.max_players) if f"AI {i}" not in names)
        color = self.seat_color()
        self.room.add_player(Player(f"AI {number}", uuid.uuid4().hex, color, is_bot=True))
        return None

    def bot_on_turn(self):
        player_id = self.room.get_current_turn_player_id()
        player = self.room.players.get(player_id)
        return player if player and player.is_bot else None

    def automatic_turn_needed(self):
        return bool(self.members and not self.disconnected and (self.room.settling_cuts or self.bot_on_turn()))

    async def play_automatic_turns(self):
        try:
            while self.automatic_turn_needed():
                await asyncio.sleep(0.5 if self.room.settling_cuts else 0.4)
                async with self.lock:
                    if not self.automatic_turn_needed():
                        return
                    if self.room.settling_cuts:
                        self.room.settle_next_cut()
                    else:
                        bot = self.bot_on_turn()
                        move = choose_move(self.room, bot.id)
                        if move is None:
                            return
                        self.room.add_line(bot.id, *move)
                    await self.broadcast()
        finally:
            self.turn_task = None

    async def broadcast(self):
        # 调用者持有房间锁，保证每个客户端按同一顺序收到快照。
        async def send(pid, socket):
            try:
                state = self.room.get_state(pid)
                state["payload"]["host_id"] = self.host_id
                await socket.send_json(state)
            except (WebSocketDisconnect, OSError, RuntimeError):
                # 连接处理器退出时负责保留座位。
                return

        await asyncio.gather(*(send(pid, ws) for pid, ws in self.sockets.items()))
        if self.turn_task is None and self.automatic_turn_needed():
            self.turn_task = asyncio.create_task(self.play_automatic_turns())


class Lobby:
    def __init__(self):
        self.tables: dict[str, Table] = {}
        self.guests: dict[str, Guest] = {}

    def new_guest(self):
        token = secrets.token_urlsafe(32)
        self.guests[token] = Guest()
        return token

    def guest(self, token):
        guest = self.guests.get(token)
        if not guest:
            raise HTTPException(401, "访客身份已过期，请重新进入大厅。")
        guest.last_seen = time.monotonic()
        return guest

    def table(self, room_id):
        table = self.tables.get(room_id)
        if not table:
            raise HTTPException(404, "房间已关闭，请返回大厅。")
        return table

    def check_join(self, room_id, guest):
        table = self.table(room_id)
        if guest.player_id in table.kicked:
            raise HTTPException(403, "房主已移出你的座位。")
        if guest.room_id and guest.room_id != room_id:
            raise HTTPException(409, "请先退出当前房间。")
        if guest.player_id not in table.members and len(table.room.players) >= table.room.max_players:
            raise HTTPException(409, "房间座位已满，请选择其他房间。")
        return table

    async def kick(self, table, actor_id, target_id):
        if actor_id != table.host_id:
            return "只有房主可以移出棋手。"
        if not isinstance(target_id, str) or target_id == actor_id or target_id not in table.room.players:
            return "请选择要移出的其他棋手。"
        if target_id in table.members:
            table.kicked.add(target_id)
            socket = table.sockets.get(target_id)
            await self.remove(table, target_id)
            if socket:
                await close_seat(socket, kicked=True)
        else:
            table.room.remove_player(target_id)
            await table.broadcast()
        return None

    async def remove(self, table, pid):
        # 显式离座和保留期到期共用这条路径；调用者持有房间锁。
        guest = table.members.pop(pid)
        table.sockets.pop(pid, None)
        table.disconnected.pop(pid, None)
        guest.room_id = guest.pending_room = None
        guest.last_seen = time.monotonic()
        table.room.remove_player(pid)
        if table.members:
            await table.broadcast()
        else:
            self.tables.pop(table.room.id, None)

    async def clean_idle(self):
        while True:
            await asyncio.sleep(5)
            now = time.monotonic()
            for table in list(self.tables.values()):
                if not table.members and now - table.created > 1800:
                    self.tables.pop(table.room.id, None)
                elif table.disconnected:
                    async with table.lock:
                        overdue = [pid for pid, since in table.disconnected.items()
                                   if now - since >= RECONNECT_TIMEOUT]
                        for pid in overdue:
                            await self.remove(table, pid)
            for token, guest in list(self.guests.items()):
                if not guest.room_id and now - guest.last_seen > 86400:
                    del self.guests[token]


async def close_seat(socket, *, kicked=False):
    try:
        await socket.send_json({"type": "kicked" if kicked else "left_room", "payload": {}})
        await socket.close(code=4003 if kicked else 1000)
    except (WebSocketDisconnect, OSError, RuntimeError):
        pass
