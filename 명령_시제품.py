# -*- coding: utf-8 -*-
"""시제품으로 뽑기 직전 단계: 내 프린터에 맞춰 크기 보정(tune), 여러 물건을 판 하나에 모으기(plate).

둘 다 다 만든 STL만 읽는다. 설계(model.py)와 버전 파일은 바꾸지 않는다."""
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np

import kcad
from 명령_출력 import _최신, 바이너리쓰기, 삼각형읽기

설정파일 = "내프린터.json"
틈, 가장자리 = 5.0, 5.0
조각무늬 = ("조각_*.stl", "부품_*.stl", "핀.stl")


# ---------------------------------------------------------------- 프린터 보정
def 보정읽기():
    p = kcad.ROOT / 설정파일
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        sys.exit(f"{설정파일}을 읽지 못했습니다. `tune 지우기`로 지우고 다시 재어 주세요.")


def 보정계산(말들):
    """'100=99.6 구멍5=4.7 높이50=50.2' → {"가로세로": 배율, "높이": 배율, "구멍": 더할 지름}. 도면값=잰값이다."""
    길이, 높이, 구멍 = [], [], []
    for 말 in 말들:
        m = re.fullmatch(r"(구멍|높이|길이)?(\d+(?:\.\d+)?)(?:mm)?=(\d+(?:\.\d+)?)(?:mm)?", 말.replace(" ", ""))
        if not m or not float(m[2]) or not float(m[3]):
            raise ValueError(f"'{말}': 100=99.6(도면=잰 값), 구멍5=4.7, 높이50=50.2처럼 적어 주세요.")
        {"구멍": 구멍, "높이": 높이}.get(m[1], 길이).append((float(m[2]), float(m[3])))
    k = float(np.mean([a / b for a, b in 길이])) if 길이 else 1.0
    kz = float(np.mean([a / b for a, b in 높이])) if 높이 else 1.0
    for 이름, v in (("길이", k), ("높이", kz)):
        if abs(v - 1) > 0.03:
            raise ValueError(f"{이름}가 {abs(v - 1) * 100:.1f}%나 다릅니다. 보정으로 덮을 크기가 아니니 슬라이서 배율·단위나 잰 자리를 먼저 확인하세요.")
    # 크기를 k배 한 구멍은 도면값*k로 그려지고, 뽑으면 (잰값/도면값에서 온) 오차만큼 작아진다
    더 = float(np.mean([a / k - b for a, b in 구멍])) if 구멍 else 0.0
    if not -0.2 <= 더 <= 1.0:
        raise ValueError(f"구멍이 {더:+.2f}mm 다릅니다. 보정 범위(-0.2~1.0mm) 밖이라 잰 값을 다시 확인하세요.")
    return {"가로세로": round(k, 5), "높이": round(kz, 5), "구멍": round(더, 3)}


def _보정말(값):
    return (f"가로·세로 {(값['가로세로'] - 1) * 100:+.2f}%, 높이 {(값['높이'] - 1) * 100:+.2f}%, 세운 구멍 지름 {값['구멍']:+.2f}mm")


def _늘리기(tris, 값):
    V = np.asarray(tris, dtype=float).reshape(-1, 3, 3)
    낮 = V.reshape(-1, 3).min(axis=0)
    가운 = (낮 + V.reshape(-1, 3).max(axis=0)) / 2
    기준 = np.array([가운[0], 가운[1], 낮[2]])
    return (V - 기준) * np.array([값["가로세로"], 값["가로세로"], 값["높이"]]) + 기준


def _구멍키우기(path, 더):
    """세로로 뚫린 둥근 구멍만 지름을 더 크게 한 삼각형들과 개수."""
    import 명령_그물 as 그물
    source = (path / "model.py").read_text(encoding="utf-8")
    if 그물.그물인가(path, source):
        V = 그물.그물모양(path, source)[0]
        구멍 = [h for h in 그물.구멍찾기(V) if int(h.축) == 2]
        for h in 구멍:
            # 살을 깎지 않고 구멍 벽의 점만 바깥으로 민다(아주 조금 키우는 일이라 이음매가 벌어지지 않는다)
            P = V.reshape(-1, 3).copy()
            가운데 = np.array([float(h[2]), float(h[3])])
            떨어짐 = P[:, :2] - 가운데
            r, 반 = np.hypot(*떨어짐.T), float(h[1]) / 2
            벽 = (abs(r - 반) < max(0.06, 반 * 0.02)) & (P[:, 2] > min(h.높이) - 0.05) & (P[:, 2] < max(h.높이) + 0.05)
            P[벽, :2] = 가운데 + 떨어짐[벽] * ((반 + 더 / 2) / r[벽])[:, None]
            V = P.reshape(V.shape)
        return V, len(구멍)
    import runpy

    from build123d import export_stl

    from 도우미 import 구멍고치기
    from 명령_건축 import holes_of
    모양 = runpy.run_path(str(path / "model.py"))["build"]()
    구멍 = [h for h in holes_of(모양) if h[0] in ("윗면", "밑면")]
    if not 구멍:
        return None, 0
    모양 = 구멍고치기(모양, [{"면": h[0], "자리": (h[2], h[3]), "지름": h[1], "새지름": h[1] + 더} for h in 구멍])
    with tempfile.TemporaryDirectory() as tmp:  # 한글 경로에는 바로 못 써서 임시 폴더를 거친다
        t = Path(tmp) / "m.stl"
        export_stl(모양, str(t))
        return 삼각형읽기(t), len(구멍)


def cmd_tune(*말들):
    """tune 100=99.6 구멍5=4.7 높이50=50.2 → 내 프린터 오차 저장 / tune 이름 → 보정한 출력용 파일."""
    값 = 보정읽기()
    if not 말들:
        print("내 프린터 보정: " + (_보정말(값) if 값 else "아직 없음"))
        return print("재는 법: 뽑은 시험 조각을 자로 재서 `tune 100=99.6 구멍5=4.7 높이50=50.2`(도면값=잰값)로 적습니다.\n"
                     "그 뒤 `tune 이름`이면 보정한 출력용 파일이 나옵니다. 없애기: `tune 지우기`")
    if 말들[0] == "지우기":
        (kcad.ROOT / 설정파일).unlink(missing_ok=True)
        return print("내 프린터 보정을 지웠습니다. 이제 도면 크기 그대로 나옵니다.")
    if any("=" in 말 for 말 in 말들):
        try:
            값 = 보정계산(말들)
        except ValueError as e:
            sys.exit(str(e))
        (kcad.ROOT / 설정파일).write_text(json.dumps(값 | {"잰값": list(말들)}, ensure_ascii=False, indent=1), encoding="utf-8")
        return print(f"내 프린터 보정을 저장했습니다: {_보정말(값)}\n이제 `tune 이름`으로 보정한 파일을 만드세요. 재료나 프린터를 바꾸면 다시 재야 합니다.")
    if not 값:
        sys.exit("저장한 보정이 없습니다. 먼저 `tune 100=99.6 구멍5=4.7`처럼 도면값=잰값을 적어 주세요.")
    r = _최신(말들[0])
    if not r:
        sys.exit(1)
    path, 폴더, _ = r
    조각 = sorted(p for 무늬 in 조각무늬 for p in 폴더.glob(무늬))
    if 조각:
        for p in 조각:
            바이너리쓰기(_늘리기(삼각형읽기(p), 값).tolist(), 폴더 / f"보정_{p.name}")
        print(f"조각 {len(조각)}개를 보정했습니다(보정_…stl): {_보정말(값 | {'구멍': 0.0})}. 나눈 조각은 크기만 맞추고 구멍은 그대로입니다.")
    tris, 수 = (None, 0)
    if 값["구멍"]:
        if (path / "model.py").read_text(encoding="utf-8") != (폴더 / "model.py").read_text(encoding="utf-8"):
            sys.exit("model.py를 고친 뒤 아직 build하지 않았습니다. 먼저 build해 주세요.")
        tris, 수 = _구멍키우기(path, 값["구멍"])
    if tris is None:
        tris = 삼각형읽기(폴더 / "model.stl")
    V = _늘리기(tris, 값)
    바이너리쓰기(V.tolist(), 폴더 / "출력용_보정.stl")
    크기 = np.ptp(V.reshape(-1, 3), axis=0)
    print(f"보정한 출력용 파일: {폴더 / '출력용_보정.stl'}\n"
          f"- {_보정말(값)}(세운 구멍 {수}개에 적용), 파일 크기 {크기[0]:.2f} x {크기[1]:.2f} x {크기[2]:.2f}mm\n"
          "- 지금 놓인 방향 그대로 뽑을 때 맞는 값입니다. 내 프린터로 직접 뽑을 때만 쓰고, 업체에는 원래 파일(order)을 보내세요.")


# ---------------------------------------------------------------- 판에 모으기
def 판배치(물건들, 판):
    """[(이름, 가로, 세로)] → [[(번호, x, y, 돌림)]] 판마다. 큰 것부터 아래·왼쪽 구석에 놓는다(90도 돌리기 가능)."""
    W, D = 판[0] - 2 * 가장자리, 판[1] - 2 * 가장자리
    판들 = []  # [(놓인 네모들, 놓은 것)]
    for n in sorted(range(len(물건들)), key=lambda n: -max(물건들[n][1:3]) * 1e4 - min(물건들[n][1:3])):
        _, a, b = 물건들[n]
        for 놓인, 놓은 in 판들 + [([], [])]:
            후보 = []
            X = [0.0] + [x + w + 틈 for x, y, w, d in 놓인]
            Y = [0.0] + [y + d + 틈 for x, y, w, d in 놓인]
            for 돌림, (w, d) in enumerate(((a, b), (b, a))):
                for y in Y:
                    if y + d > D + 1e-6:
                        continue
                    for x in X:
                        if x + w <= W + 1e-6 and all(x >= x2 + w2 + 틈 - 1e-6 or x2 >= x + w + 틈 - 1e-6 or y >= y2 + d2 + 틈 - 1e-6
                                                     or y2 >= y + d + 틈 - 1e-6 for x2, y2, w2, d2 in 놓인):
                            후보.append((y + d, x + w, y, x, 돌림, w, d))
            if 후보:
                _, _, y, x, 돌림, w, d = min(후보)
                if not 놓인:
                    판들.append((놓인, 놓은))
                놓인.append((x, y, w, d))
                놓은.append((n, x + 가장자리, y + 가장자리, 돌림))
                break
        else:
            raise ValueError(f"'{물건들[n][0]}'({a:.0f} x {b:.0f}mm)은 판 {판[0]:g} x {판[1]:g}mm보다 큽니다. 더 큰 프린터를 적거나 `split 이름`으로 나눠 주세요.")
    return [놓은 for _, 놓은 in 판들]


def _판읽기(말):
    """프린터 이름이나 250x250(x250)을 (이름, 크기)로."""
    m = re.fullmatch(r"(\d+)[x*×](\d+)(?:[x*×](\d+))?", 말)
    if m:
        return 말, (float(m[1]), float(m[2]), float(m[3] or 250))
    return kcad.printer_bed(말)[0] or (None, None)


def _물건파일(이름):
    r = _최신(이름)
    if not r:
        sys.exit(1)
    폴더 = r[1]
    조각 = sorted(p for 무늬 in 조각무늬 for p in 폴더.glob(무늬))
    핀 = re.search(r'"핀수?": (\d+)', (폴더 / "info.json").read_text(encoding="utf-8"))
    파일 = []
    for p in 조각 or [폴더 / "model.stl"]:
        고친 = 폴더 / ("출력용_보정.stl" if p.name == "model.stl" else f"보정_{p.name}")
        파일 += [고친 if 고친.exists() else p] * (int(핀[1]) if p.name == "핀.stl" and 핀 else 1)
    return 파일


def cmd_plate(*말들):
    """plate 클립*4 거치대*2 A1 mini — 여러 물건을 출력판에 모아 판마다 STL 하나로 만든다."""
    if not 말들:
        return print("쓰는 법: plate 이름[*개수] 이름[*개수] … [프린터|250x250]   예: plate 케이블클립*4 거치대*2 A1 mini")
    주문, 남은말 = [], []
    for 말 in 말들:
        m = re.fullmatch(r"(.+?)[*x×](\d+)개?", 말)
        이름, 수 = (m[1], int(m[2])) if m and not 말[0].isdigit() else (말, 1)
        if re.fullmatch(r"\d+개?", 말) and 주문 and not 남은말:
            주문[-1][1] = int(말.rstrip("개"))
        elif not 남은말 and (kcad.ROOT / "projects" / 이름 / "model.py").exists():
            주문.append([이름, 수])
        else:
            남은말.append(말)
    if not 주문:
        sys.exit("모을 물건 이름을 적어 주세요. 예: plate 케이블클립*4")
    판이름, 판 = "일반 가정용(가정)", (220.0, 220.0, 250.0)
    if 남은말:
        찾음 = _판읽기(" ".join(남은말))
        if 찾음[0] is None:
            sys.exit(f"'{' '.join(남은말)}'은(는) 만든 물건 이름도, 아는 프린터도 아닙니다. 판 크기를 250x250처럼 적어도 됩니다.")
        판이름, 판 = 찾음[0], 찾음[1]
    if any(not 1 <= 수 <= 200 for _, 수 in 주문):
        sys.exit("개수는 물건마다 1~200개로 적어 주세요.")
    읽은, 물건들, 쓴 = {}, [], []
    for 이름, 수 in 주문:
        for p in _물건파일(이름) * 수:
            if p not in 읽은:
                V = np.asarray(삼각형읽기(p), dtype=float).reshape(-1, 3, 3)
                낮, 높 = V.reshape(-1, 3).min(axis=0), V.reshape(-1, 3).max(axis=0)
                if 높[2] - 낮[2] > 판[2]:
                    sys.exit(f"'{이름}' 높이 {높[2] - 낮[2]:.0f}mm가 {판이름} 높이 {판[2]:g}mm를 넘습니다. 눕히거나 나눠 주세요.")
                읽은[p] = (V - 낮, 높 - 낮)
                쓴.append(f"{이름}: {p.name}")
            물건들.append((이름 if p.name in ("model.stl", "출력용_보정.stl") else f"{이름} {p.stem}", *읽은[p][1][:2], p))
    if len(물건들) > 200:
        sys.exit(f"조각이 모두 {len(물건들)}개입니다. 한 번에 200개까지만 모을 수 있습니다.")
    try:
        판들 = 판배치([m[:3] for m in 물건들], 판)
    except ValueError as e:
        sys.exit(str(e))
    폴더 = kcad.ROOT / "출력판" / f"{주문[0][0]}_{datetime.now():%m%d_%H%M%S}"
    폴더.mkdir(parents=True)
    그림 = []
    for n, 놓은 in enumerate(판들, 1):
        모음 = []
        ox = (n - 1) * (판[0] + 20)
        그림.append(f'<g transform="translate({ox:g} 0)"><text x="0" y="-5" font-size="10">판 {n}: {len(놓은)}개</text>'
                   f'<rect width="{판[0]:g}" height="{판[1]:g}" fill="#fff" stroke="#333"/>')
        for 번호, x, y, 돌림 in 놓은:
            이름, a, b, p = 물건들[번호]
            V = 읽은[p][0]
            if 돌림:
                V = np.stack([b - V[..., 1], V[..., 0], V[..., 2]], axis=-1)
                a, b = b, a
            모음.append(V + np.array([x, y, 0]))
            점 = V.reshape(-1, 3)[:, :2]
            try:
                from scipy.spatial import ConvexHull
                점 = 점[ConvexHull(점).vertices]
            except Exception:
                점 = np.array([[0, 0], [a, 0], [a, b], [0, b]])
            글 = " ".join(f"{x + u:.1f},{판[1] - y - v:.1f}" for u, v in 점)
            그림.append(f'<polygon points="{글}" fill="#bfe8dc" stroke="#1d7f68" stroke-width=".6"/><text x="{x + a / 2:.1f}" '
                       f'y="{판[1] - y - b / 2 + 2:.1f}" font-size="{max(3, min(7, a / max(1, len(이름)) * 1.1)):.1f}" text-anchor="middle">{이름}</text>')
        그림.append("</g>")
        바이너리쓰기(np.concatenate(모음).tolist(), 폴더 / f"판_{n}.stl")
    총 = len(판들) * (판[0] + 20)
    (폴더 / "배치.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -20 {총:g} {판[1] + 30:g}" font-family="sans-serif">'
                                  + "".join(그림) + "</svg>", encoding="utf-8")
    print(f"{len(물건들)}개를 출력판 {len(판들)}장에 모았습니다({판이름} {판[0]:g} x {판[1]:g}mm, 사이 {틈:g}mm).\n"
          f"- 쓴 파일: {', '.join(쓴)}\n- 폴더: {폴더} (판_1.stl…, 배치.svg)\n"
          "- 놓인 방향은 바꾸지 않고 위에서 볼 때만 90도 돌렸습니다. 눕힐 방향은 `orient 이름`으로 먼저 확인하세요.")
    if any(p.name == "핀.stl" for p in 읽은):
        print("- 맞춤 핀 개수는 나눈 자리 수에 맞춰 확인하세요. 모자라면 핀만 더 뽑으면 됩니다.")


def 자체시험():
    값 = 보정계산(["100=99.5", "구멍5=4.7", "높이50=50.25"])
    assert abs(값["가로세로"] - 100 / 99.5) < 1e-4 and abs(값["높이"] - 50 / 50.25) < 1e-4
    # 보정한 구멍을 같은 프린터로 뽑았다고 치면 도면값이 나와야 한다: (5+더)*k 로 그리고 구멍 오차를 뺀다
    assert abs(값["구멍"] - (5 / 값["가로세로"] - 4.7)) < 1e-3
    for 나쁜 in (["100=90"], ["구멍5=3"], ["백=1"]):
        try:
            보정계산(나쁜)
            raise SystemExit(f"막아야 할 보정을 받았습니다: {나쁜}")
        except ValueError:
            pass
    V = _늘리기([((0, 0, 0), (10, 0, 0), (0, 10, 5))], {"가로세로": 1.01, "높이": 0.99})
    assert np.allclose(np.ptp(V.reshape(-1, 3), axis=0), [10.1, 10.1, 4.95])
    물건 = [("가", 100, 40), ("나", 30, 90), ("다", 50, 50), ("라", 205, 20)] + [("마", 20, 20)] * 40
    판들 = 판배치(물건, (220, 220))
    assert sorted(n for 판 in 판들 for n, *_ in 판) == list(range(len(물건)))
    for 판 in 판들:
        네모 = [(x, y, *(물건[n][1:3] if not r else 물건[n][2:0:-1])) for n, x, y, r in 판]
        for i, (x, y, w, d) in enumerate(네모):
            assert x >= 4.99 and y >= 4.99 and x + w <= 215.01 and y + d <= 215.01
            assert all(x + w + 4.99 <= a or a + c + 4.99 <= x or y + d + 4.99 <= b or b + e + 4.99 <= y for a, b, c, e in 네모[:i])
    try:
        판배치([("큼", 300, 20)], (220, 220))
        raise SystemExit("판보다 큰 물건을 막지 못했습니다.")
    except ValueError:
        pass


if __name__ == "__main__":
    자체시험()
    print("모두 통과")
