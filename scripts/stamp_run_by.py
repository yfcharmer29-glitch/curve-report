"""실행자 표기 도장 (claude-week · 2026-12-14)

판정·감사 결과 JSON에 누가 돌렸는지만 덧붙여요. 내용 칸은 하나도 건드리지 않아요.
  python scripts/stamp_run_by.py data/neon_judge.json --run-by claude-code --set judge_model=sonnet --set news_model=claude-code
  python scripts/stamp_run_by.py data/audit.json --run-by claude-code --set auditor_model=sonnet
파일 이름은 그대로 둬요(다음 주 안티그래비티가 같은 이름으로 읽어요).
"""
import argparse
import json
import sys

ALLOWED_KEYS = {"judge_model", "auditor_model", "news_model"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--run-by", required=True)
    ap.add_argument("--set", action="append", default=[], help="key=value (judge_model·auditor_model·news_model만)")
    a = ap.parse_args()

    with open(a.path, "r", encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict):
        print(f"[오류] JSON 맨 위가 객체가 아니에요: {a.path}", file=sys.stderr)
        sys.exit(1)

    doc["run_by"] = a.run_by
    for kv in a.set:
        k, sep, v = kv.partition("=")
        if not sep or k not in ALLOWED_KEYS:
            print(f"[오류] 받을 수 없는 칸이에요: {kv}", file=sys.stderr)
            sys.exit(1)
        doc[k] = v

    with open(a.path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"STAMPED {a.path}: run_by={a.run_by} " + " ".join(a.set))


if __name__ == "__main__":
    main()
