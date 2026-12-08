"""한국 화장품 리뷰 → 우리 표준 형식(korea_reviews.csv)으로 바꾸는 스크립트.

표준 형식 (한국판 노트북 01·03이 읽는 열)
  review_id, review_text, skin_type, skin_source, aspects, rating, product_name, brand_name, price_krw, source
  - review_text 만 필수. 나머지는 없으면 빈칸.
  - skin_type: dry / oily / combination / sensitive / normal / unknown
    리뷰에 피부 타입 칸이 없으면 본문에서 찾는다("건성인데", "수부지라" …) → skin_source = "text"

지원하는 입력
  1) --hf   : Hugging Face 공개 데이터 je1lee/aspect_with_reason_cosmetics_v0.1
              (한국어 화장품 리뷰 45,050건 + 속성 라벨. 별점·제품명 없음. 라이선스 표기 없음 → 수업 과제용으로만)
  2) --csv  : 직접 모은 CSV (AI Hub 속성기반 감정분석 데이터를 CSV로 바꾼 것, 팀이 모은 리뷰 등)
              --map "리뷰내용=review_text,별점=rating,피부타입=skin_type,상품명=product_name" 처럼 열 이름을 맞춰 준다

사용
  python -X utf8 tools/korea_prepare.py --hf raw_data/korea            # parquet 2개가 있는 폴더
  python -X utf8 tools/korea_prepare.py --csv 내파일.csv --map "리뷰=review_text,평점=rating"
결과: raw_data/korea/korea_reviews.csv
"""
import argparse
import os
import re
import sys

import pandas as pd

# 본문에서 피부 타입 찾기 — 순서가 중요(복합성·수부지를 지성·건성보다 먼저)
SKIN_RULES = [
    ("combination", r"복합성|수부지|복합\s?피부|수분\s?부족\s?지성"),
    ("sensitive", r"민감성|민감한\s?피부|예민한\s?피부|피부가\s?(?:예민|민감)"),
    ("dry", r"악건성|건성|건조한\s?피부|피부가\s?건조"),
    ("oily", r"지성|개기름|피지가\s?많|기름이\s?많은\s?피부"),
    ("normal", r"중성\s?피부|중성이"),
]
SKIN_KO = {"dry": "건성", "oily": "지성", "combination": "복합성", "sensitive": "민감성", "normal": "중성"}
SKIN_FROM_LABEL = {"건성": "dry", "지성": "oily", "복합성": "combination", "민감성": "sensitive", "중성": "normal",
                   "dry": "dry", "oily": "oily", "combination": "combination", "sensitive": "sensitive", "normal": "normal"}
COLS = ["review_id", "review_text", "skin_type", "skin_source", "aspects", "rating",
        "product_name", "brand_name", "price_krw", "source"]


HAIR = r"두피|모발|샴푸|린스|트리트먼트|염색|머리카락|헤어|탈모|면도"   # 머리·면도 제품의 '지성 두피' 등은 피부 타입이 아님


def skin_from_text(t: str) -> str:
    if re.search(HAIR, t):
        return "unknown"
    for skin, pat in SKIN_RULES:
        if re.search(pat, t):
            return skin
    return "unknown"


def from_hf(folder: str) -> pd.DataFrame:
    parts = []
    import glob
    files = sorted(glob.glob(os.path.join(folder, "*.parquet")))   # train*.parquet, validation*.parquet 무엇이든
    if not files:
        sys.exit(f"{folder}에 parquet 파일이 없습니다.")
    for p in files:
        try:
            parts.append(pd.read_parquet(p))
        except ImportError:  # 이 PC는 pyarrow parquet DLL이 막혀 fastparquet로
            parts.append(pd.read_parquet(p, engine="fastparquet"))
    d = pd.concat(parts, ignore_index=True)
    out = pd.DataFrame({
        "review_text": d.instruction.str.extract(r"Review : (.*?)\n\nAnswer", flags=re.S)[0].str.strip(),
        "aspects": d.output.apply(lambda s: "|".join(sorted(set(re.findall(r"Aspect: ([^,]+),", s))))),
    })
    out["source"] = "hf:je1lee/aspect_with_reason_cosmetics_v0.1"
    return out


def from_csv(path: str, mapping: str) -> pd.DataFrame:
    d = pd.read_csv(path)
    ren = dict(kv.split("=") for kv in mapping.split(",") if "=" in kv) if mapping else {}
    d = d.rename(columns=ren)
    if "review_text" not in d:
        sys.exit(f"review_text 열이 없습니다. --map 으로 알려 주세요. 지금 열: {list(d.columns)}")
    d["source"] = os.path.basename(path)
    return d


def finish(d: pd.DataFrame) -> pd.DataFrame:
    d = d.dropna(subset=["review_text"]).copy()
    d["review_text"] = d.review_text.astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    d = d[d.review_text.str.len() >= 10].drop_duplicates(subset=["review_text"])
    if "skin_type" in d and d.skin_type.notna().any():          # 피부 타입 칸이 있으면 그걸 먼저
        d["skin_type"] = d.skin_type.astype(str).str.strip().map(SKIN_FROM_LABEL)
        d["skin_source"] = d.skin_type.notna().map({True: "label", False: ""})
    else:
        d["skin_type"], d["skin_source"] = None, ""
    miss = d.skin_type.isna()
    d.loc[miss, "skin_type"] = d.loc[miss, "review_text"].map(skin_from_text)
    d.loc[miss & (d.skin_type != "unknown"), "skin_source"] = "text"
    for c in COLS:
        if c not in d:
            d[c] = None
    d["review_id"] = range(1, len(d) + 1)
    return d[COLS]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hf", help="je1lee parquet 2개가 있는 폴더")
    ap.add_argument("--csv", help="직접 모은 CSV")
    ap.add_argument("--map", default="", help='열 이름 맞추기 "원래이름=review_text,..."')
    ap.add_argument("--out", default="raw_data/korea/korea_reviews.csv")
    a = ap.parse_args()
    frames = []
    if a.hf:
        frames.append(from_hf(a.hf))
    if a.csv:
        frames.append(from_csv(a.csv, a.map))
    if not frames:
        sys.exit("--hf 또는 --csv 중 하나는 필요합니다.")
    df = finish(pd.concat(frames, ignore_index=True))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    df.to_csv(a.out, index=False, encoding="utf-8-sig")
    print(f"저장 {a.out} · {len(df):,}건")
    print("피부 타입:", {SKIN_KO.get(k, k): int(v) for k, v in df.skin_type.value_counts().items()})
    print("별점 있는 리뷰:", int(df.rating.notna().sum()))
