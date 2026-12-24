"""기준 시험 명령: bench 목록 | bench 번호 이름 — 한국어 주문 기준 시험 세트(기준시험.json)에 만든 물건이 맞는지 본다.
요청을 AI에게 주고 만든 결과가 기대 크기·구멍 수·조각 수에 맞는지 확인해, 고칠 때마다 품질이 떨어졌는지 알아본다."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = "※ 참고용이며 안전을 보증하지 않습니다."


def 사례():
    return json.loads((HERE / "기준시험.json").read_text(encoding="utf-8"))["사례"]


def 맞추기(case, info):
    """(통과 여부, 줄들). 크기는 순서를 맞춰 비교한다."""
    줄, 통과 = [], True
    기대 = case.get("크기_mm")
    if 기대:
        a, b, tol = sorted(info["크기_mm"]), sorted(기대), case.get("허용_mm", 1)
        차 = [abs(x - y) for x, y in zip(a, b)]
        ok = all(d <= tol for d in 차)
        통과 &= ok
        줄.append(f"{'맞음' if ok else '다름'}: 크기 기대 {' x '.join(f'{v:g}' for v in b)} / 실제 {' x '.join(f'{v:g}' for v in a)} (허용 ±{tol:g}mm)")
    else:
        줄.append("크기: 정해진 기대값이 없어 비교하지 않았습니다(" + case.get("메모", "") + ")")
    if "조각수" in case:
        ok = info.get("조각수") == case["조각수"]
        통과 &= ok
        줄.append(f"{'맞음' if ok else '다름'}: 조각 수 기대 {case['조각수']} / 실제 {info.get('조각수')}")
    if "구멍수" in case:
        n = len(info.get("구멍") or [])
        ok = n == case["구멍수"]
        통과 &= ok
        줄.append(f"{'맞음' if ok else '다름'}: 구멍 수 기대 {case['구멍수']} / 실제 {n}")
    return 통과, 줄


def cmd_bench(번호="", 이름="", *_):
    rows = 사례()
    if not 번호 or 번호 == "목록":
        print("한국어 주문 기준 시험 세트(쓰는 법: bench 번호 이름 — 그 요청으로 만든 프로젝트가 맞는지 확인)")
        for c in rows:
            print(f"- {c['번호']}번: {c['요청']}")
        return
    try:
        c = next(x for x in rows if str(x["번호"]) == str(번호))
    except StopIteration:
        sys.exit(f"{번호}번 사례가 없습니다. bench 목록으로 번호를 보세요.")
    if not 이름:
        sys.exit("쓰는 법: bench 번호 이름   예: bench 5 구멍판")
    k = __import__("kcad")
    done = k.versions(k.project(이름))
    if not done:
        sys.exit("먼저 build를 실행하세요.")
    info = json.loads((done[-1] / "info.json").read_text(encoding="utf-8"))
    ok, 줄 = 맞추기(c, info)
    print(f"{번호}번 사례: {c['요청']}")
    for x in 줄:
        print("- " + x)
    print("결과: " + ("통과" if ok else "맞지 않는 곳이 있습니다") + f"  {REF}")


def 자체시험():
    ok, 줄 = 맞추기({"크기_mm": [20, 30, 60], "허용_mm": 1, "조각수": 1}, {"크기_mm": [60.0, 20.4, 30.0], "조각수": 1})
    assert ok, 줄  # 방향이 달라도 크기 순서로 맞는다
    ok, 줄 = 맞추기({"크기_mm": [20, 30, 60], "허용_mm": 1}, {"크기_mm": [20, 30, 62]})
    assert not ok and "다름" in 줄[0], 줄
    ok, 줄 = 맞추기({"크기_mm": [10, 10, 10], "구멍수": 4}, {"크기_mm": [10, 10, 10], "구멍": [{}, {}]})
    assert not ok and any("구멍 수" in x and "다름" in x for x in 줄), 줄
    ok, 줄 = 맞추기({"크기_mm": None, "조각수": 2, "메모": "x"}, {"크기_mm": [1, 1, 1], "조각수": 2})
    assert ok, 줄
    assert len(사례()) >= 10 and all("요청" in c for c in 사례()), "시험 세트가 부족합니다"
    # 예시 프로젝트(벽걸이고리)는 6번 사례와 맞아야 한다
    k = __import__("kcad")
    지은것 = k.versions(k.project("벽걸이고리"))
    if 지은것:
        info = json.loads((지은것[-1] / "info.json").read_text(encoding="utf-8"))
    else:  # 막 내려받은 폴더에는 만들어 둔 버전이 없다: 파일을 남기지 않고 바로 지어 본다
        모양 = __import__("runpy").run_path(str(k.project("벽걸이고리") / "model.py"))["build"]()
        크기 = 모양.bounding_box().size
        info = {"크기_mm": [크기.X, 크기.Y, 크기.Z], "조각수": len(모양.solids())}
    ok, 줄 = 맞추기(next(c for c in 사례() if c["번호"] == 6), info)
    assert ok, 줄
    print("OK 기준 시험(bench): 통과")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    자체시험()
