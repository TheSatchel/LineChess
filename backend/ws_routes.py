import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from backend.core import Point
from backend.websocket_handler import close_seat


router = APIRouter()


async def error(socket, message):
    await socket.send_json({"type": "error", "payload": {"message": message}})


def parse_point(value):
    if not isinstance(value, dict) or any(type(value.get(k)) is not int for k in ("x", "y")):
        raise ValueError("请在棋盘格点上落笔。")
    return Point(value["x"], value["y"])


@router.websocket("/ws/{room_id}")
async def play(socket: WebSocket, room_id: str, token: str = ""):
    lobby = socket.app.state.lobby
    await socket.accept()
    try:
        guest = lobby.guest(token)
        table = lobby.check_join(room_id, guest)
        async with table.lock:
            lobby.check_join(room_id, guest)
            if room_id not in (guest.room_id, guest.pending_room):
                raise HTTPException(403, "请从大厅进入房间。")
            old_socket = table.seat(guest, socket)
    except HTTPException as exc:
        await error(socket, exc.detail)
        await socket.close(code=1008)
        return

    pid = guest.player_id
    room = table.room
    try:
        if old_socket:
            try:
                await old_socket.close(code=4001, reason="座位已在新连接打开")
            except (WebSocketDisconnect, OSError, RuntimeError):
                pass
        async with table.lock:
            await table.broadcast()
        while table.sockets.get(pid) is socket:
            try:
                msg = await socket.receive_json()
                if not isinstance(msg, dict):
                    raise ValueError
            except (ValueError, KeyError):
                await error(socket, "无法读取操作，请重试。")
                continue
            async with table.lock:
                if table.sockets.get(pid) is not socket:
                    return
                action = msg.get("type")
                if action == "heartbeat":
                    continue
                if action == "leave_room":
                    await lobby.remove(table, pid)
                    await close_seat(socket)
                    return
                if action == "invite_bot":
                    reason = table.invite_bot(pid)
                    if reason:
                        await error(socket, reason)
                        continue
                elif action in ("resize_room", "kick_player"):
                    payload = msg.get("payload")
                    if not isinstance(payload, dict):
                        await error(socket, "请提供房间操作的内容。")
                        continue
                    if action == "resize_room":
                        reason = room.resize(payload.get("max_players")) if pid == table.host_id else "只有房主可以调整座位数。"
                        if reason:
                            await error(socket, reason)
                            continue
                    else:
                        reason = await lobby.kick(table, pid, payload.get("player_id"))
                        if reason:
                            await error(socket, reason)
                        continue
                elif action == "rematch":
                    if room.state.name != "FINISHED" or table.disconnected:
                        await error(socket, "请等本局结束、所有棋手在线后再开一局。")
                        continue
                    room.rematch()
                elif action == "add_line":
                    payload = msg.get("payload")
                    try:
                        if not isinstance(payload, dict):
                            raise ValueError("请提供线段的起点和终点。")
                        start = parse_point(payload.get("start"))
                        end = parse_point(payload.get("end"))
                    except ValueError as exc:
                        await error(socket, str(exc))
                        continue
                    line, reason = room.add_line(pid, start, end)
                    if line is None:
                        await error(socket, reason)
                        continue
                else:
                    await error(socket, "不支持这项操作。")
                    continue
                await table.broadcast()
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        async with table.lock:
            if table.sockets.get(pid) is socket:
                del table.sockets[pid]
                table.disconnected[pid] = time.monotonic()
                room.players[pid].status = "disconnected"
                await table.broadcast()
