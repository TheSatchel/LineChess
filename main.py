import argparse

import uvicorn

from config import HOST, PORT


def run_app():
    parser = argparse.ArgumentParser(description="启动线棋棋室")
    parser.add_argument("--host", default=HOST, help="监听地址（局域网可用 0.0.0.0）")
    parser.add_argument("--port", type=int, default=PORT, help="监听端口")
    args = parser.parse_args()
    local_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"线棋棋室  http://{local_host}:{args.port}", flush=True)
    uvicorn.run("backend.main:app", host=args.host, port=args.port,
                log_level="warning", access_log=False)


if __name__ == "__main__":
    run_app()
