"""받은 도면 두 장(옛 판·새 판)을 겹쳐 무엇이 달라졌는지 찾는다. drawdiff(도면비교) 명령.

읽기는 명령_캐드의 함수를 그대로 쓴다. 좌표는 모두 m, 새 도면 자리 기준으로 바꿔 비교한다.
"""
import csv
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import 명령_캐드 as 캐드

_배 = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "인치": 0.0254, "피트": 0.3048, "마일": 1609.344}
_색 = {"없어짐": "#d62728", "새로 생김": "#168a3a", "옮겨짐": "#e07b00", "바뀜": "#7b3fb5"}
_꼬리표 = {"없어짐": "없어짐", "새로 생김": "새로생김", "옮겨짐": "옮겨짐", "바뀜": "바뀜"}


# ---- 읽기 ----
def _문서(path):
    """글자·원을 따로 읽으려고 DXF/DWG 문서를 연다. PDF·수량표는 None."""
    import ezdxf
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".dwg":
        from ezdxf.addons import odafc
        캐드._oda경로찾기()
        return odafc.readfile(str(p))
    if ext != ".dxf":
        return None
    try:
        return ezdxf.readfile(str(p))
    except Exception:
        from ezdxf import recover
        return recover.readfile(str(p))[0]


def _줄이기(pts, 허용):
    """곡선을 잘게 나눈 점을 허용 오차 안에서 줄인다(양 끝과 꺾인 점은 남는다)."""
    if len(pts) <= 2:
        return pts
    남김 = {0, len(pts) - 1}
    쌓기 = [(0, len(pts) - 1)]
    while 쌓기:
        i, j = 쌓기.pop()
        if j - i < 2:
            continue
        (ax, ay), (bx, by) = pts[i], pts[j]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        먼, 자리 = -1, i
        for k in range(i + 1, j):
            px, py = pts[k][0] - ax, pts[k][1] - ay
            d = abs(dx * py - dy * px) / L if L > 1e-12 else math.hypot(px, py)
            if d > 먼:
                먼, 자리 = d, k
        if 먼 > 허용:
            남김.add(자리)
            쌓기 += [(i, 자리), (자리, j)]
    return [pts[k] for k in sorted(남김)]


def _읽기(path, o):
    """도면 한 장 → dict(개수, 길이, 점, 선, 글자, 회색, 배, 말, 못본것). 좌표는 m."""
    자료 = {}
    개수, 길이, 말, _ = 캐드._도면읽기(path, o["단위"], o["축척"], o["쪽"], 자료)
    매핑 = 캐드._매핑읽기(o["매핑"])
    개수, 길이, _, _ = 캐드._매핑적용(개수, 길이, 매핑)
    m = re.match(r"(mm|cm|km|m|인치|피트|마일)\(", 말)
    if m:
        배 = _배[m.group(1)]
    else:
        생 = sum(math.dist(a, b) for _, pts in 자료.get("선", []) for a, b in zip(pts, pts[1:]))
        배 = sum(캐드._도면읽기(path, o["단위"], o["축척"], o["쪽"])[1].values()) / 생 if 생 else None
    out = {"개수": 개수, "길이": 길이, "말": 말, "배": 배, "점": [], "선": [], "글자": [], "회색": [], "못본것": []}
    if 배 is None or not (자료.get("점") or 자료.get("선") or 자료.get("회색")):
        out["못본것"].append("자리가 없는 수량표라 개수·길이만 비교했습니다")
        return out
    부호 = -1 if 자료.get("y아래") else 1

    def 자리(x, y):
        return x * 배, y * 배 * 부호

    def 선이름(n):
        return 캐드._이름바꿈(n, 매핑["선"])

    for n, x, y in 자료.get("점", []):
        t = 캐드._이름바꿈(n, 매핑["블록"])
        if t != "제외":
            out["점"].append((t, *자리(x, y)))
    for n, pts in 자료.get("선", []):
        t = 선이름(n)
        if t != "제외":
            out["선"].append((t, [자리(*p) for p in pts]))
    out["회색"] = [[자리(*p) for p in pts] for pts in 자료.get("회색", [])]
    if 자료.get("회색잘림"):
        out["못본것"].append("그림이 아주 커서 회색 바탕은 일부만 그렸습니다(비교는 전부 했습니다)")
    doc = _문서(path)
    if doc is None:
        out["못본것"].append("PDF는 글자와 기호 종류를 비교하지 못하고 선만 비교합니다")
        return out
    for e in doc.modelspace():
        종류 = e.dxftype()
        if 종류 not in ("CIRCLE", "TEXT", "MTEXT", "DIMENSION", "INSERT") or 선이름(e.dxf.layer) == "제외":
            continue
        try:
            if 종류 == "CIRCLE":
                c = e.dxf.center
                out["점"].append((f"원 지름 {e.dxf.radius * 2 * 배 * 1000:.4g}mm", *자리(c.x, c.y)))
                continue
            if 종류 == "INSERT":
                것들 = [(a.dxf.text, a.dxf.insert) for a in e.attribs]
            elif 종류 == "DIMENSION":
                글, 잰값 = e.dxf.get("text", ""), e.get_measurement()
                잰글 = f"{잰값:.6g}" if isinstance(잰값, (int, float)) else ""
                것들 = [(글.replace("<>", 잰글) if 글.strip() else 잰글, e.dxf.get("text_midpoint", e.dxf.defpoint))]
            elif 종류 == "MTEXT":
                것들 = [(e.plain_text(), e.dxf.insert)]
            else:
                것들 = [(e.dxf.text, e.dxf.insert)]
        except Exception:
            out["못본것"].append(f"읽지 못한 {종류} 하나")
            continue
        for 글, q in 것들:
            글 = " ".join(str(글).split())
            if 글:
                out["글자"].append((글, *자리(q.x, q.y)))
    return out


# ---- 견주기 ----
class _칸:
    """가까운 자리를 빨리 찾는 바둑판."""

    def __init__(self, 허용):
        self.d, self.칸 = 허용, defaultdict(list)

    def 넣기(self, x, y, v):
        self.칸[(math.floor(x / self.d), math.floor(y / self.d))].append((x, y, v))

    def 찾기(self, x, y):
        i, j = math.floor(x / self.d), math.floor(y / self.d)
        것 = [(math.hypot(px - x, py - y), v) for a in (-1, 0, 1) for b in (-1, 0, 1)
             for px, py, v in self.칸.get((i + a, j + b), ())]
        return sorted((q for q in 것 if q[0] <= self.d), key=lambda q: q[0])


def _범위(*도면들):
    xs, ys = [], []
    for d in 도면들:
        for _, x, y in d["점"] + d["글자"]:
            xs.append(x), ys.append(y)
        for _, pts in d["선"]:
            # 휜 선은 점이 많아 다른 선의 끝이 잘려 나가므로, 선마다 끝값만 센다
            px, py = [p[0] for p in pts], [p[1] for p in pts]
            xs += [min(px), max(px)]
            ys += [min(py), max(py)]
    if not xs:
        return 0, 0, 1, 1
    xs.sort(), ys.sort()
    k = len(xs) // 100  # 멀리 떨어진 부스러기 1%는 크기 계산에서 뺀다
    return xs[k], ys[k], xs[-1 - k], ys[-1 - k]


def _대각(d):
    a, b, c, e = _범위(d)
    return math.hypot(c - a, e - b)


def _어긋남(옛, 새, 허용):
    """도면 전체가 통째로 옮겨졌으면 그 거리를 돌려준다. 제자리에서 맞는 게 10%만 있어도 손대지 않는다."""
    def 묶음(d):
        g = defaultdict(list)
        for n, x, y in d["점"]:
            g["점", n].append((x, y))
        for n, pts in d["선"]:
            L = math.dist(pts[0], pts[-1])
            if L > 허용 * 10:
                (ax, ay), (bx, by) = sorted((pts[0], pts[-1]))
                g["선", n, round(L / 허용), round(math.atan2(by - ay, bx - ax), 2)].append(((ax + bx) / 2, (ay + by) / 2))
        return g
    a, b = 묶음(옛), 묶음(새)
    표, 제자리, 전체 = defaultdict(list), 0, 0
    for k in a.keys() & b.keys():
        if len(a[k]) > 60 or len(b[k]) > 60:
            continue
        전체 += min(len(a[k]), len(b[k]))
        for x, y in a[k]:
            차 = [(u - x, v - y) for u, v in b[k]]
            제자리 += any(math.hypot(*q) <= 허용 for q in 차)
            for q in 차:
                표[round(q[0] / (허용 * 2)), round(q[1] / (허용 * 2))].append(q)
    if 전체 < 3 or 제자리 > 전체 * 0.1 or not 표:
        return 0.0, 0.0
    표들 = max(표.values(), key=len)
    if len(표들) < max(3, 전체 * 0.5):
        return 0.0, 0.0
    가운데 = [sorted(v)[len(표들) // 2] for v in zip(*표들)]
    return 가운데[0], 가운데[1]


def _점견주기(옛, 새, 허용, 이동한계, 바뀜한계):
    """[(이름,x,y)] 두 벌 → [(종류, 옛것, 새것)]. 같은 이름·같은 자리는 뺀다."""
    def 짝(왼, 오른, 거리, 조건):
        """가까운 쌍부터 하나씩 짝짓는다."""
        판 = _칸(거리)
        for j, q in enumerate(오른):
            판.넣기(q[1], q[2], j)
        쌍 = sorted((d, i, j) for i, p in enumerate(왼) for d, j in 판.찾기(p[1], p[2]) if 조건(p, 오른[j]))
        쓴i, 쓴j, 나온 = set(), set(), []
        for _, i, j in 쌍:
            if i not in 쓴i and j not in 쓴j:
                쓴i.add(i), 쓴j.add(j)
                나온.append((왼[i], 오른[j]))
        return 나온, [p for i, p in enumerate(왼) if i not in 쓴i], [q for j, q in enumerate(오른) if j not in 쓴j]

    같음 = lambda p, q: p[0] == q[0]
    _, 왼, 오른 = 짝(옛, 새, 허용, 같음)
    바뀐, 왼, 오른 = 짝(왼, 오른, 바뀜한계, lambda p, q: p[0] != q[0])
    out = [("바뀜", p, q) for p, q in 바뀐]
    if len(왼) * len(오른) <= 2_000_000:
        옮긴, 왼, 오른 = 짝(왼, 오른, 이동한계, 같음)
        out += [("옮겨짐", p, q) for p, q in 옮긴]
    return out + [("없어짐", p, None) for p in 왼] + [("새로 생김", None, q) for q in 오른]


def _토막들(선들, 허용):
    g = defaultdict(list)
    for n, pts in 선들:
        pts = _줄이기(pts, 허용 / 3)
        g[n] += [(*a, *b) for a, b in zip(pts, pts[1:]) if math.dist(a, b) > 1e-9]
    return g


def _남은토막(토막, 상대, 허용):
    """상대 도면의 선으로 덮이지 않는 부분만 남긴다. 한 선을 둘로 나눠 그린 것은 같은 것으로 본다."""
    import numpy as np
    if not 토막:
        return []
    열쇠 = lambda s: tuple(sorted(((round(s[0] / 허용), round(s[1] / 허용)), (round(s[2] / 허용), round(s[3] / 허용)))))
    있음 = {열쇠(s) for s in 상대}
    남음 = [s for s in 토막 if 열쇠(s) not in 있음]
    if not 상대:
        return 남음
    B = np.array(상대)
    작x, 큰x = np.minimum(B[:, 0], B[:, 2]), np.maximum(B[:, 0], B[:, 2])
    작y, 큰y = np.minimum(B[:, 1], B[:, 3]), np.maximum(B[:, 1], B[:, 3])
    out = []
    for ax, ay, bx, by in 남음:
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        곁 = B[(큰x >= min(ax, bx) - 허용) & (작x <= max(ax, bx) + 허용) & (큰y >= min(ay, by) - 허용) & (작y <= max(ay, by) + 허용)]
        px, py, qx, qy = 곁[:, 0] - ax, 곁[:, 1] - ay, 곁[:, 2] - ax, 곁[:, 3] - ay
        나란 = (abs(ux * py - uy * px) <= 허용) & (abs(ux * qy - uy * qx) <= 허용)
        s, t = (ux * px + uy * py)[나란], (ux * qx + uy * qy)[나란]
        끝 = 0.0
        빈곳 = []
        for lo, hi in sorted(zip(np.minimum(s, t).tolist(), np.maximum(s, t).tolist())):
            if lo > 끝 + 허용:
                빈곳.append((끝, min(lo, L)))
            끝 = max(끝, hi)
            if 끝 >= L:
                break
        if 끝 < L - 허용:
            빈곳.append((끝, L))
        if L <= 허용 * 2 and not 나란.any():
            빈곳 = [(0.0, L)]
        out += [(ax + ux * p, ay + uy * p, ax + ux * q, ay + uy * q) for p, q in 빈곳 if q > p]
    return out


def _선견주기(옛, 새, 허용):
    """→ [(종류, 이름, 새이름, 토막)]. 자리는 같고 선 이름만 다른 것은 '바뀜'."""
    a, b = _토막들(옛, 허용), _토막들(새, 허용)
    없, 생 = [], []
    for n in sorted(a.keys() | b.keys()):
        없 += [(n, s) for s in _남은토막(a.get(n, []), b.get(n, []), 허용)]
        생 += [(n, s) for s in _남은토막(b.get(n, []), a.get(n, []), 허용)]
    판 = _칸(허용)
    for j, (n, s) in enumerate(생):
        판.넣기((s[0] + s[2]) / 2, (s[1] + s[3]) / 2, j)
    쓴, out = set(), []
    for n, s in 없:
        for _, j in 판.찾기((s[0] + s[2]) / 2, (s[1] + s[3]) / 2):
            t = 생[j][1]
            앞 = max(math.dist(s[:2], t[:2]), math.dist(s[2:], t[2:]))
            뒤 = max(math.dist(s[:2], t[2:]), math.dist(s[2:], t[:2]))
            if j not in 쓴 and min(앞, 뒤) <= 허용 * 2:
                쓴.add(j)
                out.append(("바뀜", n, 생[j][0], t))
                break
        else:
            out.append(("없어짐", n, "", s))
    return out + [("새로 생김", n, "", s) for j, (n, s) in enumerate(생) if j not in 쓴]


def 비교(옛길, 새길, o):
    """두 도면 → 결과 dict. 읽지 못하거나 크기 단위가 안 맞으면 ValueError."""
    옛, 새 = _읽기(옛길, o), _읽기(새길, o)
    r = {"옛": 옛, "새": 새, "것들": [], "옮김": (0.0, 0.0), "허용": None, "대각": 0.0}
    자리있음 = [bool(d["점"] or d["선"] or d["글자"]) for d in (옛, 새)]
    if not all(자리있음):
        if any(d["못본것"] and "수량표" in d["못본것"][0] for d in (옛, 새)):
            return r
        raise ValueError("도면에 견줄 선·기호·글자가 없습니다: " + ", ".join(
            str(p) for p, 있 in zip((옛길, 새길), 자리있음) if not 있))
    d옛, d새 = _대각(옛), _대각(새)
    if min(d옛, d새) > 0:
        비 = max(d옛, d새) / min(d옛, d새)
        for 배, 말 in ((1000, "mm와 m"), (100, "cm와 m"), (25.4, "인치와 mm"), (10, "mm와 cm")):
            if abs(비 / 배 - 1) < 0.05:
                raise ValueError(f"두 도면 크기가 약 {비:.4g}배 다릅니다. {말}가 섞인 것 같습니다. "
                                 f"옛 도면은 {옛['말']}, 새 도면은 {새['말']}로 읽었습니다. 단위를 맞춘 파일로 다시 넣어 주세요")
    대각 = max(d옛, d새)
    허용 = min(0.05, max(1e-5, 대각 * 0.0005))
    if not o.get("그대로"):
        dx, dy = _어긋남(옛, 새, 허용)
        if math.hypot(dx, dy) > 허용:
            r["옮김"] = (dx, dy)
            for 칸 in ("점", "글자"):
                옛[칸] = [(n, x + dx, y + dy) for n, x, y in 옛[칸]]
            옛["선"] = [(n, [(x + dx, y + dy) for x, y in pts]) for n, pts in 옛["선"]]
    것들 = r["것들"]
    for 무엇, 바뀜한계 in (("점", 허용), ("글자", 대각 * 0.02)):
        for 종류, p, q in _점견주기(옛[무엇], 새[무엇], 허용, 대각 * 0.2, 바뀜한계):
            것들.append({"무엇": "글자" if 무엇 == "글자" else "기호", "종류": 종류, "이름": (p or q)[0],
                       "새이름": q[0] if 종류 == "바뀜" else "", "점들": [v[1:] for v in (p, q) if v],
                       "거리": math.dist(p[1:], q[1:]) if p and q else 0.0})
    for 종류, n, 새n, s in _선견주기(옛["선"], 새["선"], 허용):
        것들.append({"무엇": "선", "종류": 종류, "이름": n, "새이름": 새n, "점들": [s[:2], s[2:]], "거리": math.dist(s[:2], s[2:])})
    r["허용"], r["대각"] = 허용, 대각
    r["곳"] = _곳나누기(것들, 대각)
    return r


def _곳나누기(것들, 대각):
    """달라진 것들을 가까운 것끼리 묶어 번호를 붙인다. → [(x0,y0,x1,y1,[것 번호…])] 위에서 아래로."""
    if not 것들 or 대각 <= 0:
        return []
    칸 = 대각 / 30
    담김 = defaultdict(set)
    for i, g in enumerate(것들):
        점 = g["점들"]
        if len(점) == 2:
            n = max(1, math.ceil(math.dist(*점) / 칸 * 2))
            점 = [(점[0][0] + (점[1][0] - 점[0][0]) * k / n, 점[0][1] + (점[1][1] - 점[0][1]) * k / n) for k in range(n + 1)]
        for x, y in 점:
            담김[math.floor(x / 칸), math.floor(y / 칸)].add(i)
    본, 곳, 된 = set(), [], set()
    for 시작 in sorted(담김):
        if 시작 in 본:
            continue
        본.add(시작)
        쌓기, 안 = [시작], set()
        while 쌓기:
            c = 쌓기.pop()
            안 |= 담김[c]
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    e = (c[0] + a, c[1] + b)
                    if e in 담김 and e not in 본:
                        본.add(e)
                        쌓기.append(e)
        안 = sorted(안 - 된)
        된 |= set(안)
        if 안:
            xs = [x for i in 안 for x, _ in 것들[i]["점들"]]
            ys = [y for i in 안 for _, y in 것들[i]["점들"]]
            곳.append((min(xs), min(ys), max(xs), max(ys), 안))
    return sorted(곳, key=lambda q: (-round(q[3] / 칸 / 3), q[0]))


# ---- 내보내기 ----
def _길이말(L, 대각):
    return f"{L * 1000:.4g}mm" if 대각 < 3 else f"{L:.2f}m"


def _곳설명(r, 번호들):
    """한 곳에서 달라진 것을 짧은 말들로."""
    셈, 길이 = Counter(), defaultdict(float)
    for i in 번호들:
        g = r["것들"][i]
        if g["무엇"] == "선":
            말 = f"{g['이름']} → {g['새이름']} 선 이름 바뀜" if g["종류"] == "바뀜" else f"{g['이름']} 선 {g['종류']}"
            길이[말] += g["거리"]
        elif g["종류"] == "바뀜":
            셈[f"{'글자 ' if g['무엇'] == '글자' else ''}{g['이름']} → {g['새이름']}"] += 1
        elif g["종류"] == "옮겨짐":
            셈[f"{'글자 ' if g['무엇'] == '글자' else ''}{g['이름']} {_길이말(g['거리'], r['대각'])} 옮겨짐"] += 1
        else:
            셈[f"{'글자 ' if g['무엇'] == '글자' else ''}{g['이름']} {g['종류']}"] += 1
    return [k if v == 1 else f"{k} ({v}개)" for k, v in 셈.items()] + [f"{k} {_길이말(v, r['대각'])}" for k, v in 길이.items()]


def _구름(x0, y0, x1, y1, 볼):
    """리비전 구름 테두리(SVG 경로)."""
    점 = []
    for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        n = max(1, round(math.hypot(bx - ax, by - ay) / 볼))
        점 += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n)]
    return f"M{점[0][0]:.1f},{점[0][1]:.1f}" + "".join(
        f"A{볼 * .55:.1f},{볼 * .55:.1f} 0 0 1 {x:.1f},{y:.1f}" for x, y in 점[1:] + 점[:1])


def _그림(path, r, 제목):
    W, H, 옆 = 1400, 1000, 480
    x0, y0, x1, y1 = _범위(r["옛"], r["새"])
    for a, b, c, d, _ in r["곳"]:  # 달라진 곳은 멀리 있어도 그림에 꼭 들어온다
        x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, c), max(y1, d)
    비율 = min((W - 100) / max(x1 - x0, 1e-9), (H - 100) / max(y1 - y0, 1e-9))
    밀x, 밀y = (W - (x1 - x0) * 비율) / 2, (H - (y1 - y0) * 비율) / 2
    X = lambda x: (x - x0) * 비율 + 밀x
    Y = lambda y: H - ((y - y0) * 비율 + 밀y)
    글 = 캐드._xml
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W + 옆} {H}" width="{W + 옆}" height="{H}" '
         f'font-family="Malgun Gothic, sans-serif"><defs><clipPath id="틀"><rect width="{W}" height="{H}"/></clipPath></defs>'
         f'<rect width="{W + 옆}" height="{H}" fill="#fff"/><g clip-path="url(#틀)">']
    바탕 = r["새"]["회색"] or [pts for _, pts in r["새"]["선"]]
    s.append('<path fill="none" stroke="#c3c7cc" stroke-width="1" d="' + "".join(
        "M" + "L".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in pts) for pts in 바탕) + '"/>')
    for g in r["것들"]:
        색, 점 = _색[g["종류"]], [(X(x), Y(y)) for x, y in g["점들"]]
        if g["무엇"] == "선":
            점선 = ' stroke-dasharray="9 6"' if g["종류"] == "없어짐" else ""
            s.append(f'<line x1="{점[0][0]:.1f}" y1="{점[0][1]:.1f}" x2="{점[1][0]:.1f}" y2="{점[1][1]:.1f}" stroke="{색}" stroke-width="4"{점선}/>')
            continue
        (ax, ay), (bx, by) = 점[0], 점[-1]
        if g["종류"] == "옮겨짐":
            L = max(math.hypot(bx - ax, by - ay), 1e-6)
            ux, uy = (bx - ax) / L, (by - ay) / L
            s.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="7" fill="none" stroke="{색}" stroke-width="2" stroke-dasharray="3 3"/>'
                     f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{색}" stroke-width="2.5"/>'
                     f'<path fill="{색}" d="M{bx:.1f},{by:.1f}L{bx - 15 * ux + 7 * uy:.1f},{by - 15 * uy - 7 * ux:.1f}'
                     f'L{bx - 15 * ux - 7 * uy:.1f},{by - 15 * uy + 7 * ux:.1f}Z"/>')
            continue
        r_ = 6 if g["무엇"] == "글자" else 9
        s.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r_}" fill="{색}" fill-opacity=".25" stroke="{색}" stroke-width="2.5"/>')
        if g["종류"] == "없어짐":
            s.append(f'<path stroke="{색}" stroke-width="2.5" d="M{bx - 6:.1f},{by - 6:.1f}l12,12m0,-12l-12,12"/>')
        elif g["종류"] == "새로 생김":
            s.append(f'<path stroke="{색}" stroke-width="2.5" d="M{bx - 6:.1f},{by:.1f}h12m-6,-6v12"/>')
    for k, (a, b, c, d, _) in enumerate(r["곳"], 1):
        u0, v0, u1, v1 = X(a) - 24, Y(d) - 24, X(c) + 24, Y(b) + 24
        s.append(f'<path fill="none" stroke="#1f4e9e" stroke-width="1.8" d="{_구름(u0, v0, u1, v1, 16)}"/>'
                 f'<circle cx="{u0:.1f}" cy="{v0:.1f}" r="14" fill="#1f4e9e"/><text x="{u0:.1f}" y="{v0 + 5:.1f}" font-size="15" '
                 f'font-weight="700" fill="#fff" text-anchor="middle">{k}</text>')
    s.append(f'</g><path d="M{W},0V{H}" stroke="#d5d8dc"/>')
    자르기 = lambda t, n: t if len(t) <= n else t[:n - 1] + "…"
    y = 44
    s.append(f'<text x="{W + 24}" y="{y}" font-size="21" font-weight="700" fill="#1b1f24">{글(자르기(제목, 34))}</text>')
    y += 34
    for 종류, 색 in _색.items():
        기호 = Counter(g["무엇"] for g in r["것들"] if g["종류"] == 종류)
        L = sum(g["거리"] for g in r["것들"] if g["종류"] == 종류 and g["무엇"] == "선")
        말 = ", ".join(([f"기호 {기호['기호']}"] if 기호["기호"] else []) + ([f"글자 {기호['글자']}"] if 기호["글자"] else [])
                      + ([f"선 {_길이말(L, r['대각'])}"] if 기호["선"] else [])) or "없음"
        s.append(f'<rect x="{W + 24}" y="{y - 13}" width="16" height="16" rx="3" fill="{색}"/>'
                 f'<text x="{W + 50}" y="{y}" font-size="16" fill="#1b1f24">{종류}: {글(말)}</text>')
        y += 27
    y += 14
    for k, 곳 in enumerate(r["곳"], 1):
        말들 = _곳설명(r, 곳[4])
        보임 = 말들[:4] + ([f"그 밖에 {len(말들) - 4}가지"] if len(말들) > 4 else [])
        if y + 22 * len(보임) > H - 60:
            s.append(f'<text x="{W + 24}" y="{y}" font-size="15" fill="#57606a">나머지 {len(r["곳"]) - k + 1}곳은 표(csv)에 있습니다</text>')
            break
        s.append(f'<circle cx="{W + 35}" cy="{y - 5}" r="12" fill="#1f4e9e"/><text x="{W + 35}" y="{y}" font-size="13" font-weight="700" '
                 f'fill="#fff" text-anchor="middle">{k}</text>')
        for 말 in 보임:
            s.append(f'<text x="{W + 56}" y="{y}" font-size="15" fill="#1b1f24">{글(자르기(말, 40))}</text>')
            y += 22
        y += 10
    s.append(f'<text x="{W + 24}" y="{H - 22}" font-size="13" fill="#57606a">회색 = 새 도면 그대로. 참고용이며 원본 도면으로 꼭 확인하세요.</text></svg>')
    Path(path).write_text("".join(s), encoding="utf-8")


def _표(path, r):
    """개수·길이 앞뒤 표와 곳별 목록을 한 csv로(엑셀에서 바로 열림)."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["구분", "이름", "옛 도면", "새 도면", "차이"])
        for 칸, 말, n in (("개수", "기호(개)", 0), ("길이", "선 길이(m)", 3)):
            for k in sorted(r["옛"][칸].keys() | r["새"][칸].keys()):
                a, b = r["옛"][칸].get(k, 0), r["새"][칸].get(k, 0)
                w.writerow([말, k, round(a, n) if n else a, round(b, n) if n else b, round(b - a, n) if n else b - a])
        if r.get("곳"):
            w.writerow([])
            w.writerow(["곳 번호", "무엇", "어떻게", "이름", "새 이름", "가로 자리(m)", "세로 자리(m)", "옮긴 거리·선 길이(m)"])
            for k, 곳 in enumerate(r["곳"], 1):
                for i in 곳[4]:
                    g = r["것들"][i]
                    w.writerow([k, g["무엇"], g["종류"], g["이름"], g["새이름"], round(g["점들"][-1][0], 3), round(g["점들"][-1][1], 3),
                                round(g["거리"], 3) or ""])


def _구름도면(path, r):
    """새 도면 위에 그대로 겹쳐 붙일 수 있는 DXF. 달라진 것만 종류별 레이어로."""
    import ezdxf
    배 = r["새"]["배"]
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = {0.001: 4, 0.01: 5, 1.0: 6, 0.0254: 1, 0.3048: 2, 1000.0: 7}.get(배, 0)
    for 종류, 색 in (("없어짐", 1), ("새로 생김", 3), ("옮겨짐", 30), ("바뀜", 6)):
        doc.layers.add("비교_" + _꼬리표[종류], color=색)
    doc.layers.add("비교_구름", color=5)
    msp = doc.modelspace()
    크기 = r["대각"] / 배 * 0.006
    P = lambda p: (p[0] / 배, p[1] / 배)
    for g in r["것들"]:
        겹 = {"layer": "비교_" + _꼬리표[g["종류"]]}
        if len(g["점들"]) == 2 and g["종류"] != "바뀜" or g["무엇"] == "선":
            msp.add_line(P(g["점들"][0]), P(g["점들"][1]), dxfattribs=겹)
        if g["무엇"] != "선":
            msp.add_circle(P(g["점들"][-1]), 크기, dxfattribs=겹)
    for k, (a, b, c, d, _) in enumerate(r["곳"], 1):
        x0, y0, x1, y1 = a / 배 - 크기 * 3, b / 배 - 크기 * 3, c / 배 + 크기 * 3, d / 배 + 크기 * 3
        점 = []
        for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            n = max(1, round(math.hypot(bx - ax, by - ay) / (크기 * 2)))
            점 += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n, 0, 0, 0.6) for i in range(n)]
        msp.add_lwpolyline(점, close=True, dxfattribs={"layer": "비교_구름"})
        msp.add_text(str(k), height=크기 * 2.5, dxfattribs={"layer": "비교_구름"}).set_placement((x0, y1 + 크기))
    doc.saveas(str(path))


def _보고(r, 옛길, 새길):
    print(f"옛 도면: {Path(옛길).name} ({r['옛']['말']})\n새 도면: {Path(새길).name} ({r['새']['말']})")
    if math.hypot(*r["옮김"]):
        dx, dy = (_길이말(abs(v), r["대각"]) for v in r["옮김"])
        print(f"도면 전체가 가로 {dx}, 세로 {dy} 옮겨져 있어 맞춰 놓고 비교했습니다(그대로 비교하려면 끝에 '그대로').")
    다름 = 0
    for 칸, 단위, n in (("개수", "개", 0), ("길이", "m", 2)):
        for k in sorted(r["옛"][칸].keys() | r["새"][칸].keys()):
            a, b = r["옛"][칸].get(k, 0), r["새"][칸].get(k, 0)
            if round(a, n) != round(b, n):
                if not 다름:
                    print("\n수량이 달라진 것")
                다름 += 1
                if 다름 <= 15:
                    print(f"  {k}: {a:.{n}f}{단위} → {b:.{n}f}{단위} ({b - a:+.{n}f}{단위})")
    if 다름 > 15:
        print(f"  … 그 밖에 {다름 - 15}가지는 표에 있습니다")
    if r["허용"] is None:
        if not 다름:
            print("개수와 길이가 모두 같습니다.")
    elif not r["것들"]:
        print("\n달라진 곳이 없습니다.")
    else:
        print(f"\n달라진 곳 {len(r['곳'])}군데")
        for k, 곳 in enumerate(r["곳"][:12], 1):
            말들 = _곳설명(r, 곳[4])
            print(f"  {k}) " + ", ".join(말들[:4]) + (f" 외 {len(말들) - 4}가지" if len(말들) > 4 else ""))
        if len(r["곳"]) > 12:
            print(f"  … 그 밖에 {len(r['곳']) - 12}군데는 그림과 표에 있습니다")
    if r["허용"] is not None:
        print(f"\n{_길이말(r['허용'], 0)}보다 작은 차이는 같은 것으로 봤습니다. '옮겨짐'은 같은 이름끼리 가까운 것을 짝지은 추정입니다.")
        print("해치, 기호의 회전·크기, 기호 안에 박힌 글자는 비교하지 않습니다.")
    for 말 in dict.fromkeys(r["옛"]["못본것"] + r["새"]["못본것"]):
        print(f"참고: {말}.")


def cmd_drawdiff(옛="", 새="", *옵션):
    """drawdiff 옛도면 새도면 [단위] [축척 100] [쪽 1] [이름 저장이름] [그대로] — 받은 도면 두 장에서 달라진 곳을 찾아 그림·표·구름 도면으로"""
    if not 옛 or not 새:
        return print("쓰는 법: drawdiff 옛도면.dxf 새도면.dxf [mm|cm|m] [축척 100] [이름 저장이름] [그대로]\n"
                     "DXF·DWG·PDF를 받습니다(DWG·PDF는 추가 프로그램이 있을 때).")
    옵션 = list(옵션)
    그대로 = "그대로" in 옵션
    if 그대로:
        옵션.remove("그대로")
    try:
        o = {**캐드._읽기옵션표(옵션), "그대로": 그대로}
        이름 = o["이름"] or "도면비교"
        if re.search(r'[\\/:*?"<>|]|\.\.', 이름):
            raise ValueError("저장 이름에는 \\ / : * ? \" < > | 를 쓸 수 없습니다")
        r = 비교(옛, 새, o)
    except ValueError as e:
        sys.exit(str(e))
    _보고(r, 옛, 새)
    폴더 = 캐드._k().PROJECTS / 이름
    폴더.mkdir(parents=True, exist_ok=True)
    _표(폴더 / "달라진점.csv", r)
    print(f"\n표: {폴더 / '달라진점.csv'}")
    if r["허용"] is not None:
        _그림(폴더 / "달라진점.svg", r, f"{Path(옛).stem} → {Path(새).stem}")
        _구름도면(폴더 / "달라진점.dxf", r)
        print(f"그림: {폴더 / '달라진점.svg'}\n캐드에 겹쳐 볼 구름 도면: {폴더 / '달라진점.dxf'}")
    print("참고용입니다. 시공·견적 전에 원본 도면으로 확인하세요.")


cmd_도면비교 = cmd_drawdiff


# ---- 시험 ----
def _가짜도면(path, 판=1, 단위=4, 옮김=(0, 0), 문앞=False):
    """20×12m 사무실. 판 2에서는 정해진 곳만 바뀐다."""
    import ezdxf
    배 = {4: 1.0, 6: 0.001}[단위]
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 단위
    P = lambda x, y: ((x + 옮김[0]) * 배, (y + 옮김[1]) * 배)
    for n in ("AP", "콘센트", "카메라"):
        doc.blocks.new(n).add_circle((0, 0), 150 * 배)
    msp = doc.modelspace()
    선 = lambda a, b, 겹: msp.add_line(P(*a), P(*b), dxfattribs={"layer": 겹})
    msp.add_lwpolyline([P(0, 0), P(20000, 0), P(20000, 12000), P(0, 12000)], close=True, dxfattribs={"layer": "벽"})
    if 문앞:  # 같은 벽을 두 토막으로 나눠 그린 것
        선((8000, 0), (8000, 3000), "벽"), 선((8000, 3000), (8000, 12000), "벽")
    else:
        선((8000, 0), (8000, 12000), "벽")
    msp.add_arc(P(8000, 2000), 900 * 배, 0, 90, dxfattribs={"layer": "문"})
    선((1000, 11000), (7000, 11000), "케이블")
    선((1000, 1000), (6000, 1000), "전선")
    기호 = {"AP": [(4000, 6000), (14000, 6000)], "콘센트": [(1000, 500), (3000, 500), (5000, 500)], "카메라": [(500, 11500)]}
    글 = [("회의실", 3000, 8000), ("폭 900", 9000, 2500)]
    if 판 == 2:
        기호["AP"] = [(4000, 6000), (15500, 6000), (18000, 10000)]  # 하나 옮김, 하나 추가
        기호["콘센트"] = [(1000, 500), (3000, 500)]                 # 하나 없어짐
        글[1] = ("폭 1200", 9000, 2500)
        선((7000, 11000), (7000, 9000), "케이블")
        msp.add_circle(P(10000, 11000), 60 * 배)
    else:
        msp.add_circle(P(10000, 11000), 50 * 배)
    for n, 자리들 in 기호.items():
        for q in 자리들:
            msp.add_blockref(n, P(*q))
    for t, x, y in 글:
        msp.add_text(t, height=300 * 배).set_placement(P(x, y))
    doc.saveas(str(path))


# ---------------------------------------------------------------- DWG를 DXF로 바꿔 다른 명령에 넘기기
DWG받는명령 = ("dxf", "read", "to3d", "stalls", "laser", "parking")  # DXF만 읽던 명령(takeoff·estimate·drawdiff는 스스로 읽는다)


def dwg바꾸기(명령, 값들, 변환=None):
    """값 가운데 DWG 파일을 `projects/_변환/`의 DXF 사본으로 바꾼 새 값들을 준다. 못 바꾸면 까닭을 알리고 None."""
    if 명령 not in DWG받는명령:
        return list(값들)
    import hashlib
    import kcad
    새값 = []
    for 값 in 값들:
        글 = str(값).strip().strip('"')
        if not 글.lower().endswith(".dwg"):
            새값.append(값)
            continue
        원본 = Path(글)
        if not 원본.is_file() and (kcad.ROOT / 원본).is_file():
            원본 = kcad.ROOT / 원본
        if not 원본.is_file():
            print(f"파일이 없습니다: {글}")
            return None
        원본 = 원본.resolve()
        상태 = 원본.stat()  # 폴더가 다르거나 고친 도면이면 사본 이름도 달라져 섞이지 않는다
        꼬리 = hashlib.md5(f"{원본}|{상태.st_mtime_ns}|{상태.st_size}".encode("utf-8")).hexdigest()[:6]
        사본 = kcad.PROJECTS / "_변환" / f"{원본.stem}_{꼬리}.dxf"
        까닭 = (변환 or _dwg변환)(원본, 사본)
        if 까닭:
            print(까닭)
            return None
        print(f"DWG를 DXF 사본으로 바꿔 읽습니다(원본은 그대로): {사본}")
        새값.append(str(사본))
    return 새값


def _dwg변환(원본, 사본):
    """ODA File Converter로 바꾼다. 잘 되면 빈 글, 아니면 사용자에게 보일 까닭."""
    if 사본.is_file() and 사본.stat().st_size:
        return ""  # 같은 도면을 이미 바꿔 두었음
    import os
    import 명령_캐드 as 캐드
    if not 캐드._oda경로찾기():
        return ("이 PC에는 DWG를 읽는 변환기가 없습니다. 캐드에서 '다른 이름으로 저장 → DXF'로 저장해 주세요.\n"
                "(무료 ODA File Converter를 설치하면 DWG를 바로 읽습니다. 선택 설치)")
    from ezdxf.addons import odafc
    사본.parent.mkdir(parents=True, exist_ok=True)
    임시 = 사본.with_name(f"{사본.stem}_{os.getpid()}.dxf")  # 두 명령이 같은 도면을 함께 바꿔도 반쯤 쓴 파일을 읽지 않게
    try:
        odafc.convert(str(원본), str(임시), version="R2018", audit=True, replace=True)
        os.replace(임시, 사본)
    except Exception:
        임시.unlink(missing_ok=True)
    if not 사본.is_file() or not 사본.stat().st_size:
        return "이 DWG를 바꾸지 못했습니다(파일이 손상됐거나 암호가 걸렸거나 아주 새로운 판). 캐드에서 DXF로 저장해 주세요."
    return ""


def 자체시험():
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        o = {"단위": "", "축척": None, "쪽": 1, "매핑": str(t / "없음.json"), "그대로": False}
        _가짜도면(t / "옛.dxf")
        _가짜도면(t / "같음.dxf", 문앞=True)
        _가짜도면(t / "새.dxf", 2)
        _가짜도면(t / "새m.dxf", 2, 단위=6, 옮김=(50000, 7000))
        r = 비교(t / "옛.dxf", t / "같음.dxf", o)
        assert not r["것들"], f"같은 도면인데 다르다고 함: {r['것들'][:3]}"

        def 확인(r):
            셈 = Counter((g["무엇"], g["종류"], g["이름"], g["새이름"]) for g in r["것들"])
            바람 = {("기호", "옮겨짐", "AP", ""): 1, ("기호", "새로 생김", "AP", ""): 1, ("기호", "없어짐", "콘센트", ""): 1,
                  ("글자", "바뀜", "폭 900", "폭 1200"): 1, ("선", "새로 생김", "케이블", ""): 1,
                  ("기호", "바뀜", "원 지름 100mm", "원 지름 120mm"): 1}
            assert 셈 == 바람, f"달라진 것이 다름: {셈}"
            옮 = next(g for g in r["것들"] if g["종류"] == "옮겨짐")
            선 = next(g for g in r["것들"] if g["무엇"] == "선")
            assert abs(옮["거리"] - 1.5) < 0.002 and abs(선["거리"] - 2.0) < 0.002, (옮["거리"], 선["거리"])
            assert r["새"]["개수"]["AP"] - r["옛"]["개수"]["AP"] == 1
            assert abs(r["새"]["길이"]["케이블"] - r["옛"]["길이"]["케이블"] - 2) < 0.002
        r = 비교(t / "옛.dxf", t / "새.dxf", o)
        확인(r)
        assert r["옮김"] == (0.0, 0.0)
        assert sorted(i for 곳 in r["곳"] for i in 곳[4]) == list(range(len(r["것들"]))), "번호 묶음에서 빠지거나 겹친 것"
        r2 = 비교(t / "옛.dxf", t / "새m.dxf", o)  # 단위가 다르고 통째로 옮겨진 도면
        확인(r2)
        assert abs(r2["옮김"][0] - 50) < 0.002 and abs(r2["옮김"][1] - 7) < 0.002, r2["옮김"]

        import ezdxf
        for 이름, 겹들, 선들 in (("가", "전선", [(0, 5000)]), ("나", "통신", [(0, 5000)]), ("다", "전선", [(0, 3000)])):
            d = ezdxf.new("R2010")
            d.header["$INSUNITS"] = 4
            d.modelspace().add_line((0, 4000), (5000, 4000), dxfattribs={"layer": "벽"})
            for a, b in 선들:
                d.modelspace().add_line((a, 0), (b, 0), dxfattribs={"layer": 겹들})
            d.modelspace().add_arc((2500, 2000), 700 if 이름 != "다" else 800, 0, 180, dxfattribs={"layer": "문"})
            d.saveas(str(t / f"{이름}.dxf"))
        것 = 비교(t / "가.dxf", t / "나.dxf", o)["것들"]
        assert [(g["종류"], g["이름"], g["새이름"]) for g in 것] == [("바뀜", "전선", "통신")], f"선 이름 바뀜: {것}"
        것 = 비교(t / "가.dxf", t / "다.dxf", o)["것들"]
        줄 = [g for g in 것 if g["이름"] == "전선"]
        assert len(줄) == 1 and 줄[0]["종류"] == "없어짐" and abs(줄[0]["거리"] - 2) < 0.002, f"짧아진 선: {줄}"
        assert {g["종류"] for g in 것 if g["이름"] == "문"} == {"없어짐", "새로 생김"}, "휜 선 크기 바뀜을 놓침"

        d = ezdxf.readfile(str(t / "새m.dxf"))
        d.header["$INSUNITS"] = 4
        d.saveas(str(t / "단위틀림.dxf"))
        try:
            비교(t / "옛.dxf", t / "단위틀림.dxf", o)
            raise AssertionError("단위가 틀린 도면을 그냥 비교함")
        except ValueError as e:
            assert "1000배" in str(e), e

        _그림(t / "g.svg", r, "옛 <1> & 새")
        import xml.etree.ElementTree as ET
        ET.parse(t / "g.svg")
        _표(t / "p.csv", r)
        assert "콘센트,3,2,-1" in (t / "p.csv").read_text(encoding="utf-8-sig")
        _구름도면(t / "g.dxf", r2)  # 새 도면 단위(m)·자리 그대로인지
        겹 = ezdxf.readfile(str(t / "g.dxf"))
        c = [e.dxf.center for e in 겹.modelspace().query('CIRCLE[layer=="비교_없어짐"]')]
        assert 겹.header["$INSUNITS"] == 6 and len(c) == 1 and abs(c[0].x - 55) < 0.01 and abs(c[0].y - 7.5) < 0.01, c
        with contextlib.redirect_stdout(io.StringIO()) as 글:
            _보고(r2, "옛.dxf", "새m.dxf")
        assert "맞춰 놓고" in 글.getvalue() and "AP: 2개 → 3개 (+1개)" in 글.getvalue(), 글.getvalue()
        # DWG 넘기기: 변환기가 없는 PC에서도 도는 시험(가짜 변환)
        (t / "평면.dwg").write_bytes(b"x")
        (t / "곁").mkdir()
        (t / "곁" / "평면.dwg").write_bytes(b"x")
        with contextlib.redirect_stdout(io.StringIO()) as 글:
            a = dwg바꾸기("to3d", ["이름", f'"{t / "평면.dwg"}"', "두께", "3"], lambda x, y: "")
            b = dwg바꾸기("read", [str(t / "곁" / "평면.dwg")], lambda x, y: "")
            assert dwg바꾸기("read", [str(t / "없는.dwg")], lambda x, y: "") is None
            assert dwg바꾸기("read", [str(t / "평면.dwg")], lambda x, y: "못 바꿈") is None
        assert a[0] == "이름" and a[1].endswith(".dxf") and a[2:] == ["두께", "3"], a
        assert a[1] != b[0], "폴더만 다른 같은 이름의 DWG가 서로 덮음"
        assert "파일이 없습니다" in 글.getvalue() and "못 바꿈" in 글.getvalue()
        assert dwg바꾸기("takeoff", ["가.dwg"]) == ["가.dwg"]  # 스스로 읽는 명령은 그대로
