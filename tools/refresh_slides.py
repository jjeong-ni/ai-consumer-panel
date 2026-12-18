"""발표시작.bat이 먼저 부른다: 제출/ 폴더의 최신 '…최종.pdf'가 web/slides보다 새것이면 슬라이드를 다시 만든다.
(PDF를 고치고 나서 make_slides.py를 따로 안 돌려도 발표 화면이 최신 PDF를 쓰게 한다.)"""
import pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
pdfs = sorted((ROOT / "제출").glob("*최종.pdf"), key=lambda p: p.stat().st_mtime)
idx = ROOT / "web" / "slides" / "index.html"
if not pdfs:
    print("[슬라이드] 제출/ 에 '최종.pdf'가 없어 기존 슬라이드를 그대로 씁니다.")
elif idx.exists() and idx.stat().st_mtime >= pdfs[-1].stat().st_mtime:
    print(f"[슬라이드] 최신 상태입니다 ({pdfs[-1].name})")
else:
    print(f"[슬라이드] {pdfs[-1].name} 로 슬라이드를 다시 만듭니다…")
    r = subprocess.run([sys.executable, "-P", "-X", "utf8", str(ROOT / "tools" / "make_slides.py"), str(pdfs[-1])])
    if r.returncode:
        print("[슬라이드] 다시 만들기에 실패했습니다. 기존 슬라이드로 계속합니다.")
