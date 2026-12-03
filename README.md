# 线棋 · Line Chess

高中时想把五子棋和围棋揉成一个游戏，就有了线棋。棋子是自己画出来的直线。你可以把自己的线接成长链，也可以用新线穿过旧线，把它整段吃掉。

![线棋五线连胜模式的实战棋盘，墨蓝和砖红棋手轮流接线](docs/board.png)

## 玩法

1. 创建棋房，选好人数和胜负规则。棋手坐满后自动开局。
2. 第一次落笔时，在方格纸上选两个不同的格点。以后每笔都从自己上一笔的终点出发。
3. 新线和旧线在双方线段的内部交叉时，整段旧线消失，新线留下。一笔可以吃掉多段，包括自己的线。碰到端点不会吃线，线段不能重叠。
4. 计分时，沿着自己的线段从端点走到端点。路线可以转弯，也可以接回被吃断后留下的旧线。三段或更多自己的线在同一个端点相接时，每条支线都数到分岔点为止。最长的那一条就是当前分数，每段最多计一次。

- **五线连胜**。先把五段线接成一条的棋手获胜。
- **限步比长**。每人走完约定步数后，盘面上最长连线更长的棋手获胜。同长则并列。

棋房支持 2–10 人。拖动棋盘可以平移，用滚轮或双指缩放。用键盘时，先聚焦棋盘，再按方向键选点、Enter 落点、Esc 取消起点。

## 本地运行

需要 Python 3.10 或更新版本。下载仓库后，在项目根目录执行。

macOS / Linux

```sh
git clone https://github.com/TheSatchel/LineChess.git
cd LineChess
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Windows PowerShell

```powershell
git clone https://github.com/TheSatchel/LineChess.git
cd LineChess
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

打开 [线棋大厅](http://127.0.0.1:18765)。同一台电脑可以开两个浏览器标签页，分别进入同一间棋房。macOS 安装依赖后也可以双击 [启动线棋.command](启动线棋.command)。

## 多人联网

同一局域网内，在启动命令后加 `--host 0.0.0.0`。让棋友用浏览器访问主机的局域网地址和端口 `18765`。在这个地址建房后，点击「邀请棋友」分享房间链接。

线上托管时，用一台实例运行一个 Python 进程。前端、FastAPI 和 WebSocket 由同一个服务提供。使用支持 WebSocket 的反向代理，并将公网 HTTPS 请求转给游戏进程。Python 托管平台可以用下面的命令启服，`PORT` 由平台提供。

```sh
python -m uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
```

房间和棋局保存在进程内存里。玩家短暂断线会保留座位约五分钟。进程休眠、重启或重新部署时，现有棋局会清空。

## 规则测试

```sh
python -m unittest discover -v
```

测试覆盖交叉吃线、端点接触、绕回旧线完成五连、分叉计分、限步胜负、平局和再来一局。棋盘和大厅读取同一份服务端棋局状态。
