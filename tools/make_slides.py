"""지민 발표 PDF → web/slides/ (슬라이드 이미지 + 대시보드가 들어간 발표 HTML).

python -P -X utf8 tools/make_slides.py "발표.pdf"
발표: 발표시작.bat → http://localhost:8770/slides/  (대시보드가 같은 서버라 실제 AI 호출 가능)
⚠️ 슬라이드에 학번이 있어 web/slides/ 는 .gitignore — 공개 저장소·Vercel에 올리지 않는다.
"""
import json, pathlib, sys
import fitz  # PyMuPDF

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "slides"
# 대시보드 화면 슬라이드 → (탭, 시장)
DASH = {4: ("how", "us"), 7: ("live", "ko"), 8: ("live", "ko"), 10: ("valid", "ko"), 12: ("biz", "ko")}
# PPT n장 바로 뒤에 끼워 넣는 대시보드 장 → (탭, 시장, 파일로 열 때 보일 캡처). 5장 페르소나 → 2 패널 소개
EXTRA = {5: [("panel", "ko", "x_panel.jpg")]}

pdf = fitz.open(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob("s*.jpg"): f.unlink()
slides = []
for i, page in enumerate(pdf, 1):
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))          # 960x540pt → 1920x1080
    pix.save(OUT / f"s{i:02d}.jpg", jpg_quality=88)
    title = next((l.strip() for l in page.get_text().splitlines() if l.strip()), "")
    s = {"img": f"s{i:02d}.jpg", "title": title}
    if i in DASH: s["tab"], s["mode"] = DASH[i]
    slides.append(s)
    for tab, mode, cap in EXTRA.get(i, []):                  # PPT에 없는 대시보드 장을 끼워 넣는다
        img = cap if (OUT / cap).exists() else s["img"]       # 파일로 열 때 보일 캡처(없으면 앞 장 그림)
        slides.append({"img": img, "title": f"대시보드 · {tab}", "tab": tab, "mode": mode})

html = (pathlib.Path(__file__).parent / "slides_template.html").read_text(encoding="utf-8")
(OUT / "index.html").write_text(html.replace("/*SLIDES*/[]", json.dumps(slides, ensure_ascii=False)), encoding="utf-8")
print(f"OK {len(slides)}장 → {OUT}  (대시보드 슬라이드: {sorted(DASH)})")

# 보기용 한 파일(그림을 안에 넣음): 더블클릭으로 열면 대시보드 자리는 화면 캡처로 보인다. 학번이 있어 제출/(gitignore)에만 둔다
import base64
emb = [dict(s, img="data:image/jpeg;base64," + base64.b64encode((OUT / s["img"]).read_bytes()).decode()) for s in slides]
view = ROOT / "제출" / "발표슬라이드_보기용.html"
view.write_text(html.replace("/*SLIDES*/[]", json.dumps(emb, ensure_ascii=False)), encoding="utf-8")
print(f"OK 보기용 → {view} ({view.stat().st_size // 1024}KB)")
