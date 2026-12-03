const guide = document.getElementById('guide');
document.getElementById('open-guide').addEventListener('click', () => guide.showModal());
document.getElementById('close-guide').addEventListener('click', () => guide.close());
guide.addEventListener('click', event => {
  if (event.target !== guide) return;
  const rect = guide.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right ||
      event.clientY < rect.top || event.clientY > rect.bottom) guide.close();
});

const mode = document.getElementById('rule-select');
function describeMode() {
  document.getElementById('mode-description').textContent = mode.value === 'limited'
    ? '每人走完约定步数后，比较各自在棋盘上的最长连线。'
    : '先把自己的五段线首尾接成一条，就赢。可以转弯。';
}
mode.addEventListener('change', describeMode);
describeMode();

const canvas = document.getElementById('lesson-board');
const caption = document.getElementById('lesson-caption');
const button = document.getElementById('lesson-move');
let played = false;
const bluePoints = [[-4,1], [-2,-1], [2,1], [4,-1]];
const redPoints = [[-3,2], [0,2], [0,-2]];
function drawExample() {
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const resolution = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * resolution);
  canvas.height = Math.round(height * resolution);
  const ctx = canvas.getContext('2d');
  ctx.scale(resolution, resolution);
  const unit = Math.min(33, (height - 40) / 4, (width - 30) / 9);
  const cx = Math.round(width / 2), cy = Math.round(height / 2);
  const screen = ([x,y]) => [cx + x * unit, cy + y * unit];
  ctx.strokeStyle = '#cdd6e4';
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = cx % unit; x < width; x += unit) { ctx.moveTo(x,0); ctx.lineTo(x,height); }
  for (let y = cy % unit; y < height; y += unit) { ctx.moveTo(0,y); ctx.lineTo(width,y); }
  ctx.stroke();
  const blue = '#274b8b', red = '#a34232';
  function segment(a, b, color, preview = false) {
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = preview ? 2.2 : 4;
    ctx.lineCap = 'round';
    ctx.setLineDash(preview ? [5,6] : []);
    ctx.moveTo(...screen(a)); ctx.lineTo(...screen(b)); ctx.stroke();
    ctx.setLineDash([]);
  }
  function dot(p,color,hollow = false) {
    ctx.beginPath(); ctx.arc(...screen(p),4.8,0,2 * Math.PI);
    ctx.fillStyle = hollow ? '#e8edf5' : color;
    ctx.fill(); ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.stroke();
  }
  bluePoints.slice(1).forEach((p,i) => {
    if (!played || i !== 1) segment(bluePoints[i],p,blue);
  });
  segment(redPoints[0],redPoints[1],red);
  segment(redPoints[1],redPoints[2],red,!played);
  bluePoints.forEach(p => dot(p,blue));
  redPoints.forEach((p,i) => dot(p,red,i === 2 && !played));
}
button.addEventListener('click', () => {
  played = !played;
  button.textContent = played ? '摆回原位' : '落下红线';
  caption.textContent = played ? '中间一段被吃掉，蓝线的最长连线从 3 段变为 1 段。' : '试着落下红线，看看蓝线还剩几段。';
  canvas.setAttribute('aria-label', played ? '红线已经落下。蓝色还剩两段，互不相连，最长一段。' : '蓝线已有三段，红线准备穿过中间一段。');
  drawExample();
});
new ResizeObserver(drawExample).observe(canvas);
