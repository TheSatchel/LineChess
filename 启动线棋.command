#!/bin/zsh
cd -- "${0:A:h}" || exit 1
port=${LINECHESS_PORT:-18765}
url="http://127.0.0.1:$port"
if curl -fsS --max-time 1 "$url/api/rules" 2>/dev/null | grep -q '"id":"five"'; then
  open "$url"
  exit 0
fi
if [[ ! -x .venv/bin/python ]]; then
  echo "需要 Python 3.10 或更新版本。请先在本目录安装 requirements.txt 中的依赖。"
  exit 1
fi
(
  for attempt in {1..40}; do
    if curl -fsS --max-time 1 "$url/api/rules" 2>/dev/null | grep -q '"id":"five"'; then
      open "$url"
      break
    fi
    sleep 0.25
  done
) &
exec .venv/bin/python main.py --port "$port"
