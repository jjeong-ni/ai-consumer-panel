"""노트북 결과물(results/) → 두 배포본(hf/, web/)으로 복사·변환. pandas 없이 돈다.

사용:  python tools/sync.py            (results/ 사용)
       python tools/sync.py <폴더>     (다른 결과 폴더, 예: 화면 확인용 mock)

results/ 에 넣을 것 (노트북 03 결과):
  personas.json 또는 personas_auto.json, panel_summary.csv, panel_topic_js.csv, panel_eval_by_cell.csv
"""
import csv
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"
HF, WEB = ROOT / "hf" / "src" / "data", ROOT / "web" / "data"


def read_csv(name):
    f = SRC / name
    if not f.exists():
        return None
    with open(f, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for k, v in r.items():
            try:
                r[k] = float(v)
            except (TypeError, ValueError):
                pass
    return rows


def main():
    for d in (HF, WEB):
        d.mkdir(parents=True, exist_ok=True)
        (d / "MOCK").unlink(missing_ok=True)

    pfile = SRC / "personas.json" if (SRC / "personas.json").exists() else SRC / "personas_auto.json"
    if not pfile.exists():
        sys.exit(f"페르소나 파일이 없어요: {SRC}/personas(_auto).json — 노트북 03을 먼저 돌리세요")
    for d in (HF, WEB):
        shutil.copy(pfile, d / "personas.json")
        if (SRC / "MOCK").exists():
            (d / "MOCK").touch()

    # 공통 로직: web/panel_core.py 가 원본 → hf/src/panel.py 로 복사
    shutil.copy(ROOT / "web" / "panel_core.py", ROOT / "hf" / "src" / "panel.py")

    # Streamlit 은 CSV 그대로, 웹은 JSON 으로
    for name in ("panel_summary.csv", "panel_topic_js.csv", "panel_eval_by_cell.csv", "panel_voice_similarity.csv"):
        rows = read_csv(name)
        if rows is None:
            print(f"  (없음) {name}")
            continue
        shutil.copy(SRC / name, HF / name)
        (WEB / name.replace(".csv", ".json")).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    # 단계별 코드 → code_steps.json (두 배포본 공통)
    os.environ["PANEL_DATA"] = str(WEB)
    sys.path.insert(0, str(ROOT / "tools"))
    from code_steps import STEPS
    js = json.dumps(STEPS, ensure_ascii=False, indent=1)
    for d in (HF, WEB):
        (d / "code_steps.json").write_text(js, encoding="utf-8")

    sync_korea()
    print(f"OK {SRC} -> hf/src/data, web/data  (MOCK={'예' if (SRC / 'MOCK').exists() else '아니오'})")


def sync_korea():
    """한국판(원화 모드): results_ko/ → web/data/ (Vercel판만). 페르소나 + 03 한국판 토픽 거리(있으면)."""
    KO = ROOT / "results_ko"
    if (KO / "personas_ko.json").exists():
        shutil.copy(KO / "personas_ko.json", WEB / "personas_ko.json")
    if (KO / "rating_check_ko.json").exists():
        shutil.copy(KO / "rating_check_ko.json", WEB / "rating_check_ko.json")
    for f in (KO / "panel_topic_js_ko.csv", ROOT / "panel_topic_js_ko.csv"):
        if f.exists():
            with open(f, encoding="utf-8-sig") as fh:
                rows = [{k: (float(v) if k in ("persona", "control") else v) for k, v in r.items()} for r in csv.DictReader(fh)]
            (WEB / "panel_topic_js_ko.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            break


if __name__ == "__main__":
    main()
