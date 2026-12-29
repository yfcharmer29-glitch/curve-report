#!/usr/bin/env python3
"""리포트가 다룬 종목을 차트 작업대의 관심종목으로 넘겨요(app/bench/story.json). AI는 쓰지 않아요.

쓰는 법: python3 scripts/bench_story.py report.json --made 2026-12-28 --basis 2026-12-24
  made는 리포트를 낸 날, basis는 그 리포트가 쓴 마지막 종가의 날이에요.

- deep     집중 관찰: 맨 앞에 세운 카드(picks)를 리포트의 차례대로
- stories  시나리오: 글 속의 이야기마다 제목과 종목, 접을 조건(check의 down). short('반도체 반등'처럼 짧은 주식 용어)가 있으면 그 이름을 써요
- also     기타: 카드는 있지만 앞에 세우지 않은 종목(rest)과, 얼마 전까지 앞에 있던 종목
- inds     업종 대장주: 리포트가 고른 업종 대표(inds의 rep)와, 돈의 흐름을 볼 때 쓴 묶음(groups). 묶음의 대표는 시세를 받을 때 거래대금으로 골라요
카드의 dn은 시나리오를 접을 가격이에요. 다만 dn에 이름(name)이 있으면 더 내려올 때 살펴볼 가격대라서 접을 가격으로 치지 않아요.
언제 빠지는지는 scripts/bench_update.py의 track()이 날마다 종가로 정해요. 보유 종목이나 금액은 적지 않아요.
"""
import argparse
import json
import os
import re

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "bench", "story.json")
GAP = 5        # 리포트에 이만큼 이어서 안 나오면 빼요. 임시로 정한 값
clean = lambda t: re.sub(r"\{[^{}]*\}", "", t or "").strip()          # 글 속의 {숫자 확인표}를 지워요


def fold(card):
    d = card.get("dn") or {}
    return dict(fold=d["price"]) if d.get("price") and not d.get("name") else {}


def build(R, made, basis, old):
    old = old or {}
    n = old.get("n", 0) + (made != old.get("made"))
    again = made == old.get("made")                                       # 같은 날 리포트를 고쳐 다시 넘길 때
    now, late = dict(n=n, basis=basis, last=made), lambda q: n - q["n"] < GAP and not (again and q["n"] == n)
    named = {q["title"]: q["name"] for q in old.get("stories", [])}
    stories = {}
    for part in R.get("body") or []:
        for b in part.get("blocks") or []:
            q = b.get("story") or {}
            if q.get("title") and q.get("tks"):
                t = clean(q["title"])
                stories[t] = dict(name=clean(q.get("short")) or named.get(t) or t, title=t, tks=q["tks"], fold=(q.get("check") or {}).get("down") or [], **now)
    deep = [dict(t=p["tk"], why=clean(p.get("tag")), **fold(p)) for p in R.get("picks") or []]
    also = {p["tk"]: dict(t=p["tk"], why=clean(p.get("tag")), **fold(p), **now) for p in R.get("rest") or []}
    inds = {p["name"]: dict(name=p["name"], tks=[p["rep"]], **fold(p), **now) for p in R.get("inds") or []}
    for g in R.get("groups") or []:
        if not g.get("hide") and g["name"] not in inds and g["name"] not in g["tks"]:
            inds[g["name"]] = dict(name=g["name"], tks=g["tks"], **now)
    # 오늘 안 나온 것은 얼마 동안 그대로 두어요. 앞에 세웠던 종목은 '기타'로 내려와요
    front = {q["t"] for q in deep} | set(also)
    if not again:
        for q in old.get("deep", []):
            if q["t"] not in front:
                also[q["t"]] = dict(q, n=old["n"], basis=old["basis"], last=old["made"])
    for q in old.get("also", []):
        if q["t"] not in front and q["t"] not in also and late(q):
            also[q["t"]] = q
    for key, new, was in (("title", stories, old.get("stories", [])), ("name", inds, old.get("inds", []))):
        for q in was:
            if q[key] not in new and late(q):
                new[q[key]] = q
    return dict(fmt=1, n=n, made=made, basis=basis, deep=deep, stories=list(stories.values()), also=list(also.values()), inds=list(inds.values()))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("report")
    a.add_argument("--made", required=True)
    a.add_argument("--basis", required=True)
    a.add_argument("--out", default=OUT)
    a = a.parse_args()
    old = json.load(open(a.out, encoding="utf-8")) if os.path.exists(a.out) else None
    o = build(json.load(open(a.report, encoding="utf-8")), a.made, a.basis, old)
    row = lambda v: json.dumps(v, ensure_ascii=False)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("{\n" + ",\n".join(f' "{k}": ' + ("[\n  " + ",\n  ".join(map(row, v)) + "\n ]" if isinstance(v, list) and v else row(v)) for k, v in o.items()) + "\n}\n")
    print(f"집중 관찰 {len(o['deep'])}개, 시나리오 {len(o['stories'])}개, 기타 {len(o['also'])}개, 업종 {len(o['inds'])}개")


if __name__ == "__main__":
    main()
