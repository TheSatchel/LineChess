import { createBoard } from "./ui.js?v=cut-stages";
import { openRoomSocket } from "./websocket.js";

const el = id => document.getElementById(id);
const store = sessionStorage;
const key = name => `linechess.${name}`;
const modeNames = { five: "五线连胜", limited: "限步比长" };
const params = new URL(location.href).searchParams;
let invitedId = params.get("room");
let rooms = [];
let session = null;
let lobbyBusy = true;
let listRequest = 0;
let guestRequest = null;
let attemptedListing = false;

function say(id, text) {
    const node = el(id);
    if (node.textContent !== text) node.textContent = text;
}

const board = createBoard(el("chessboard"), {
    onDraw(line) {
        if (!session?.connected || session.pending) return false;
        const sent = session.socket.send("add_line", line);
        session.pending = sent;
        if (sent) say("game-message", "");
        return sent;
    },
    onHint(text) { say("board-hint", text); }
});

// 复制标签页时，浏览器也会复制座位凭据。让新标签领取自己的座位。
async function separateTab() {
    let slot = store.getItem(key("tab"));
    if (!slot) {
        slot = Math.random().toString(36).slice(2);
        store.setItem(key("tab"), slot);
    }
    if (!window.BroadcastChannel) return;
    const channel = new BroadcastChannel("linechess-seats");
    const nonce = Math.random().toString(36).slice(2);
    let claimed = false;
    let occupied = false;
    channel.onmessage = ({ data }) => {
        if (data.slot !== slot || data.nonce === nonce) return;
        if (data.kind === "probe" && (claimed || nonce < data.nonce)) {
            channel.postMessage({ kind: "taken", slot, nonce, target: data.nonce });
        }
        if (data.kind === "taken" && data.target === nonce) occupied = true;
    };
    channel.postMessage({ kind: "probe", slot, nonce });
    await new Promise(resolve => setTimeout(resolve, 140));
    if (occupied) {
        for (const name of ["token", "room", "leave", "username", "color"]) store.removeItem(key(name));
        slot = nonce;
        store.setItem(key("tab"), slot);
    }
    claimed = true;
    window.addEventListener("pagehide", () => channel.close(), { once: true });
}

async function request(path, { method = "GET", body, token } = {}) {
    const headers = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body) headers["Content-Type"] = "application/json";
    let response;
    try {
        response = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    } catch {
        throw new Error("连接不到棋桌服务，请检查网络。");
    }
    const data = await response.json();
    if (!response.ok) {
        let message = typeof data.detail === "string" ? data.detail : data.error;
        if (!message) message = response.status === 422 ? "请检查房间名称、人数和每人步数。" : "请求失败，请重试。";
        throw Object.assign(new Error(message), { status: response.status });
    }
    return data;
}

async function guestToken() {
    const cached = store.getItem(key("token"));
    if (cached) return cached;
    if (!guestRequest) {
        guestRequest = request("/api/auth/guest", { method: "POST" })
            .then(({ token }) => { store.setItem(key("token"), token); return token; })
            .finally(() => { guestRequest = null; });
    }
    return guestRequest;
}

async function authenticated(path, body, renew = true) {
    const token = await guestToken();
    try {
        return await request(path, { method: "POST", token, body });
    } catch (error) {
        if (error.status !== 401 || !renew) throw error;
        store.removeItem(key("token"));
        return authenticated(path, body, false);
    }
}

function roomUrl(id) {
    const url = new URL(location.href);
    if (id) url.searchParams.set("room", id);
    else url.searchParams.delete("room");
    return url;
}

function setLobbyBusy(value) {
    lobbyBusy = value;
    el("create-room-form").querySelector('[type="submit"]').disabled = value;
    renderRooms();
}

function renderRooms() {
    const chart = el("room-chart");
    const fragment = document.createDocumentFragment();
    const ordered = [...rooms].sort((a, b) => Number(b.id === invitedId) - Number(a.id === invitedId));
    for (const room of ordered) {
        const full = room.currentPlayers >= room.maxPlayers;
        const available = !full && ["WAITING", "EMPTY"].includes(room.roomState);
        const entry = document.createElement("button");
        entry.type = "button";
        entry.className = room.id === invitedId ? "room-entry is-invited" : "room-entry";
        entry.disabled = lobbyBusy || !available;
        const name = document.createElement("span");
        name.className = "room-entry-name";
        name.textContent = room.name;
        const meta = document.createElement("span");
        meta.className = "room-entry-meta";
        const occupancy = room.roomState === "FINISHED" ? "已结束" : full ? "已满" : "入座";
        const invitation = room.id === invitedId ? "受邀房间 · " : "";
        meta.textContent = `${invitation}${modeNames[room.ruleId]} · ${room.currentPlayers}/${room.maxPlayers} 人 · ${occupancy}`;
        entry.append(name, meta);
        entry.addEventListener("click", () => enterRoom(room.id));
        fragment.append(entry);
    }
    if (!rooms.length) {
        const empty = document.createElement("p");
        empty.className = "empty-room-list-message";
        empty.textContent = attemptedListing ? "还没有房间。开一桌，邀请朋友来下第一笔。" : "正在寻找房间…";
        fragment.append(empty);
    }
    chart.replaceChildren(fragment);
}

async function loadRuleNames() {
    try {
        const rules = await request("/api/rules");
        for (const rule of rules) {
            const option = [...el("rule-select").options].find(item => item.value === rule.id);
            if (option) {
                modeNames[rule.id] = rule.name;
                option.textContent = rule.name;
                option.title = rule.description;
            }
        }
    } catch {
        // 服务暂时不可达时，大厅仍可显示随页面提供的两种玩法。
    }
}

async function refreshRooms(manual = false) {
    const seq = ++listRequest;
    if (manual) el("refresh-rooms").disabled = true;
    try {
        const data = await request("/api/rooms");
        if (seq !== listRequest || session) return;
        rooms = data;
        attemptedListing = true;
        renderRooms();
        if (invitedId && !rooms.some(room => room.id === invitedId)) {
            say("lobby-message", "邀请的房间已经关闭。你可以重新开一桌。");
            invitedId = null;
            history.replaceState(null, "", roomUrl(null));
        } else if (invitedId) {
            say("lobby-message", "你收到了房间邀请。选好昵称和线色后，点击受邀房间入座。");
        } else if (manual) {
            say("lobby-message", "房间列表已更新。");
        }
    } catch (error) {
        if (seq === listRequest && !session) say("lobby-message", error.message);
    } finally {
        if (manual) el("refresh-rooms").disabled = false;
    }
}

function rememberProfile() {
    const name = el("username").value.trim() || el("username").placeholder;
    store.setItem(key("username"), name);
    store.setItem(key("color"), el("color").value);
    return { username: name, color: el("color").value };
}

function showRoom(current) {
    el("lobby").hidden = true;
    el("game").hidden = false;
    say("room-title", current.title);
    say("turn-info", "正在连接棋桌…");
    say("game-mode", "");
    say("round-progress", "");
    say("board-hint", "");
    say("game-message", "");
    el("scoreboard").replaceChildren();
    el("invite-ai").hidden = true;
    el("room-capacity").hidden = true;
    el("rematch").hidden = true;
    el("cancel-move").disabled = true;
    el("leave-room").disabled = false;
}

function clearRoom(message) {
    const previous = session;
    session = null;
    clearTimeout(previous?.retry);
    previous?.socket?.close();
    store.removeItem(key("room"));
    invitedId = null;
    history.replaceState(null, "", roomUrl(null));
    board.setState(null, null);
    el("game").hidden = true;
    el("lobby").hidden = false;
    setLobbyBusy(false);
    say("lobby-message", message || "");
    refreshRooms();
}

function renderScoreboard(current) {
    const state = current.state;
    const isHost = state.host_id === state.your_id;
    const fragment = document.createDocumentFragment();
    for (const player of Object.values(state.players)) {
        const row = document.createElement("li");
        row.className = player.id === state.turn ? "player-row is-current" : "player-row";
        const dot = document.createElement("span");
        dot.className = "player-dot";
        dot.style.setProperty("--player-color", player.color);
        const name = document.createElement("span");
        name.className = "player-name";
        name.textContent = player.name + (player.id === state.your_id ? "（你）" : "");
        const status = document.createElement("span");
        status.className = "player-status";
        const activity = player.status === "disconnected" ? "离线"
            : player.id === state.turn ? "执笔" : player.is_bot ? "电脑棋手" : "在线";
        status.textContent = `${activity} · 单笔 ≤ ${player.stroke_limit} 格`;
        const score = document.createElement("strong");
        score.className = "player-score";
        score.textContent = `${state.scores[player.id] ?? 0} 段`;
        row.append(dot, name, status, score);
        if (isHost && player.id !== state.your_id) {
            const kick = document.createElement("button");
            kick.type = "button";
            kick.className = "text-button player-kick";
            kick.textContent = "移出";
            kick.setAttribute("aria-label", `移出 ${player.name}`);
            kick.disabled = !current.connected;
            kick.addEventListener("click", () => {
                if (!current.connected || session !== current) return;
                if (state.room_state !== "WAITING" &&
                    !window.confirm(`移出 ${player.name} 将结束本局并回到等待入座。继续吗？`)) return;
                kick.disabled = current.socket.send("kick_player", { player_id: player.id });
            });
            row.classList.add("can-kick");
            row.append(kick);
        }
        fragment.append(row);
    }
    el("scoreboard").replaceChildren(fragment);
}

function updateRoomControls(current) {
    const button = el("invite-ai");
    const state = current.state;
    button.hidden = state?.room_state !== "WAITING" || state.host_id !== state.your_id;
    button.disabled = !current.connected;
    const form = el("room-capacity");
    form.hidden = button.hidden;
    if (!form.hidden) {
        const input = el("room-capacity-value");
        input.min = Math.max(2, Object.keys(state.players).length);
        input.value = state.max_players;
        input.disabled = !current.connected;
        form.querySelector("button").disabled = !current.connected;
    }
}

function inviteBot() {
    const button = el("invite-ai");
    if (session?.connected && session.socket.send("invite_bot")) {
        button.disabled = true;
    }
}

function resizeRoom(event) {
    event.preventDefault();
    if (!session?.connected) return;
    const maxPlayers = Number(el("room-capacity-value").value);
    event.submitter.disabled = session.socket.send("resize_room", { max_players: maxPlayers });
}

function updateGame(current, state) {
    const previous = current.state;
    current.state = state;
    current.joined = true;
    current.connected = true;
    current.pending = false;
    current.attempt = 0;
    store.setItem(key("room"), current.id);
    history.replaceState(null, "", roomUrl(current.id));
    say("room-title", state.room_name);
    say("game-mode", modeNames[state.rule_id]);
    const occupants = Object.values(state.players);
    const paused = occupants.some(p => p.status === "disconnected");
    const total = state.max_players * state.turns_per_player;
    const progress = state.rule_id === "limited" ? `已下 ${state.move_count} / ${total} 手` : `已下 ${state.move_count} 手`;
    say("round-progress", progress);
    const turn = state.players[state.turn];
    let headline;
    if (state.room_state === "FINISHED") {
        const names = state.winner_ids.map(id => state.players[id]?.name || "离席棋手");
        headline = names.length === 1 ? `${names[0]} 获胜` : `平局 · ${names.join("、")}`;
    } else if (paused) {
        headline = "有棋手暂时离线，等待重连";
    } else if (state.settling_cuts) {
        headline = "待切线正在依次消失…";
    } else if (state.room_state === "STARTED") {
        headline = state.turn === state.your_id ? "轮到你落笔"
            : turn?.is_bot ? `${turn.name} 正在落笔…` : `轮到${turn?.name ?? "对手"}落笔`;
    } else {
        headline = `等待入座 · ${occupants.length} / ${state.max_players} 席`;
    }
    say("turn-info", headline);
    updateRoomControls(current);
    el("rematch").hidden = state.room_state !== "FINISHED";
    el("rematch").disabled = paused || occupants.length !== state.max_players;
    el("cancel-move").disabled = paused || state.settling_cuts || state.turn !== state.your_id;
    renderScoreboard(current);
    board.setState(paused ? { ...state, turn: null } : state, state.your_id);
    if (state.room_state === "FINISHED") {
        const longest = Math.max(0, ...Object.values(state.scores));
        const ending = state.finish_reason === "five" ? "五段连成，本局结束。"
            : state.finish_reason === "blocked" ? `所有棋手都无合法落点。终局最长连线为 ${longest} 段。`
            : `步数已满。终局最长连线为 ${longest} 段。`;
        say("game-message", ending);
    } else if (previous?.room_state === "STARTED" && state.room_state === "WAITING" && !paused) {
        say("game-message", "有棋手离席。新棋手入座后重新开局。");
    } else {
        const notes = [];
        const move = state.last_move;
        const pending = state.lines.filter(line => line.pending_cut).length;
        const sameMove = previous?.last_move?.line_id === move?.line_id;
        if (!sameMove && move?.captured_count) notes.push(`${state.players[move.player_id].name}吃掉了 1 段线。`);
        const cuts = state.turn_cuts.slice(sameMove ? previous?.turn_cuts.length ?? 0 : 0);
        if (cuts.length) {
            const names = [...new Set(cuts.map(cut => state.players[cut.owner_id].name))];
            notes.push(`${names.join("、")}的 ${cuts.length} 段待切线消失。`);
        }
        const skipped = state.skipped_ids.slice(sameMove ? previous?.skipped_ids.length ?? 0 : 0);
        if (skipped.length) {
            const names = [...new Set(skipped)].map(id => state.players[id].name);
            notes.push(`${names.join("、")}无合法落点，跳过。`);
        }
        if (pending) notes.push(`还有 ${pending} 段待切线，仍计分。`);
        say("game-message", notes.join(" "));
    }
}

function retryConnection(current) {
    current.connected = false;
    current.pending = false;
    board.setState(current.state, null);
    el("cancel-move").disabled = true;
    el("rematch").disabled = true;
    updateRoomControls(current);
    if (current.state) renderScoreboard(current);
    say("turn-info", "连接中断，正在重新入座…");
    say("game-message", "网络恢复后会同步棋盘。");
    clearTimeout(current.retry);
    const delay = Math.min(500 * 2 ** current.attempt++, 5000);
    current.retry = setTimeout(() => connect(current), delay);
}

async function connect(current) {
    try {
        await flushLeave();
        const { endpoint } = await authenticated("/ws/connect", { roomId: current.id, ...current.profile });
        if (session !== current || current.leaving) return;
        const socket = openRoomSocket(endpoint, store.getItem(key("token")), message => {
            if (session !== current || current.socket !== socket) return;
            if (message.type === "init_state" && !current.leaving) {
                updateGame(current, message.payload);
            } else if (message.type === "left_room") {
                store.removeItem(key("leave"));
                clearRoom("已离开棋桌。");
            } else if (message.type === "kicked") {
                clearRoom("房主已移出你的座位。");
            } else if (message.type === "error") {
                current.pending = false;
                current.error = message.payload.message;
                if (current.state) board.setState(current.state, current.state.your_id);
                updateRoomControls(current);
                if (current.state) renderScoreboard(current);
                say("game-message", current.error);
            }
        }, event => {
            if (session !== current || current.socket !== socket || current.leaving) return;
            if ([4001, 4003, 1008].includes(event.code)) {
                clearRoom(event.code === 4003 ? "房主已移出你的座位。"
                    : event.reason || current.error || "座位不可用，请重新入座。");
            } else {
                retryConnection(current);
            }
        });
        current.socket = socket;
    } catch (error) {
        if (session !== current || current.leaving) return;
        if (!current.joined || (error.status >= 400 && error.status < 500)) {
            clearRoom(error.message);
        } else {
            retryConnection(current);
        }
    }
}

async function flushLeave() {
    const id = store.getItem(key("leave"));
    if (!id) return;
    const token = store.getItem(key("token"));
    if (token) {
        try {
            await request(`/api/rooms/${encodeURIComponent(id)}/leave`, { method: "POST", token });
        } catch (error) {
            if (![401, 404].includes(error.status)) throw error;
        }
    }
    store.removeItem(key("leave"));
}

function enterRoom(id, resume = false) {
    if (session) return;
    const current = { id, title: rooms.find(r => r.id === id)?.name || "棋桌", profile: rememberProfile(),
        state: null, joined: resume, connected: false, pending: false, leaving: false, socket: null, attempt: 0 };
    session = current;
    setLobbyBusy(true);
    showRoom(current);
    connect(current);
}

async function leaveRoom() {
    const current = session;
    if (!current || current.leaving) return;
    current.leaving = true;
    current.connected = false;
    clearTimeout(current.retry);
    el("leave-room").disabled = true;
    store.setItem(key("leave"), current.id);
    say("game-message", "正在离开棋桌…");
    if (current.socket?.send("leave_room")) {
        await new Promise(resolve => setTimeout(resolve, 1200));
        if (session !== current) return;
    }
    try {
        await flushLeave();
        if (session === current) clearRoom("已离开棋桌。");
    } catch {
        if (session === current) clearRoom("已返回大厅，网络恢复后会释放座位。");
    }
}

async function createRoom(event) {
    event.preventDefault();
    if (lobbyBusy) return;
    const form = event.currentTarget;
    if (!form.reportValidity()) return;
    setLobbyBusy(true);
    say("lobby-message", "");
    try {
        await flushLeave();
        const profile = rememberProfile();
        const name = el("new-room-name").value.trim() || `${profile.username}的棋桌`;
        const room = await authenticated("/api/rooms", {
            name, ruleId: el("rule-select").value, maxPlayers: Number(el("max-players").value),
            turnsPerPlayer: Number(el("turn-limit").value) || 10
        });
        rooms.push(room);
        enterRoom(room.id);
    } catch (error) {
        say("lobby-message", error.message);
        setLobbyBusy(false);
    }
}

async function invite() {
    if (!session) return;
    const href = roomUrl(session.id).href;
    const local = ["localhost", "127.0.0.1", "[::1]", "0.0.0.0"].includes(location.hostname);
    const localHint = "这条链接可在本机新标签页打开。其他设备请连接同一局域网，以 --host 0.0.0.0 启动服务，再从本机的局域网地址打开棋桌并复制邀请链接。";
    try {
        await navigator.clipboard.writeText(href);
        say("game-message", local ? `已复制本机房间链接。${localHint}` : "房间链接已复制，可以发给能访问本机地址的棋友。");
    } catch {
        say("game-message", `${local ? localHint + " " : ""}邀请链接：${href}`);
    }
}

function toggleLimit() {
    const limited = el("rule-select").value === "limited";
    el("limit-field").hidden = !limited;
    el("turn-limit").disabled = !limited;
}

async function init() {
    await separateTab();
    const suffix = store.getItem(key("tab"));
    const number = parseInt(suffix.slice(-5), 36);
    el("username").placeholder = `棋手 ${String(number % 1000).padStart(3, "0")}`;
    el("username").value = store.getItem(key("username")) || "";
    const colorSelect = el("color");
    const palette = Array.from(colorSelect.options, option => option.value);
    const savedColor = store.getItem(key("color"));
    colorSelect.value = palette.includes(savedColor) ? savedColor : palette[number % palette.length];
    const updateColor = () => {
        colorSelect.closest("label").style.setProperty("--chosen-color", colorSelect.value);
        store.setItem(key("color"), colorSelect.value);
    };
    updateColor();
    colorSelect.addEventListener("change", updateColor);
    el("create-room-form").addEventListener("submit", createRoom);
    el("rule-select").addEventListener("change", toggleLimit);
    el("leave-room").addEventListener("click", leaveRoom);
    el("invite").addEventListener("click", invite);
    el("invite-ai").addEventListener("click", inviteBot);
    el("room-capacity").addEventListener("submit", resizeRoom);
    el("rematch").addEventListener("click", () => session?.socket?.send("rematch"));
    el("cancel-move").addEventListener("click", () => board.cancel());
    el("reset-view").addEventListener("click", () => board.resetView());
    el("zoom-in").addEventListener("click", () => board.zoomBy(1.25));
    el("zoom-out").addEventListener("click", () => board.zoomBy(0.8));
    el("refresh-rooms").addEventListener("click", () => refreshRooms(true));
    toggleLimit();
    try {
        await flushLeave();
    } catch (error) {
        say("lobby-message", error.message);
    }
    setLobbyBusy(false);
    const previousRoom = store.getItem(key("room"));
    if (previousRoom && !store.getItem(key("leave"))) enterRoom(previousRoom, true);
    else refreshRooms();
    loadRuleNames();
    setInterval(() => { if (!session && !document.hidden) refreshRooms(); }, 5000);
    window.addEventListener("online", () => {
        if (!session) flushLeave().then(() => refreshRooms()).catch(error => say("lobby-message", error.message));
    });
}
init();
