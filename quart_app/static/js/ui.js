const PAPER = '#f8f9fb';
const INK = '#273247';
const MIN_STEP = 1e-15;
const MAX_STEP = 112;

function samePoint(a, b) {
    return a && b && a.x === b.x && a.y === b.y;
}

function distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
}

function midpoint(a, b) {
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

function isPale(color) {
    const value = parseInt(color.slice(1), 16);
    return (value >> 16) * 0.21 + ((value >> 8) & 255) * 0.72 + (value & 255) * 0.07 > 185;
}

export function createBoard(canvas, { onDraw, onHint }) {
    const ctx = canvas.getContext('2d');
    const pointers = new Map();
    let state = null;
    let seat = null;
    let draft = null;
    let cursor = null;
    let pending = false;
    let hint = null;
    let width = 0;
    let height = 0;
    let step = 32;
    let center = { x: 0, y: 0 };
    let needsFit = true;
    let frame = 0;

    canvas.tabIndex = 0;
    canvas.style.touchAction = 'none';
    canvas.setAttribute('aria-label', '线棋棋盘。方向键选择格点，回车落点，Esc 取消起点。');

    function player() {
        return state?.players?.[seat];
    }

    function canDraw() {
        return !!player() && state.room_state === 'STARTED' && !state.settling_cuts && state.turn === seat &&
            Object.values(state.players).every(p => p.status !== 'disconnected');
    }

    function origin() {
        return player()?.last_line_end || draft;
    }

    function showHint(text) {
        if (text !== hint) {
            hint = text;
            onHint(text);
        }
    }

    function updateHint() {
        if (!state) return showHint('');
        if (!seat) return showHint('正在连接，棋盘暂时只读。');
        if (state.room_state === 'FINISHED') return showHint('本局已结束。拖动或缩放可回看棋盘。');
        if (state.room_state !== 'STARTED') return showHint('等棋手到齐后，就可以在格点上画第一笔。');
        if (state.settling_cuts) return showHint('等本回合的待切线依次消失后落笔。');
        if (!canDraw()) return showHint('拖动棋盘可平移，滚轮或双指可缩放。');
        if (pending) return showHint('正在落线…');
        const limit = player().stroke_limit;
        if (player().last_line_end) return showHint(`从线尾接着画，单笔最长 ${limit} 格。`);
        if (draft) return showHint(`已选起点。请在 ${limit} 格内选终点。`);
        showHint('点一个格点作为第一笔的起点。');
    }

    function screen(p) {
        return { x: (p.x - center.x) * step + width / 2, y: (p.y - center.y) * step + height / 2 };
    }

    function world(p) {
        return { x: (p.x - width / 2) / step + center.x, y: (p.y - height / 2) / step + center.y };
    }

    function snap(p) {
        const target = world(p);
        return { x: Math.round(target.x), y: Math.round(target.y) };
    }

    function eventPoint(evt) {
        const rect = canvas.getBoundingClientRect();
        return { x: evt.clientX - rect.left, y: evt.clientY - rect.top };
    }

    function drawGrid() {
        let stride = 1;
        while (step * stride < 11) stride *= 5;
        const corner = world({ x: 0, y: 0 });
        const firstColumn = Math.ceil(corner.x / stride);
        const firstRow = Math.ceil(corner.y / stride);
        const columns = Math.ceil(width / (step * stride)) + 1;
        const rows = Math.ceil(height / (step * stride)) + 1;
        ctx.font = '10px ui-monospace, monospace';
        ctx.fillStyle = '#5c687b';
        ctx.lineWidth = 1;

        for (const major of [false, true]) {
            ctx.beginPath();
            ctx.strokeStyle = major ? '#bcc7d8' : '#dce1e9';
            for (let i = 0; i < columns; i++) {
                const column = firstColumn + i;
                if ((column % 5 === 0) !== major) continue;
                const x = column * stride;
                const px = screen({ x, y: 0 }).x;
                ctx.moveTo(px, 0);
                ctx.lineTo(px, height);
                if (major && px > 20) ctx.fillText(String(x), px + 4, 13);
            }
            for (let i = 0; i < rows; i++) {
                const row = firstRow + i;
                if ((row % 5 === 0) !== major) continue;
                const y = row * stride;
                const py = screen({ x: 0, y }).y;
                ctx.moveTo(0, py);
                ctx.lineTo(width, py);
                if (major && py > 24) ctx.fillText(String(y), 5, py - 4);
            }
            ctx.stroke();
        }
    }

    function line(start, end, color, weight) {
        ctx.strokeStyle = color;
        ctx.lineWidth = weight;
        ctx.beginPath();
        ctx.moveTo(start.x, start.y);
        ctx.lineTo(end.x, end.y);
        ctx.stroke();
    }

    function dot(point, radius, fill, stroke) {
        ctx.beginPath();
        ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
        if (fill) {
            ctx.fillStyle = fill;
            ctx.fill();
        }
        if (stroke) {
            ctx.strokeStyle = stroke;
            ctx.lineWidth = 1.5;
            ctx.stroke();
        }
    }

    function paint() {
        frame = 0;
        if (!width || !height) return;
        ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
        ctx.fillStyle = PAPER;
        ctx.fillRect(0, 0, width, height);
        drawGrid();
        ctx.lineCap = 'round';
        const strokes = (state?.lines || []).map(({ start, end, color, pending_cut }) => ({
            a: screen(start),
            b: screen(end),
            color,
            waiting: pending_cut && state.room_state === 'STARTED',
            outline: isPale(color) ? INK : PAPER,
        }));
        for (const { a, b, outline } of strokes) {
            line(a, b, outline, 5);
        }
        for (const { a, b, color, outline, waiting } of strokes) {
            ctx.globalAlpha = waiting ? 0.6 : 1;
            line(a, b, color, 3.1);
            dot(a, 3, color, outline);
            dot(b, 3, color, outline);
        }
        ctx.globalAlpha = 1;
        for (const other of Object.values(state?.players || {})) {
            if (other.id === seat || !other.last_line_end) continue;
            const point = screen(other.last_line_end);
            dot(point, 6.5, PAPER, other.color);
            dot(point, 2.4, other.color);
        }
        const anchor = origin();
        const color = player()?.color || INK;
        if (canDraw() && cursor && !pending) {
            const target = screen(cursor);
            if (anchor) {
                ctx.setLineDash([5, 5]);
                const previewColor = distance(anchor, cursor) > player().stroke_limit
                    ? '#a54132' : isPale(color) ? INK : color;
                line(screen(anchor), target, previewColor, 1.8);
                ctx.setLineDash([]);
            }
            dot(target, 4, PAPER, INK);
        }
        if (anchor) {
            const point = screen(anchor);
            dot(point, 8.4, PAPER, INK);
            dot(point, 4.6, color, isPale(color) ? INK : null);
        }
    }

    function repaint() {
        if (!frame) frame = requestAnimationFrame(paint);
    }

    function resetView() {
        if (!width || !height) {
            needsFit = true;
            return;
        }
        needsFit = false;
        let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
        function include(p) {
            if (!p) return;
            minX = Math.min(minX, p.x);
            maxX = Math.max(maxX, p.x);
            minY = Math.min(minY, p.y);
            maxY = Math.max(maxY, p.y);
        }
        for (const segment of state?.lines || []) {
            include(segment.start);
            include(segment.end);
        }
        for (const p of Object.values(state?.players || {})) include(p.last_line_end);
        include(draft);
        center = minX === Infinity ? { x: 0, y: 0 } : midpoint({ x: minX, y: minY }, { x: maxX, y: maxY });
        step = Math.max(22, Math.min(38, Math.min(width, height) / 14));
        if (minX !== Infinity) {
            const fitX = width * 0.78 / Math.max(1, maxX - minX);
            const fitY = height * 0.78 / Math.max(1, maxY - minY);
            step = Math.max(MIN_STEP, Math.min(step, fitX, fitY));
        }
        cursor = null;
        repaint();
    }

    function resize() {
        const rect = canvas.getBoundingClientRect();
        width = rect.width;
        height = rect.height;
        if (!width || !height) return;
        const ratio = window.devicePixelRatio || 1;
        const w = Math.round(width * ratio);
        const h = Math.round(height * ratio);
        if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
        }
        if (needsFit) resetView();
        repaint();
    }

    function zoomAt(factor, before, after = before) {
        const fixed = world(before);
        step = Math.max(MIN_STEP, Math.min(MAX_STEP, step * factor));
        center = { x: fixed.x - (after.x - width / 2) / step, y: fixed.y - (after.y - height / 2) / step };
        cursor = null;
        repaint();
    }

    function zoomBy(factor) {
        zoomAt(factor, { x: width / 2, y: height / 2 });
    }

    function select(target) {
        if (!canDraw() || pending) return;
        const start = origin();
        if (!start) {
            draft = target;
        } else if (samePoint(start, target)) {
            showHint('起点与终点需要落在两个不同的格点。');
            return;
        } else if (distance(start, target) > player().stroke_limit) {
            showHint(`这一笔最长 ${player().stroke_limit} 格，请选更近的终点。`);
            return;
        } else {
            pending = true;
            if (onDraw({ start, end: target }) === false) pending = false;
        }
        updateHint();
        repaint();
    }

    function cancel() {
        if (pending) return;
        draft = null;
        cursor = null;
        updateHint();
        repaint();
    }

    function setState(snapshot, myId) {
        const newRound = snapshot?.room_id !== state?.room_id ||
            (snapshot?.move_count ?? 0) < (state?.move_count ?? 0);
        const hadTurn = canDraw();
        state = snapshot;
        seat = myId;
        pending = false;
        if (newRound || !canDraw() || !hadTurn || player()?.last_line_end) draft = null;
        if (newRound || !canDraw() || !hadTurn) cursor = null;
        if (newRound) resetView();
        updateHint();
        repaint();
    }

    function pinchPoints() {
        const [a, b] = pointers.values();
        return { center: midpoint(a.at, b.at), gap: distance(a.at, b.at) };
    }

    canvas.addEventListener('pointerdown', evt => {
        if (evt.pointerType === 'mouse' && ![0, 1, 2].includes(evt.button)) return;
        evt.preventDefault();
        canvas.focus({ preventScroll: true });
        canvas.setPointerCapture(evt.pointerId);
        const at = eventPoint(evt);
        pointers.set(evt.pointerId, { at, start: at, dragged: evt.button !== 0 });
        if (pointers.size > 1) {
            for (const entry of pointers.values()) entry.dragged = true;
            cursor = null;
            repaint();
        }
    });

    canvas.addEventListener('pointermove', evt => {
        const next = eventPoint(evt);
        const entry = pointers.get(evt.pointerId);
        if (!entry) {
            if (evt.pointerType === 'mouse') {
                cursor = snap(next);
                repaint();
            }
            return;
        }
        const previous = entry.at;
        const pinch = pointers.size === 2 ? pinchPoints() : null;
        entry.at = next;
        if (pinch) {
            const updated = pinchPoints();
            if (pinch.gap > 1 && updated.gap > 1) zoomAt(updated.gap / pinch.gap, pinch.center, updated.center);
            return;
        }
        if (pointers.size !== 1) return;
        if (!entry.dragged && distance(entry.start, next) < 6) return;
        const from = entry.dragged ? previous : entry.start;
        entry.dragged = true;
        center.x -= (next.x - from.x) / step;
        center.y -= (next.y - from.y) / step;
        cursor = null;
        repaint();
    });

    canvas.addEventListener('pointerup', evt => {
        const entry = pointers.get(evt.pointerId);
        pointers.delete(evt.pointerId);
        const at = eventPoint(evt);
        if (entry && !entry.dragged && distance(entry.start, at) < 6) {
            cursor = snap(at);
            select(cursor);
        }
    });
    canvas.addEventListener('lostpointercapture', evt => pointers.delete(evt.pointerId));
    canvas.addEventListener('pointercancel', evt => pointers.delete(evt.pointerId));
    canvas.addEventListener('pointerleave', () => {
        cursor = null;
        repaint();
    });
    canvas.addEventListener('contextmenu', evt => evt.preventDefault());
    canvas.addEventListener('wheel', evt => {
        evt.preventDefault();
        const pixels = evt.deltaY * (evt.deltaMode === 1 ? 16 : evt.deltaMode === 2 ? height : 1);
        zoomAt(Math.exp(-Math.max(-600, Math.min(600, pixels)) * 0.002), eventPoint(evt));
    }, { passive: false });

    const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    canvas.addEventListener('keydown', evt => {
        if (evt.key === 'Escape') return cancel();
        if (!canDraw() || pending || evt.ctrlKey || evt.metaKey || evt.altKey) return;
        const direction = arrows[evt.key];
        if (!direction && !['Enter', ' '].includes(evt.key)) return;
        evt.preventDefault();
        const from = cursor || origin() || { x: Math.round(center.x), y: Math.round(center.y) };
        if (!direction) {
            if (!evt.repeat) select(from);
            return;
        }
        cursor = { x: from.x + direction[0], y: from.y + direction[1] };
        const point = screen(cursor);
        if (point.x < 16 || point.x > width - 16 || point.y < 16 || point.y > height - 16) center = { ...cursor };
        showHint(`当前格点（${cursor.x}，${cursor.y}），回车选择。`);
        repaint();
    });

    new ResizeObserver(resize).observe(canvas);
    window.addEventListener('resize', resize);
    resize();
    return { setState, resetView, cancel, zoomBy };
}
