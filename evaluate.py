"""평가셋 채점.

  python3 evaluate.py            조정용(dev) 채점
  python3 evaluate.py holdout    고치기를 마친 뒤 한 번만
"""
import csv
import json
import sys
import time
from pathlib import Path

from router import MODEL, ROUTES, classify, gate

HERE = Path(__file__).resolve().parent


def main(split):
    rows = [r for r in csv.DictReader(open(HERE / "data" / "evalset.csv", encoding="utf-8-sig")) if r["split"] == split]
    matrix = {g: dict.fromkeys(ROUTES, 0) for g in ROUTES}
    wrong, missed, extra, start = [], 0, 0, time.time()
    for r in rows:
        d = classify(r["input"])
        escalate = "Y" if gate(d)[0] else "N"
        matrix[r["route"]][d["route"]] += 1
        missed += r["escalate"] == "Y" and escalate == "N"
        extra += r["escalate"] == "N" and escalate == "Y"
        if d["route"] != r["route"] or escalate != r["escalate"]:
            wrong.append({"id": r["id"], "input": r["input"], "gold": [r["route"], r["escalate"]],
                          "pred": [d["route"], escalate], "confidence": d["confidence"]})

    f1 = []
    for c in ROUTES:
        tp = matrix[c][c]
        fp = sum(matrix[g][c] for g in ROUTES) - tp
        fn = sum(matrix[c].values()) - tp
        f1.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    right = sum(matrix[c][c] for c in ROUTES)
    print(f"{MODEL} / {split} {len(rows)}건 / {time.time() - start:.0f}초")
    print(f"범주 정확도 {right}/{len(rows)} = {right / len(rows):.1%}, macro F1 {sum(f1) / len(f1):.3f}")
    print("혼동 행렬 (행=정답, 열=예측)")
    print(f"{'':10}" + "".join(f"{c:>10}" for c in ROUTES))
    for g in ROUTES:
        print(f"{g:10}" + "".join(f"{matrix[g][c]:>10}" for c in ROUTES))
    print(f"넘기기: 놓침 {missed}건, 불필요하게 넘김 {extra}건")
    for w in wrong:
        print(json.dumps(w, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
