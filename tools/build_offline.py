"""USB용 오프라인 파일 만들기: dist/ 에 대시보드 한 파일 + 발표자 화면.

web/data/*.json 을 index.html 안에 넣어 fetch 없이 열리게 한다 (더블클릭으로 열림).
미리 돌려 둔 라이브 결과는 web/data/demo_results.json (리스트) 에 넣어 두면 같이 들어간다.
글꼴·코드 색칠은 인터넷이 없으면 기본 글꼴로 대체된다 (내용은 그대로).
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, DIST = ROOT / "web", ROOT / "dist"
DIST.mkdir(exist_ok=True)

data = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in (WEB / "data").glob("*.json")}
data["MOCK"] = (WEB / "data" / "MOCK").exists()
html = (WEB / "index.html").read_text(encoding="utf-8")
inject = "<script>window.__DATA = " + json.dumps(data, ensure_ascii=False).replace("</", r"<\/") + ";</script>\n"
html = html.replace("<script>\nconst SKIN", inject + "<script>\nconst SKIN", 1)
(DIST / "대시보드_오프라인.html").write_text(html, encoding="utf-8")
shutil.copy(ROOT / "presenter" / "presenter.html", DIST / "발표자화면.html")
shutil.copy(ROOT / "presenter" / "presenter.html", WEB / "presenter.html")   # 학교 컴퓨터에서 주소로 열기: /presenter.html
print("OK dist/:", [p.name for p in DIST.iterdir()], "MOCK" if data["MOCK"] else "")
