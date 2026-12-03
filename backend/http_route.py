import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from backend.game_logic import Room
from backend.rules import rule_manager
from backend.websocket_handler import COLORS, Guest, Table, close_seat


router = APIRouter()


class RoomCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    ruleId: str
    maxPlayers: int = Field(2, ge=2, le=10)
    turnsPerPlayer: int = Field(10, ge=1, le=30)


class Connection(BaseModel):
    roomId: str
    username: str = Field("访客", max_length=32)
    color: str = Field(COLORS[0], pattern=r"^#[0-9a-fA-F]{6}$")


async def current_guest(request: Request, authorization: str = Header("")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(401, "请先领取访客身份。")
    return request.app.state.lobby.guest(token)


@router.post("/api/auth/guest")
async def guest_token(request: Request):
    return {"token": request.app.state.lobby.new_guest()}


@router.get("/api/rules")
async def rules():
    return [{"id": r.id, "name": r.name, "description": r.description}
            for r in rule_manager.get_all_rules()]


@router.get("/api/rooms")
async def rooms(request: Request):
    return [t.summary() for t in request.app.state.lobby.tables.values()]


@router.get("/api/rooms/{room_id}")
async def room_summary(room_id: str, request: Request):
    return request.app.state.lobby.table(room_id).summary()


@router.post("/api/rooms", status_code=201)
async def create_room(data: RoomCreate, request: Request, guest: Guest = Depends(current_guest)):
    name = data.name.strip()
    if not name or not rule_manager.get_rule(data.ruleId):
        raise HTTPException(422, "请填写房间名并选择已有的规则。")
    room = Room(uuid.uuid4().hex, name, data.ruleId, data.maxPlayers, data.turnsPerPlayer)
    table = Table(room)
    request.app.state.lobby.tables[room.id] = table
    return table.summary()


@router.post("/ws/connect")
async def connect(data: Connection, request: Request, guest: Guest = Depends(current_guest)):
    request.app.state.lobby.check_join(data.roomId, guest)
    guest.pending_room = data.roomId
    guest.name = data.username.strip() or "访客"
    guest.color = data.color
    return {"endpoint": f"/ws/{data.roomId}"}


@router.post("/api/rooms/{room_id}/leave")
async def leave(room_id: str, request: Request, guest: Guest = Depends(current_guest)):
    lobby = request.app.state.lobby
    if guest.pending_room == room_id:
        guest.pending_room = None
    table = lobby.tables.get(room_id)
    if table:
        async with table.lock:
            if guest.room_id == room_id:
                socket = table.sockets.get(guest.player_id)
                await lobby.remove(table, guest.player_id)
                if socket:
                    await close_seat(socket)
    return {"left": True}
