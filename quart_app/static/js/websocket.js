export function openRoomSocket(endpoint, token, onMessage, onClose) {
    const url = new URL(endpoint, location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    url.searchParams.set("token", token);
    const socket = new WebSocket(url);

    socket.addEventListener("message", event => onMessage(JSON.parse(event.data)));
    socket.addEventListener("close", onClose);

    return {
        send(type, payload = {}) {
            if (socket.readyState !== WebSocket.OPEN) return false;
            socket.send(JSON.stringify({ type, payload }));
            return true;
        },
        close() {
            socket.close();
        }
    };
}
