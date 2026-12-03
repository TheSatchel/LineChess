# 线棋 · Line Chess

高中时想把五子棋和围棋揉成一个游戏，就有了线棋。棋子是自己画的直线。你可以把自己的线接成长链，也可以用新线穿过对方的旧线，把它整段吃掉。

**[在线试玩](http://s4.kokobot.cn:18765/)** · [玩法](#玩法) · [本地运行](#本地运行) · [自行托管](#自行托管)

![五线连胜模式的实战棋盘，墨蓝和砖红棋手轮流落笔](docs/board.png)

## 开一局

1. 打开大厅，填写昵称并选择线色。
2. 创建棋房，选择 **2–10 人**和胜负规则。
3. 点击「邀请棋友」，把房间链接发给朋友。棋手坐满后自动开局。

想自己练棋时，进房间后点击「邀请 AI」。每点一次，房主就给一个空位加上一位电脑棋手。双人房加一位就能开局，也可以在多人房里让朋友和 AI 一起下。

想先看看什么叫吃线，可以在大厅的「一笔吃线」里点击「落下红线」。

## 玩法

- **接线**。第一笔选两个不同的格点。之后每笔从自己上一笔的终点出发。
- **交叉与吃线**。新线穿过对手线段的内部时，整条旧线消失，一次可以吃掉多段。自己的线互相穿过时，两条线都保留，交点不作接线端点。端点相碰时保留两条线，落笔时避开重叠的路径。
- **数连线**。自己的两段线首尾相接时，可以沿着端点继续数，也可以转弯。三段或更多自己的线在同一个端点岔开时，每条支线各自数到岔口。比如三条支线分别有 2、1、1 段，你的最长连线就是 **2 段**。被吃断后接回的旧线也算，每段最多计一次。

两种胜负规则都按盘面上自己的最长连线计算。

- **五线连胜**。先接成五段的棋手获胜。
- **限步比长**。每人走完约定步数后比较最长连线。同长并列。

拖动棋盘可以平移，滚轮或双指可以缩放。键盘操作时，先聚焦棋盘，再按方向键选格点，按 Enter 落点，按 Esc 取消选点。

## 本地运行

安装 Python 3.10 或更新版本。第一次运行先克隆仓库。

```sh
git clone https://github.com/TheSatchel/LineChess.git
cd LineChess
```

**macOS / Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

打开 [本地大厅](http://127.0.0.1:18765)。同一台电脑上可以开两个标签页，分别进入同一间棋房。macOS 安装依赖后也可以双击 [启动线棋.command](启动线棋.command)。

## 自行托管

**局域网对战**。在本地启动命令后加上 `--host 0.0.0.0`。让棋友从浏览器访问主机的局域网地址和端口 `18765`。

**部署到服务器**。前端、FastAPI 和 WebSocket 由同一个 Python 进程提供。托管平台提供 `PORT` 时，可以用以下命令启动。配置反向代理时，把页面和 WebSocket 请求转发到同一个进程。

```sh
python -m uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
```

房间和棋局保存在进程内存里。玩家短暂断线时，服务会保留座位约五分钟。服务重启、休眠或重新部署时，棋局会清空。

## 规则测试

在项目根目录使用虚拟环境的 Python 执行 `-m unittest discover -v`。

- macOS / Linux 执行 `.venv/bin/python -m unittest discover -v`。
- Windows 执行 `.\.venv\Scripts\python.exe -m unittest discover -v`。

测试覆盖整段吃线、端点相碰、接回旧线完成五连、岔口计分、限步平局和再来一局。
