"""발표 당일 시연 — 내 노트북에서 대시보드를 띄우고, AI는 Claude 구독으로 부른다(API 키·요금 없음).

web/ 의 화면과 서버 코드(api/panel.py, panel_core.py)를 그대로 쓰고, 바꾸는 것은 두 가지뿐이다.
  - Claude API 호출  → `claude -p` (구독 로그인)
  - GitHub 기록 토큰 → `gh` CLI 로그인

실행: 시연시작.bat 더블클릭  (또는 python -P -X utf8 tools/demo_local.py)
준비: claude auth login --claudeai  /  gh auth login
"""
import argparse, ctypes, importlib.util, json, os, shutil, subprocess, sys, tempfile, threading, time, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8770)
ap.add_argument("--no-open", action="store_true")
ap.add_argument("--open", default="", help="열 경로 (예: slides/ = 발표 슬라이드)")
ap.add_argument("--no-record", action="store_true", help="연습용: GitHub에 기록하지 않는다")
args = ap.parse_args()

# API 키를 물려받지 않게 지운다 → 구독으로만 돈다
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
_DEMO_DIR = os.path.join(os.path.expanduser("~"), ".claude-demo")   # 시연 전용 계정(jjeongni1241) 로그인 폴더
if os.path.isdir(_DEMO_DIR):
    ENV["CLAUDE_CONFIG_DIR"] = _DEMO_DIR
CLAUDE, GH = shutil.which("claude"), shutil.which("gh")
EMPTY = tempfile.mkdtemp(prefix="panel_")
REPO = "jjeong-ni/ai-consumer-panel"


def run(cmd, timeout, **kw):
    return subprocess.run(cmd, env=ENV, capture_output=True, text=True, encoding="utf-8", timeout=timeout, **kw)


def check_login():
    if not CLAUDE:
        return "claude 명령이 없어요"
    try:
        st = json.loads(run([CLAUDE, "auth", "status"], 30).stdout)
    except Exception as e:
        return f"로그인 확인 실패: {type(e).__name__}"
    print(f"[시연 계정] {st.get('email')}  (로그인 폴더: {ENV.get('CLAUDE_CONFIG_DIR', '기본')})", flush=True)
    return None if st.get("authMethod") == "claude.ai" else "구독 로그인이 안 됨 → 터미널에서  claude auth login --claudeai"


class LocalClaude:
    """anthropic.Anthropic() 자리에 들어가는 대역. panel_core.ask_panel 이 쓰는 만큼만 흉내 낸다."""
    def __init__(self):
        self.beta = NS(messages=NS(create=self.create))

    def create(self, *, model, system, messages, output_config, **_):
        p = run([CLAUDE, "-p", "--model", model, "--effort", output_config["effort"], "--safe-mode", "--tools", "",
                 "--no-session-persistence", "--output-format", "json", "--system-prompt", system,
                 "--json-schema", json.dumps(output_config["format"]["schema"])],
                120, input=messages[0]["content"], cwd=EMPTY)
        r = json.loads(p.stdout)
        if r.get("is_error") or not r.get("structured_output"):
            print("  ! AI 호출 실패:", str(r.get("result"))[:300])
            raise RuntimeError("claude")
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(r["structured_output"]))])


def gh_api(method, path, body=None):
    p = run([GH, "api", "-X", method, f"repos/{REPO}/{path}", *(["--input", "-"] if body else [])], 15,
            input=json.dumps(body) if body else None)
    if p.returncode:
        raise RuntimeError(p.stderr[:200])
    return json.loads(p.stdout)


sys.modules.setdefault("anthropic", NS(Anthropic=LocalClaude))   # 이 PC에 anthropic 패키지가 없어도 된다
os.environ.pop("DEMO_PASSCODE", None)                            # 내 노트북에서만 열리므로 비밀번호가 필요 없다
sys.path.insert(0, str(WEB))
import panel_core  # noqa: E402
panel_core.anthropic = NS(Anthropic=LocalClaude)
panel_core._gh = gh_api
panel_core.live_on = lambda: True
panel_core.storage_on = lambda: bool(GH) and not args.no_record


def load(name):
    spec = importlib.util.spec_from_file_location(f"api_{name}", WEB / "api" / f"{name}.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.handler


Panel, Runs, Brief = load("panel"), load("runs"), load("brief")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(WEB), **k)
    _send = Panel._send

    def local(self):   # 다른 사이트가 이 주소를 몰래 부르지 못하게
        host = f"localhost:{args.port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_POST(self):
        if self.path not in ("/api/panel", "/api/brief") or not self.local():
            return self.send_error(403)
        if self.path == "/api/brief":
            print("  기획안 읽는 중…"); return Brief.do_POST(self)
        t = time.time(); print("  패널에게 묻는 중…")
        Panel.do_POST(self)
        print(f"  끝 ({time.time() - t:.0f}초)")

    def do_GET(self):
        if self.path.split("?")[0] == "/api/runs":
            return Runs.do_GET(self) if self.local() else self.send_error(403)
        super().do_GET()

    def end_headers(self):
        if not self.path.startswith("/api/"): self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a): pass


url = f"http://localhost:{args.port}/{args.open.lstrip('/')}"
try:
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
except OSError:
    print(f"이미 켜져 있어요 → {url}")
    if not args.no_open: webbrowser.open(url)
    sys.exit()
if os.name == "nt":
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)   # 시연 중 화면이 꺼지거나 잠들지 않게
bad = check_login()
print("\n  AI 소비자 패널 — 시연용\n")
print("  [X] " + bad if bad else "  [OK] Claude 구독 로그인")
print("  [OK] GitHub 기록 켜짐" if panel_core.storage_on() else "  [-] GitHub 기록 꺼짐")
print(f"\n  주소: {url}\n  이 창은 닫지 마세요. 끝낼 때만 닫으면 됩니다.\n", flush=True)
if not args.no_open:
    threading.Timer(0.5, webbrowser.open, [url]).start()
server.serve_forever()
