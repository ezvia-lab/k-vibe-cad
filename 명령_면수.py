"""도면에 그려진 주차 칸 세기(stalls)와 식재 배치도(planting). 참고용.

stalls 도면.dxf|svg [단위 m|mm|cm] [레이어 이름] [이름 저장이름]
planting 20 10 느티나무:6:둘레 회양목:0.5:경계 [건물 x,y,w,h] [여유=1] [이름=마당]
planting 0,0 30,0 30,12 12,12 12,25 0,25 소나무:5:엇갈림:10개 [둘레|격자|엇갈림]

원본 도면은 고치지 않고, 결과는 projects/이름/ 에 새 파일로 만듭니다.
"""
import csv
import html
import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

import 도우미
from 명령_도면 import _svg, _안내, _파일

ROOT = Path(__file__).resolve().parent

# ================================================================ (A) 면수 세기
색 = {"일반형": "#9cc3ff", "확장형": "#8fe0b0", "경형": "#ffe27a", "장애인 전용": "#c7a6ff",
     "평행": "#ffc08a", "평행 경형": "#ffd9b8", "크기 다름": "#ff9a9a"}
허용 = 50  # 크기 분류 허용 오차 mm
폭범위, 길이범위 = (1650, 3900), (3400, 7050)


def _표준():
    """규격 사전(주차장법 시행규칙 제3조, 현행 조문 확인)의 칸 크기 {종류: (폭, 길이)}."""
    표 = {t: (도우미._찾기("주차칸", f"{t} 폭"), 도우미._찾기("주차칸", f"{t} 길이")) for t in ("일반형", "확장형", "경형", "장애인 전용")}
    for t, 이름 in (("일반형", "평행"), ("경형", "평행 경형")):
        표[이름] = (도우미._찾기("평행 주차칸", f"{t} 폭"), 도우미._찾기("평행 주차칸", f"{t} 길이"))
    return {k: v for k, v in 표.items() if v[0] and v[1]}


def _종류(폭, 길이, 표):
    for 이름, (w, h) in 표.items():
        if abs(폭 - w) <= 허용 and abs(길이 - h) <= 허용:
            return 이름
    return "크기 다름"


def _넓이(점):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(점, 점[1:] + 점[:1])) / 2


def _안(p, 점):
    안 = False
    for (x1, y1), (x2, y2) in zip(점, 점[1:] + 점[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            안 = not 안
    return 안


def _겹친넓이(a, b):
    """볼록 다각형 a, b(반시계)의 겹친 넓이."""
    out = a
    for p, q in zip(b, b[1:] + b[:1]):
        ex, ey = q[0] - p[0], q[1] - p[1]
        inp, out = out, []
        side = [ex * (y - p[1]) - ey * (x - p[0]) for x, y in inp]
        for i in range(len(inp)):
            j = (i + 1) % len(inp)
            if side[i] >= 0:
                out.append(inp[i])
            if (side[i] >= 0) != (side[j] >= 0):
                t = side[i] / (side[i] - side[j])
                out.append((inp[i][0] + t * (inp[j][0] - inp[i][0]), inp[i][1] + t * (inp[j][1] - inp[i][1])))
        if len(out) < 3:
            return 0.0
    return abs(_넓이(out))


# ---------------------------------------------------------------- 읽기
def _풀기(항목, 레이어=None, 깊이=0, 끔=frozenset()):
    """블록(회전·배율·배열·중첩)을 풀어 (도형, 레이어)를 낸다."""
    for e in 항목:
        lay = 레이어 if 레이어 and e.dxf.layer == "0" else e.dxf.layer
        if e.dxftype() == "INSERT":
            if 깊이 >= 6 or lay in 끔:
                continue
            try:
                배열 = e.multi_insert() if getattr(e, "mcount", 1) > 1 else [e]
                for 하나 in 배열:
                    yield from _풀기(list(하나.virtual_entities()), lay, 깊이 + 1, 끔)
            except Exception:
                yield None, lay
        elif lay not in 끔:
            yield e, lay


def _dxf읽기(path):
    """(도형 [(점들, 닫힘, 레이어)], 단위코드, 못 읽은 수, 끈 레이어)"""
    import ezdxf
    from ezdxf import path as ezpath
    with tempfile.TemporaryDirectory() as 임시:  # 한글 경로 대비
        shutil.copy(path, Path(임시) / "x.dxf")
        doc = ezdxf.readfile(str(Path(임시) / "x.dxf"))
    끔 = frozenset(l.dxf.name for l in doc.layers if l.is_off() or l.is_frozen())
    코드 = doc.header.get("$INSUNITS", 0)
    도형, 못 = [], 0
    for e, lay in _풀기(doc.modelspace(), 끔=끔):
        if e is None:
            못 += 1
            continue
        kind = e.dxftype()
        try:
            if kind == "LINE":
                도형.append(([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)], False, lay))
            elif kind in ("LWPOLYLINE", "POLYLINE"):
                p = ezpath.make_path(e)
                if not p.has_curves:
                    pts = [(v.x, v.y) for v in p.flattening(1)]
                else:
                    b = p.bbox().size
                    pts = [(v.x, v.y) for v in p.flattening(max(b.x, b.y, 1e-6) / 500)]
                닫힘 = bool(getattr(e, "closed", False) or getattr(e, "is_closed", False))
                if len(pts) >= 2:
                    도형.append((pts, 닫힘, lay))
            elif kind in ("SOLID", "TRACE", "HATCH", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "TEXT", "MTEXT", "DIMENSION", "POINT"):
                pass  # 칸 선으로 보지 않는다
            else:
                못 += 1
        except Exception:
            못 += 1
    return 도형, 코드, 못, 끔


def _svg읽기(path):
    raw = _svg(path)
    도형 = [(g["pts"], True, g["layer"]) for g in raw["loops"] if not g.get("circle")]
    도형 += [(g["pts"], False, g["layer"]) for g in raw["opens"]]
    머리 = Path(path).read_text(encoding="utf-8", errors="ignore")[:2000]
    from svgelements import SVG
    문서 = SVG.parse(str(path))  # viewBox 한 단위가 좌표 얼마로 바뀌었는지
    vb = 문서.viewbox
    try:
        px = min(float(문서.width) / float(vb.width), float(문서.height) / float(vb.height))
    except (AttributeError, TypeError, ValueError, ZeroDivisionError):
        px = 1.0
    # 종이(가장 큰 배경 네모)는 대지로 보지 않는다
    if 도형:
        def 상자(pts):
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            return (max(xs) - min(xs)) * (max(ys) - min(ys))
        if re.search(r'<svg[^>]*>\s*(<[^>]*>\s*){0,3}?<rect[^>]*fill="(#fff|#ffffff|white)"', 머리):
            도형.remove(max(도형, key=lambda g: 상자(g[0])))
    return 도형, px


# ---------------------------------------------------------------- 칸 찾기
def _정리점(pts):
    """겹친 점·일직선 점을 뺀 꼭짓점."""
    pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 10]
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) <= 10:
        pts = pts[:-1]
    i = 0
    while len(pts) > 3 and i < len(pts):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) <= 10 * max(math.dist(a, c), 1):
            del pts[i]
        else:
            i += 1
    return pts


def _칸모양(점):
    """네 점이 칸 크기의 볼록 네모면 (폭, 길이, 반시계 점), 아니면 None."""
    a = _넓이(점)
    if a < 0:
        점, a = 점[::-1], -a
    변 = [math.dist(점[i], 점[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        p, q, r = 점[i - 1], 점[i], 점[(i + 1) % 4]
        cr = (q[0] - p[0]) * (r[1] - q[1]) - (q[1] - p[1]) * (r[0] - q[0])
        if cr <= 0.6 * math.dist(p, q) * math.dist(q, r):  # 오목하거나 37도보다 뾰족
            return None
    if abs(변[0] - 변[2]) > 250 or abs(변[1] - 변[3]) > 250:
        return None
    길이 = max((변[0] + 변[2]) / 2, (변[1] + 변[3]) / 2)
    폭 = a / 길이
    if 폭범위[0] <= 폭 <= 폭범위[1] and 길이범위[0] <= 길이 <= 길이범위[1] and 길이 > 폭 * 1.15:
        return 폭, 길이, 점
    return None


def _직선들(도형):
    """모든 변을 모아 같은 직선 위의 겹치거나 맞닿은 선을 하나로. {방향번호: (ux, uy, [(offset, t0, t1, 레이어)])}"""
    변 = []
    for pts, 닫힘, lay in 도형:
        for a, b in zip(pts, pts[1:] + pts[:1] if 닫힘 else pts[1:]):
            if math.dist(a, b) >= 300:
                각 = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
                변.append((0.0 if 각 > 179.7 else 각, a, b, lay))
    변.sort(key=lambda s: s[0])
    묶음 = []
    for s in 변:
        if 묶음 and s[0] - 묶음[-1][-1][0] <= 0.3 and s[0] - 묶음[-1][0][0] <= 1.0:
            묶음[-1].append(s)
        else:
            묶음.append([s])
    방향들 = []
    for g in 묶음:
        r = math.radians(sum(s[0] for s in g) / len(g))
        ux, uy = math.cos(r), math.sin(r)
        줄 = []
        for _, a, b, lay in g:
            t0, t1 = sorted((a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy))
            줄.append(((-(a[0] + b[0]) * uy + (a[1] + b[1]) * ux) / 2, t0, t1, lay))
        줄.sort()
        선, 같은 = [], []

        def 합치기():
            off = sum(s[0] for s in 같은) / len(같은)
            cur = None
            for _, t0, t1, lay in sorted(같은, key=lambda s: s[1]):
                if cur and t0 <= cur[2] + 60:
                    cur[2] = max(cur[2], t1)
                else:
                    if cur:
                        선.append(tuple(cur))
                    cur = [off, t0, t1, lay]
            선.append(tuple(cur))

        for s in 줄:
            if 같은 and s[0] - 같은[-1][0] > 40:
                합치기()
                같은 = []
            같은.append(s)
        합치기()
        방향들.append((ux, uy, 선))
    return 방향들


def _후보(방향들, 표):
    """나란한 두 선(칸 옆선) 사이를 가로선·선 끝에서 잘라 칸 후보를 만든다."""
    G = 10000
    격자 = {}
    for d, (ux, uy, 선) in enumerate(방향들):
        for off, t0, t1, lay in 선:
            a = (ux * t0 - uy * off, uy * t0 + ux * off)
            b = (ux * t1 - uy * off, uy * t1 + ux * off)
            조각 = (d, a, b)
            n = int(math.dist(a, b) // (G / 2)) + 1
            for 칸 in {(int((a[0] + (b[0] - a[0]) * k / n) // G), int((a[1] + (b[1] - a[1]) * k / n) // G)) for k in range(n + 1)}:
                격자.setdefault(칸, []).append(조각)
    폭표 = [w for w, _ in 표.values()]
    out = []
    for d, (ux, uy, 선) in enumerate(방향들):
        nx, ny = -uy, ux
        for i, (o1, a0, a1, lay) in enumerate(선):
            j = i + 1
            while j < len(선) and 선[j][0] - o1 <= 길이범위[1]:
                o2, b0, b1, lay2 = 선[j]
                j += 1
                간격 = o2 - o1
                if 간격 < 폭범위[0] or min(a1, b1) - max(a0, b0) < -6000:
                    continue
                # 두 선을 가로지르는 선: (선1 위 위치, 선2 위 위치)
                주변 = set()
                mid = (o1 + o2) / 2
                lo, hi = min(a0, b0), max(a1, b1)
                for k in range(int((hi - lo) // (G / 2)) + 2):
                    t = min(lo + k * G / 2, hi)
                    cx, cy = int((ux * t + nx * mid) // G), int((uy * t + ny * mid) // G)
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            주변.update(격자.get((cx + dx, cy + dy), ()))
                자름 = []
                for e, p, q in 주변:
                    if e == d:
                        continue
                    po, qo = p[0] * nx + p[1] * ny, q[0] * nx + q[1] * ny
                    if abs(qo - po) < 0.6 * math.dist(p, q):  # 40도 미만으로 만나면 칸 변이 아니다
                        continue
                    if min(po, qo) > o1 + 60 or max(po, qo) < o2 - 60:
                        continue
                    pt, qt = p[0] * ux + p[1] * uy, q[0] * ux + q[1] * uy
                    t1 = pt + (qt - pt) * (o1 - po) / (qo - po)
                    t2 = pt + (qt - pt) * (o2 - po) / (qo - po)
                    if a0 - 60 <= t1 <= a1 + 60 and b0 - 60 <= t2 <= b1 + 60:
                        자름.append((t1, t2 - t1, True))
                if 자름:  # 열린 앞쪽: 두 옆선이 나란히 끝나는 곳
                    for shift in {round(c[1] / 50) * 50 for c in 자름}:
                        for e1, e2 in ((a0, b0), (a1, b1)):
                            if abs((e2 - e1) - shift) <= 120 and all(abs(e1 - c[0]) > 400 for c in 자름 if c[2]):
                                자름.append((e1, e2 - e1, False))
                elif abs(a0 - b0) <= 60 and abs(a1 - b1) <= 60 and any(abs(간격 - w) <= 허용 for w in 폭표):
                    # 옆선만 있는 경우: 같은 간격·같은 길이의 선이 3개 이상 이어질 때만
                    def 이웃(o):
                        return any(abs(s[0] - o) <= 60 and abs(s[1] - a0) <= 60 and abs(s[2] - a1) <= 60 for s in 선)
                    if 이웃(o1 - 간격) or 이웃(o2 + 간격):
                        자름 = [(a0, b0 - a0, False), (a1, b1 - a1, False)]
                자름.sort()
                for x, (t, s, 진짜) in enumerate(자름):
                    for u, s2, 진짜2 in 자름[x + 1:]:
                        if u - t > 길이범위[1] + 3000:
                            break
                        if u - t < 1500 or abs(s - s2) > 120:
                            continue
                        점 = [(ux * a + nx * o, uy * a + ny * o) for a, o in ((t, o1), (u, o1), (u + s2, o2), (t + s, o2))]
                        모양 = _칸모양(점)
                        if not 모양:
                            continue
                        # 사이에 다른 옆선이 있으면 이웃한 두 선이 아니다
                        if any(o1 + 200 < c[0] < o2 - 200 and min(c[2], u) - max(c[1], t) > 0.7 * (u - t) for c in 선[i + 1:j - 1]):
                            continue
                        out.append({"점": 모양[2], "폭": 모양[0], "길이": 모양[1], "그린변": 2 + 진짜 + 진짜2, "레이어": lay, "닫힘": False})
    return out


def 찾기(도형, 표):
    """실제 mm 도형 → 겹치지 않게 고른 칸 목록."""
    후보 = []
    for pts, 닫힘, lay in 도형:
        if 닫힘 or (len(pts) >= 4 and math.dist(pts[0], pts[-1]) <= 10):
            q = _정리점(pts)
            모양 = _칸모양(q) if len(q) == 4 else None
            if 모양:
                후보.append({"점": 모양[2], "폭": 모양[0], "길이": 모양[1], "그린변": 4, "레이어": lay, "닫힘": True})
    후보 += _후보(_직선들(도형), 표)
    for c in 후보:
        c["종류"] = _종류(c["폭"], c["길이"], 표)
    후보.sort(key=lambda c: (c["종류"] == "크기 다름", not c["닫힘"], -c["그린변"], -c["길이"] if c["종류"] == "크기 다름" else 0))
    G, 격자, 칸들 = 5000, {}, []
    for c in 후보:
        cx = sum(p[0] for p in c["점"]) / 4
        cy = sum(p[1] for p in c["점"]) / 4
        a = _넓이(c["점"])
        gx, gy = int(cx // G), int(cy // G)
        근처 = [o for x in range(gx - 2, gx + 3) for y in range(gy - 2, gy + 3) for o in 격자.get((x, y), ())]
        if any(math.dist((cx, cy), o["중심"]) < 6000 and _겹친넓이(c["점"], o["점"]) > 0.25 * min(a, o["면적"]) for o in 근처):
            continue
        c.update({"중심": (cx, cy), "면적": a})
        격자.setdefault((gx, gy), []).append(c)
        칸들.append(c)
    # 번호는 위 줄부터, 왼쪽에서 오른쪽
    칸들.sort(key=lambda c: (-round(c["중심"][1] / 2000), c["중심"][0]))
    return 칸들


def _배(도형, 배):
    return [([(x * 배, y * 배) for x, y in p], c, l) for p, c, l in 도형]


def _단위정하기(도형, 후보배, 표):
    """단위가 없을 때: 후보 배율 중 표준 칸이 가장 많이 나오는 것."""
    모든 = [p for g in 도형 for p in g[0]]
    크기 = max(max(p[0] for p in 모든) - min(p[0] for p in 모든), max(p[1] for p in 모든) - min(p[1] for p in 모든))
    최선 = None
    for 말, 배 in 후보배:
        if not 3000 <= 크기 * 배 <= 3_000_000:
            continue
        칸들 = 찾기(_배(도형, 배), 표)
        점수 = (sum(c["종류"] != "크기 다름" for c in 칸들), len(칸들))
        if 최선 is None or 점수 > 최선[0]:
            최선 = (점수, 말, 배, 칸들)
    return 최선


def 세기(path, 단위="", 레이어=""):
    """도면 파일 → 결과 dict. 읽을 수 없으면 ValueError."""
    path = Path(path)
    표 = _표준()
    단위표 = {"mm": 1.0, "밀리": 1.0, "cm": 10.0, "센티": 10.0, "m": 1000.0, "미터": 1000.0}
    if 단위 and 단위.lower() not in 단위표:
        raise ValueError(f"모르는 단위입니다: {단위}. m·cm·mm 중에서 붙여 주세요.")
    알림 = []
    svg = path.suffix.lower() == ".svg"
    try:
        if svg:
            도형, px = _svg읽기(path)
            못, 끔, 코드 = 0, (), 0
        else:
            도형, 코드, 못, 끔 = _dxf읽기(path)
    except Exception:
        raise ValueError("도면을 읽지 못했습니다. 파일이 깨졌을 수 있습니다. 캐드에서 DXF로 다시 저장해 주세요.")
    if not 도형:
        raise ValueError("도면에 선이 없습니다(글자·치수·그림만 있거나 빈 도면).")
    레이어들 = Counter(l for _, _, l in 도형)
    if 레이어:
        도형 = [g for g in 도형 if g[2].lower() == 레이어.lower()]
        if not 도형:
            raise ValueError(f"'{레이어}' 레이어에 선이 없습니다. 있는 레이어: {', '.join(list(레이어들)[:15])}")
    if svg:
        if 단위:
            말, 배 = f"SVG 좌표 1 = 1{단위} (직접 지정)", 단위표[단위.lower()] / px
            칸들 = 찾기(_배(도형, 배), 표)
        else:
            후보배 = [("SVG 좌표 1 = 1m로 봄", 1000 / px), ("SVG 좌표 1 = 1mm로 봄", 1 / px), ("SVG 화면 크기(96dpi)로 봄", 25.4 / 96)]
            # 축척이 다른 그림: 가장 흔한 '길이가 폭의 2배쯤인 네모'를 일반형(길이 5m)으로 맞춰 본다
            긴 = Counter()
            for pts, 닫힘, _ in 도형:
                q = _정리점(pts) if 닫힘 else []
                if len(q) == 4:
                    a, b = sorted((math.dist(q[0], q[1]), math.dist(q[1], q[2])))
                    if a > 0 and 1.8 < b / a < 2.2:
                        긴[round(b, 1)] += 1
            후보배 += [("가장 많은 네모를 일반형(길이 5m)으로 맞춤", 표["일반형"][1] / v) for v, _ in 긴.most_common(2) if v]
            최선 = _단위정하기(도형, 후보배, 표)
            if not 최선:
                raise ValueError("SVG의 실제 크기를 알 수 없습니다. '단위 m' 또는 '단위 mm'를 붙여 주세요.")
            _, 말, 배, 칸들 = 최선
            알림.append("SVG는 실제 크기가 적혀 있지 않아 추정했습니다. 다르면 '단위 m'처럼 붙이세요.")
    else:
        이름 = {1: ("인치", 25.4), 2: ("피트", 304.8), 4: ("mm", 1.0), 5: ("cm", 10.0), 6: ("m", 1000.0)}.get(코드)
        if 단위:
            말, 배 = f"{단위} (직접 지정)", 단위표[단위.lower()]
            칸들 = 찾기(_배(도형, 배), 표)
        elif 이름:
            말, 배 = f"{이름[0]} (파일에 적힘)", 이름[1]
            칸들 = 찾기(_배(도형, 배), 표)
        else:
            최선 = _단위정하기(도형, [("mm", 1.0), ("m", 1000.0), ("cm", 10.0)], 표)
            if not 최선:
                raise ValueError("단위를 알 수 없습니다. '단위 m' 또는 '단위 mm'를 붙여 주세요.")
            _, 말, 배, 칸들 = 최선
            말 += " (파일에 단위가 없어 추정, 확인 필요)"
    도형 = _배(도형, 배)
    # 대지: 칸 넓이 합보다 넉넉히 크고 칸을 품는 닫힌 선('대지'·'경계' 레이어 우선)
    칸합 = sum(c["면적"] for c in 칸들)
    닫힌 = [(abs(_넓이(q)), bool(re.search("대지|경계|SITE|BOUND", l, re.I)), q) for p, c, l in 도형
          if c and len(q := _정리점(p)) >= 3]
    닫힌 = [g for g in 닫힌 if g[0] >= max(1.2 * 칸합, 100e6) and 칸들
          and sum(_안(c["중심"], g[2]) for c in 칸들) >= 0.95 * len(칸들)]
    # 도면 틀보다 대지를 고르도록, 칸을 모두 품는 선 가운데 가장 작은 것
    대지 = min(닫힌, key=lambda g: (not g[1], g[0])) if 닫힌 else None
    if 못:
        알림.append(f"읽지 못한 도형 {못}개는 건너뛰었습니다(3D 면·외부 참조 등).")
    if 끔:
        알림.append(f"꺼 두거나 얼린 레이어 {len(끔)}개는 세지 않았습니다.")
    return {"칸들": 칸들, "도형": 도형, "단위": 말, "대지": 대지, "알림": 알림, "표": 표}


# ---------------------------------------------------------------- 결과 그림·표
def _그림(r, target, 제목):
    칸들, 도형 = r["칸들"], r["도형"]
    pts = [p for c in 칸들 for p in c["점"]] + [p for g in 도형 for p in g[0]]
    x0, x1 = min(p[0] for p in pts) / 1000, max(p[0] for p in pts) / 1000
    y0, y1 = min(p[1] for p in pts) / 1000, max(p[1] for p in pts) / 1000
    W, H = x1 - x0, y1 - y0
    k = min(1060 / max(W, 1e-6), 1400 / max(H, 1e-6), 60)  # 1m = k화소
    pw = max(W * k + 40, 1000)
    X = lambda x: 20 + (x / 1000 - x0) * k
    Y = lambda y: 76 + (y1 - y / 1000) * k
    글 = lambda x, y, s, z=16, extra="": f'<text x="{x:.1f}" y="{y:.1f}" font-size="{z}" {extra}>{html.escape(s)}</text>'
    수 = Counter(c["종류"] for c in 칸들)
    부 = [글(20, 30, f"{제목} — 센 칸 {len(칸들):,}면 (참고용, 원본 도면과 견줘 확인하세요)", 20, 'font-weight="bold"')]
    lx = 20
    for 종류, 빛 in 색.items():
        if 수[종류]:
            s = f"{종류} {수[종류]:,}"
            부.append(f'<rect x="{lx}" y="44" width="18" height="14" fill="{빛}" stroke="#333"/>' + 글(lx + 24, 57, s, 15))
            lx += 50 + 15 * len(s)
    if any(c["그린변"] < 4 for c in 칸들):
        부.append(f'<rect x="{lx}" y="44" width="18" height="14" fill="none" stroke="#c00" stroke-dasharray="4 2"/>' + 글(lx + 24, 57, "빨간 점선 = 안 그린 변이 있음", 15))
    d = "".join("M" + " L".join(f"{X(x):.1f} {Y(y):.1f}" for x, y in p) + ("Z" if c else "") for p, c, _ in 도형)
    for n, c in enumerate(칸들, 1):
        열림 = c["그린변"] < 4
        모양 = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in c["점"])
        부.append(f'<polygon points="{모양}" fill="{색[c["종류"]]}" fill-opacity="0.8" stroke="{"#c00" if 열림 else "#1a3f80"}" stroke-width="1"'
                 + (' stroke-dasharray="4 2"' if 열림 else "") + "/>")
    부.append(f'<path d="{d}" fill="none" stroke="#555" stroke-width="0.8"/>')
    for n, c in enumerate(칸들, 1):
        z = max(min(c["폭"] / 1000 * k * 0.8 / max(len(str(n)), 2) * 1.3, 18), 3)
        부.append(글(X(c["중심"][0]), Y(c["중심"][1]) + z * 0.35, str(n), f"{z:.1f}", 'text-anchor="middle" fill="#111"'))
    ph = H * k + 96
    Path(target).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {pw:.0f} {ph:.0f}" width="{pw:.0f}" height="{ph:.0f}" '
                            f'font-family="Malgun Gothic, sans-serif"><rect width="100%" height="100%" fill="#fff"/>{"".join(부)}</svg>', encoding="utf-8")


def _이름(글):
    s = re.sub(r'[\\/:*?"<>|]+', "_", str(글)).strip(" ._")
    return s or "도면"


def cmd_stalls(file="", *옵션):
    """도면에 그려진 주차 칸 세기: stalls 도면.dxf [단위 m] [레이어 이름] [이름 저장이름]"""
    if not file:
        sys.exit("쓰는 법: stalls 도면.dxf|도면.svg [단위 m|mm] [레이어 이름] [이름 저장이름]")
    path = _파일(file)
    안내 = _안내(path)
    if 안내:
        if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".gif"):
            안내 = "그림·사진·PDF 도면의 칸은 세지 못합니다. 캐드에서 DXF로 저장해 주세요."
        sys.exit(안내)
    값, i, 말 = {"단위": "", "레이어": "", "이름": ""}, 0, [str(a).strip() for a in 옵션 if str(a).strip()]
    while i < len(말):
        k, eq, v = 말[i].partition("=")
        if k in 값:
            if not eq:
                if i + 1 >= len(말):
                    sys.exit(f"'{k}' 다음에 값을 붙여 주세요.")
                i, v = i + 1, 말[i + 1]
            값[k] = v
        elif k.lower() in ("mm", "cm", "m", "미터"):
            값["단위"] = k
        else:
            sys.exit(f"모르는 말입니다: {말[i]}. 예: stalls 도면.dxf 단위 m 레이어 주차선 이름 지하1층")
        i += 1
    try:
        r = 세기(path, 값["단위"], 값["레이어"])
    except ValueError as e:
        sys.exit(str(e))
    칸들 = r["칸들"]
    print(f"파일: {path.name} · 단위: {r['단위']}")
    for g in r["알림"]:
        print(f"알림: {g}")
    if not 칸들:
        sys.exit("주차 칸 크기(폭 약 1.7~3.9m, 길이 3.4~7m)의 네모를 찾지 못했습니다. 단위('단위 m')와 레이어를 확인해 주세요.")
    print(f"주차 면수: {len(칸들):,}면 (도면에 그려진 선 기준, 참고용)")
    수 = Counter(c["종류"] for c in 칸들)
    for 종류 in 색:
        if 수[종류]:
            크기 = r["표"].get(종류)
            print(f"  {종류}: {수[종류]:,}면" + (f" ({크기[0] / 1000:g}×{크기[1] / 1000:g}m)" if 크기 else " (표준 크기와 5cm 넘게 다름)"))
    층 = Counter(c["레이어"] for c in 칸들)
    print("레이어별: " + ", ".join(f"{k} {v}" for k, v in 층.most_common(8)))
    열림 = sum(c["그린변"] < 4 for c in 칸들)
    if 열림:
        print(f"확실하지 않은 칸: {열림:,}면 (앞쪽 등 선이 안 그려진 변이 있음, 그림의 빨간 점선)")
    대지 = r["대지"]
    if 대지:
        넓이 = 대지[0] / 1e6
        print(f"대지(칸을 모두 감싸는 닫힌 선으로 가정): 약 {넓이:,.0f}㎡ · 1면당 {넓이 / len(칸들):,.1f}㎡")
        q = 대지[2]
        계 = 도우미.주차설계(q, 각도=90)
        도우미.알림.clear()
        if 계["대수"]:
            차 = 계["대수"] - len(칸들)
            print(f"견주기: 이 외곽선을 빈 땅으로 보고 직각·일반형만 새로 채우면 약 {계['대수']:,}면 (지금보다 {차:+,}면).")
            print("  가정: 건물·기둥·출입구·조경을 빼지 않은 값이라 실제로는 더 적습니다.")
    else:
        print("대지 외곽선(칸을 감싸는 닫힌 선)을 찾지 못해 넓이·더 넣기 견주기는 생략했습니다.")
    이름 = _이름(값["이름"] or path.stem)
    폴더 = ROOT / "projects" / 이름
    폴더.mkdir(parents=True, exist_ok=True)
    svg, 표파일 = 폴더 / f"{이름}_면수.svg", 폴더 / f"{이름}_면수.csv"
    _그림(r, svg, 이름)
    try:
        with open(표파일, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["번호", "종류", "가로(m)", "세로(m)", "레이어", "x(m)", "y(m)", "확인"])
            for n, c in enumerate(칸들, 1):
                w.writerow([n, c["종류"], f"{c['폭'] / 1000:.2f}", f"{c['길이'] / 1000:.2f}", c["레이어"],
                            f"{c['중심'][0] / 1000:.2f}", f"{c['중심'][1] / 1000:.2f}", "" if c["그린변"] == 4 else "안 그린 변 있음"])
    except PermissionError:
        sys.exit(f"{표파일.name}이 엑셀에 열려 있어 저장하지 못했습니다. 닫고 다시 해 주세요.")
    print(f"확인용 그림: {svg}\n표: {표파일}")
    print("※ 참고용입니다. 그림의 번호·색을 원본 도면과 꼭 견줘 보세요(빠진 칸·잘못 센 칸).")


# ================================================================ (B) 식재 배치도
식재색 = ["#2e7d32", "#c62828", "#1565c0", "#ef6c00", "#6a1b9a", "#00838f", "#8d6e63", "#ad1457"]
배치말 = {"둘레": "둘레", "경계": "경계", "격자": "격자", "엇갈림": "엇갈림"}
식재쓰는법 = ("쓰는 법: planting 가로m 세로m|꼭짓점 x,y … 종류:간격m[:둘레|경계|격자|엇갈림][:3줄|10개][:수관=4] … "
          "[건물 x,y,w,h] [여유=1] [이름=마당]\n예: planting 20 10 느티나무:6:둘레 회양목:0.5:경계")


def _선거리(p, a, b):
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _안쪽선(점, d):
    """반시계 다각형을 d만큼 안으로 옮긴 꼭짓점."""
    선 = []
    for a, b in zip(점, 점[1:] + 점[:1]):
        L = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        선.append(((a[0] - uy * d, a[1] + ux * d), (ux, uy)))
    out = []
    for (p, u), (q, v) in zip(선[-1:] + 선[:-1], 선):
        c = u[0] * v[1] - u[1] * v[0]
        if abs(c) < 1e-9:
            out.append(q)
        else:
            t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / c
            out.append((p[0] + u[0] * t, p[1] + u[1] * t))
    return out


def 식재읽기(말):
    """명령 말 → (대지 점(m), 수종 목록, 건물 목록, 이름, 여유)"""
    말 = [str(a).strip() for a in 말 if str(a).strip()]
    if len(말) == 1:
        말 = 말[0].split()
    점, 수, 종, 건물, 이름, 여유, 기본 = [], [], [], [], "식재배치", None, "격자"
    i = 0
    while i < len(말):
        a = 말[i]
        if a in 배치말:
            기본 = a
        elif a == "건물" or a.startswith("건물="):
            v = a[3:] if "=" in a else (말[i + 1] if i + 1 < len(말) else "")
            i += 0 if "=" in a else 1
            n = re.findall(r"-?\d+(?:\.\d+)?", v)
            if len(n) != 4 or float(n[2]) <= 0 or float(n[3]) <= 0:
                raise ValueError("건물은 '건물 x,y,가로,세로'(m)로 적어 주세요. 예: 건물 5,3,8,4")
            건물.append(tuple(map(float, n)))
        elif a.startswith("이름="):
            이름 = _이름(a[3:])
        elif a.startswith("여유="):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)m?", a[3:])
            if not m:
                raise ValueError("여유는 '여유=1'처럼 m 숫자로 적어 주세요.")
            여유 = float(m.group(1))
        elif ":" in a:
            칸 = a.split(":")
            m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|cm)?", 칸[1])
            if not 칸[0] or not m:
                raise ValueError(f"'{a}'를 읽지 못했습니다. 종류:간격(m) 꼴로 적어 주세요. 예: 느티나무:6")
            s = float(m.group(1)) / (100 if m.group(2) == "cm" else 1)
            if not 0.1 <= s <= 50:
                raise ValueError(f"'{a}': 간격은 0.1m~50m 사이로 적어 주세요.")
            one = {"이름": 칸[0], "간격": s, "배치": None, "줄": 1, "개": None, "수관": None}
            맨수 = None
            for f in 칸[2:]:
                if f in 배치말:
                    one["배치"] = f
                elif x := re.fullmatch(r"(\d+)(줄|개|주)?", f):
                    if x.group(2) == "줄":
                        one["줄"] = int(x.group(1))
                    elif x.group(2):
                        one["개"] = int(x.group(1))
                    else:
                        맨수 = int(x.group(1))
                elif x := re.fullmatch(r"수관=?(\d+(?:\.\d+)?)m?", f):
                    one["수관"] = float(x.group(1))
                else:
                    raise ValueError(f"'{a}'의 '{f}'를 모르겠습니다. 둘레·경계·격자·엇갈림·3줄·10개·수관=4 중에서 적어 주세요.")
            one["맨수"] = 맨수
            종.append(one)
        elif re.fullmatch(r"-?\d+(\.\d+)?,-?\d+(\.\d+)?", a):
            점.append(tuple(map(float, a.split(","))))
        elif x := re.fullmatch(r"(\d+(?:\.\d+)?)m?(?:[x×*](\d+(?:\.\d+)?)m?)?", a):
            수 += [float(v) for v in x.groups() if v]
        else:
            raise ValueError(f"모르는 말입니다: {a}\n{식재쓰는법}")
        i += 1
    if not 점 and len(수) == 2 and min(수) > 0:
        w, h = 수
        점 = [(0, 0), (w, 0), (w, h), (0, h)]
    if len(점) > 3 and 점[0] == 점[-1]:
        점 = 점[:-1]
    if len(점) < 3 or abs(_넓이(점)) < 0.5:
        raise ValueError("땅 크기를 읽지 못했습니다(가로 세로 2개, 또는 꼭짓점 3개 이상).\n" + 식재쓰는법)
    if max(max(abs(x), abs(y)) for x, y in 점) > 1000:
        raise ValueError("땅이 1km보다 큽니다. 크기는 m로 적어 주세요(mm 아님).")
    if not 종:
        raise ValueError("심을 나무를 적어 주세요. 예: 느티나무:6:둘레\n" + 식재쓰는법)
    if _넓이(점) < 0:
        점 = 점[::-1]
    for t in 종:
        t["배치"] = t["배치"] or 기본
        if t["맨수"] is not None:
            if t["배치"] in ("둘레", "경계"):
                t["줄"] = t["맨수"]
            else:
                t["개"] = t["맨수"]
        t["교목"] = t["간격"] >= 2
        t["가정수관"] = t["수관"] is None
        if t["수관"] is None:  # 그림용 가정값(기준 아님)
            t["수관"] = min(t["간격"] * 0.8, 5.0) if t["교목"] else t["간격"]
    return 점, 종, 건물, 이름, 여유


def 심기(점, 종, 건물, 여유=None):
    """수종마다 자리 [(x, y)]를 t['자리']에 넣는다. 가장자리·건물·다른 수종과 겹치지 않게."""
    xs, ys = [p[0] for p in 점], [p[1] for p in 점]
    놓임, G = {}, 3.0
    큰r = max(t["수관"] for t in 종) / 2
    울타리 = max([t["수관"] / 2 * 2 + (t["줄"] - 1) * t["간격"] for t in 종 if t["배치"] == "경계"], default=0)

    def 되나(p, t, r, m):
        if not _안(p, 점) or any(_선거리(p, a, b) < m - 1e-6 for a, b in zip(점, 점[1:] + 점[:1])):
            return False
        for x, y, w, h in 건물:
            if math.hypot(max(x - p[0], 0, p[0] - x - w), max(y - p[1], 0, p[1] - y - h)) < r - 1e-6:
                return False
        gx, gy, n = int(p[0] // G), int(p[1] // G), int((r + 큰r) // G) + 1
        for i in range(gx - n, gx + n + 1):
            for j in range(gy - n, gy + n + 1):
                for q, rr, who in 놓임.get((i, j), ()):
                    need = min(t["간격"], t["수관"]) * 0.9 if who is t else r + rr
                    if math.dist(p, q) < need - 1e-6:
                        return False
        return True

    def 놓기(p, t):
        t["자리"].append(p)
        놓임.setdefault((int(p[0] // G), int(p[1] // G)), []).append((p, t["수관"] / 2, t))

    # 경계 울타리 → 큰 나무 → 작은 것
    for t in sorted(종, key=lambda t: (t["배치"] != "경계", -t["수관"])):
        t["자리"] = []
        r, s = t["수관"] / 2, t["간격"]
        m = r if 여유 is None else 여유
        if t["배치"] != "경계" and 여유 is None:
            m += 울타리
        넓 = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if 넓 / (s * s) > 40000:
            raise ValueError(f"{t['이름']}: 간격에 비해 땅이 너무 넓습니다(4만 자리 넘음). 간격을 넓히거나 구역을 나눠 주세요.")
        if t["배치"] in ("둘레", "경계"):
            for 줄 in range(t["줄"]):
                고리 = _안쪽선(점, m + 줄 * s)
                for a, b in zip(고리, 고리[1:] + 고리[:1]):
                    L = math.dist(a, b)
                    n = max(int(L / s + 1e-6), 1)
                    for k in range(n):
                        p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                        if 되나(p, t, r, m):
                            놓기(p, t)
        else:
            dy = s * math.sqrt(3) / 2 if t["배치"] == "엇갈림" else s
            w, h = max(xs) - min(xs) - 2 * m, max(ys) - min(ys) - 2 * m
            if w >= 0 and h >= 0:
                nx, ny = int(w / s + 1e-6), int(h / dy + 1e-6)
                x0, y0 = min(xs) + m + (w - nx * s) / 2, min(ys) + m + (h - ny * dy) / 2
                for j in range(ny + 1):
                    for i in range(nx + 1):
                        p = (x0 + i * s + (s / 2 if t["배치"] == "엇갈림" and j % 2 else 0), y0 + j * dy)
                        if (t["개"] is None or len(t["자리"]) < t["개"]) and 되나(p, t, r, m):
                            놓기(p, t)
        if t["개"] is not None:
            del_from = t["개"]
            if len(t["자리"]) > del_from:
                버림 = t["자리"][del_from:]
                del t["자리"][del_from:]
                for p in 버림:
                    칸 = 놓임[(int(p[0] // G), int(p[1] // G))]
                    칸[:] = [e for e in 칸 if not (e[2] is t and e[0] == p)]
    return 종


def _식재그림(점, 종, 건물, 이름, target):
    x0, y0 = min(p[0] for p in 점), min(p[1] for p in 점)
    W, H = max(p[0] for p in 점) - x0, max(p[1] for p in 점) - y0
    k = min(820 / W, 640 / H)
    pw = max(W * k + 190, 900)
    X = lambda x: 80 + (x - x0) * k
    Y = lambda y: 110 + (y0 + H - y) * k
    부 = []

    def 글(x, y, s, z=14, extra=""):
        부.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{z}" {extra}>{html.escape(str(s))}</text>')

    def 선(x1, y1, x2, y2, c="#333", w=1):
        부.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}"/>')

    글(30, 34, f"{이름} — 식재 평면도 (참고용)", 22, 'font-weight="bold"')
    글(30, 58, f"대지 {abs(_넓이(점)):,.1f}㎡ · 단위 m · 수관 지름·가장자리 여유는 가정값")
    모양 = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in 점)
    부.append(f'<polygon points="{모양}" fill="#f4f8ec" stroke="#222" stroke-width="2"/>')
    for x, y, w, h in 건물:
        부.append(f'<rect x="{X(x):.1f}" y="{Y(y + h):.1f}" width="{w * k:.1f}" height="{h * k:.1f}" fill="#cfd4da" stroke="#333" stroke-width="1.5"/>')
        if w * k >= 50 and h * k >= 20:
            글(X(x + w / 2), Y(y + h / 2) + 5, "건물", 14, 'text-anchor="middle"')
    for n, t in sorted(enumerate(종, 1), key=lambda v: v[1]["교목"]):  # 관목 먼저, 교목 위에
        c = 식재색[(n - 1) % len(식재색)]
        rr = max(t["수관"] / 2 * k, 2)
        for x, y in t["자리"]:
            if t["교목"]:
                부.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{rr:.1f}" fill="{c}" fill-opacity="0.16" stroke="{c}" stroke-width="1.5"/>')
                선(X(x) - 3, Y(y), X(x) + 3, Y(y), c)
                선(X(x), Y(y) - 3, X(x), Y(y) + 3, c)
                if rr >= 14:
                    글(X(x), Y(y) - 5, n, 11, f'text-anchor="middle" fill="{c}"')
            else:
                부.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{max(rr * 0.85, 2):.1f}" fill="{c}" fill-opacity="0.85"/>')
    # 치수: 변마다 길이(바깥쪽)
    for a, b in zip(점, 점[1:] + 점[:1]):
        L = math.dist(a, b)
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L  # 반시계 다각형의 바깥
        ax, ay, bx, by = X(a[0]) + nx * 22, Y(a[1]) - ny * 22, X(b[0]) + nx * 22, Y(b[1]) - ny * 22
        선(ax, ay, bx, by, "#777")
        for p, q, r, s in ((X(a[0]), Y(a[1]), ax, ay), (X(b[0]), Y(b[1]), bx, by)):
            선(p + nx * 4, q - ny * 4, r + nx * 4, s - ny * 4, "#777")
        각 = math.degrees(math.atan2(by - ay, bx - ax))
        if 각 > 90 or 각 <= -90:
            각 += 180 if 각 <= -90 else -180
        mx, my = (ax + bx) / 2 + nx * 9, (ay + by) / 2 - ny * 9
        글(mx, my, f"{L:,.2f}".rstrip("0").rstrip("."), 13, f'text-anchor="middle" dominant-baseline="middle" transform="rotate({각:.1f} {mx:.1f} {my:.1f})"')
    # 방위·축척자
    bx = pw - 50
    부.append(f'<path d="M{bx} 30 l10 30 l-10 -8 l-10 8 z" fill="#222"/>')
    글(bx, 76, "북(가정)", 12, 'text-anchor="middle"')
    bar = max([b for b in (1, 2, 5, 10, 20, 50, 100, 200) if b <= W / 4] or [1])
    by = 110 + H * k + 60
    선(80, by, 80 + bar * k, by, "#222", 3)
    for x in (80, 80 + bar * k):
        선(x, by - 6, x, by + 6, "#222", 2)
    글(80 + bar * k + 10, by + 5, f"{bar}m")
    # 수량표
    열 = (30, 90, 140, 370, 460, 550, 660)
    y = by + 30
    for x, s in zip(열, ("번호", "기호", "수종", "수량", "간격", "수관(가정)", "배치")):
        글(x, y + 16, "수관 지름" if x == 550 else s, 14, 'font-weight="bold"')
    선(30, y + 24, 760, y + 24)
    for n, t in enumerate(종, 1):
        y += 28
        c = 식재색[(n - 1) % len(식재색)]
        글(열[0] + 8, y + 18, n)
        if t["교목"]:
            부.append(f'<circle cx="103" cy="{y + 13}" r="10" fill="{c}" fill-opacity="0.16" stroke="{c}" stroke-width="1.5"/>')
            선(100, y + 13, 106, y + 13, c)
            선(103, y + 10, 103, y + 16, c)
        else:
            부.append(f'<circle cx="103" cy="{y + 13}" r="5" fill="{c}"/>')
        이 = t["이름"] if len(t["이름"]) <= 14 else t["이름"][:13] + "…"
        for x, s in zip(열[2:], (이, f"{len(t['자리']):,}주", f"{t['간격']:g}m",
                                f"{t['수관']:g}m" + (" (가정)" if t["가정수관"] else ""), t["배치"])):
            글(x, y + 18, s)
    y += 50
    선(30, y - 16, 760, y - 16)
    글(30, y + 4, f"합계 {sum(len(t['자리']) for t in 종):,}주 · 참고용, 수종·식재 기준은 현행 조경 설계 기준 확인", 14, 'font-weight="bold"')
    ph = y + 30
    Path(target).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {pw:.0f} {ph:.0f}" width="{pw:.0f}" height="{ph:.0f}" '
                            f'font-family="Malgun Gothic, sans-serif"><rect width="100%" height="100%" fill="#fff"/>{"".join(부)}</svg>', encoding="utf-8")


def _식재dxf(점, 종, 건물, 이름, target):
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new("R2010", setup=False)
    doc.units = units.MM
    doc.styles.new("한글", dxfattribs={"font": "malgun.ttf"})
    msp = doc.modelspace()
    mm = lambda p: (p[0] * 1000, p[1] * 1000)
    for lay, c in (("대지", 7), ("건물", 8), ("치수", 8), ("표", 7)):
        doc.layers.add(lay, color=c)
    x0, y0 = min(p[0] for p in 점), min(p[1] for p in 점)
    x1, y1 = max(p[0] for p in 점), max(p[1] for p in 점)
    h = max(x1 - x0, y1 - y0) * 1000 / 60  # 글자 높이

    def 글(s, p, 층="표", z=None):
        msp.add_text(str(s), dxfattribs={"layer": 층, "height": z or h, "style": "한글"}).set_placement(p)

    msp.add_lwpolyline([mm(p) for p in 점], close=True, dxfattribs={"layer": "대지"})
    for x, y, w, d in 건물:
        msp.add_lwpolyline([mm(p) for p in ((x, y), (x + w, y), (x + w, y + d), (x, y + d))], close=True, dxfattribs={"layer": "건물"})
    for n, t in enumerate(종, 1):
        층 = f"식재_{n}_" + re.sub(r'[<>/\\":;?*|=,\']', "_", t["이름"])
        doc.layers.add(층, color=(3, 1, 5, 30, 6, 4, 34, 230)[(n - 1) % 8])
        r = t["수관"] * 500
        blk = doc.blocks.new(f"TREE{n}")
        blk.add_circle((0, 0), r)
        if t["교목"]:
            c = min(150, r / 2)
            blk.add_line((-c, 0), (c, 0))
            blk.add_line((0, -c), (0, c))
        else:
            blk.add_circle((0, 0), r * 0.2)
        for p in t["자리"]:
            msp.add_blockref(f"TREE{n}", mm(p), dxfattribs={"layer": 층})
    for a, b in zip(점, 점[1:] + 점[:1]):
        L = math.dist(a, b)
        nx, ny = (b[1] - a[1]) / L * h * 1.5, -(b[0] - a[0]) / L * h * 1.5
        글(f"{L:.2f}m", (mm(a)[0] / 2 + mm(b)[0] / 2 + nx - h, mm(a)[1] / 2 + mm(b)[1] / 2 + ny), "치수")
    y = y0 * 1000 - 5 * h
    글(f"{이름} 식재 수량표 (참고용, 도면 위쪽=북 가정)", (x0 * 1000, y))
    for n, t in enumerate(종, 1):
        y -= 1.8 * h
        글(f"{n}. {t['이름']}  {len(t['자리'])}주  간격 {t['간격']:g}m  수관 {t['수관']:g}m{'(가정)' if t['가정수관'] else ''}  {t['배치']}", (x0 * 1000, y))
    글("수종·식재 기준은 현행 조경 설계 기준 확인", (x0 * 1000, y - 1.8 * h))
    with tempfile.TemporaryDirectory() as 임시:  # 한글 경로 대비
        doc.saveas(str(Path(임시) / "p.dxf"))
        shutil.move(str(Path(임시) / "p.dxf"), str(target))


def cmd_planting(*말):
    """식재 배치도: planting 20 10 느티나무:6:둘레 회양목:0.5:경계"""
    if not 말:
        sys.exit(식재쓰는법)
    try:
        점, 종, 건물, 이름, 여유 = 식재읽기(말)
        심기(점, 종, 건물, 여유)
    except ValueError as e:
        sys.exit(str(e))
    if not any(t["자리"] for t in 종):
        sys.exit("심을 자리가 없습니다. 땅을 넓히거나 간격·여유·수관을 줄여 주세요.")
    폴더 = ROOT / "projects" / 이름
    폴더.mkdir(parents=True, exist_ok=True)
    svg, dxf = 폴더 / f"{이름}_식재.svg", 폴더 / f"{이름}_식재.dxf"
    _식재그림(점, 종, 건물, 이름, svg)
    _식재dxf(점, 종, 건물, 이름, dxf)
    print(f"식재 배치 (대지 {abs(_넓이(점)):,.1f}㎡)")
    for n, t in enumerate(종, 1):
        모자람 = f" (요청 {t['개']}주, 자리가 모자람)" if t["개"] and len(t["자리"]) < t["개"] else ""
        print(f"  {n}. {t['이름']}: {len(t['자리']):,}주 · 간격 {t['간격']:g}m · {t['배치']}{모자람}")
    print("가정: 수관 지름" + " / ".join(f" {t['이름']} {t['수관']:g}m" for t in 종)
          + (f", 가장자리 여유 {여유:g}m" if 여유 is not None else ", 수관이 땅 밖으로 안 나가게") + " (고치려면 '수관=4', '여유=1')")
    print(f"그림: {svg}\n캐드: {dxf}")
    print("※ 참고용, 수종·식재 기준은 현행 조경 설계 기준 확인. 지하 매설물·일조·토심은 따지지 않았습니다.")


# ================================================================ 자체 시험
def 자체시험():
    """계산이 틀리면 오류를 낸다(selftest가 부른다)."""
    import ezdxf
    from ezdxf import units

    def 세어(그리기, 바른, 무엇, 단위=units.MM, 배=1000):
        doc = ezdxf.new("R2010")
        doc.units = 단위
        msp = doc.modelspace()
        P = lambda x, y: (x * 배, y * 배)
        그리기(doc, msp, P)
        with tempfile.TemporaryDirectory() as 임시:
            f = Path(임시) / "t.dxf"
            doc.saveas(str(f))
            본 = len(세기(f)["칸들"])
        if 본 != 바른:
            raise RuntimeError(f"면수 시험 '{무엇}': {본}면 (바른 값 {바른})")

    def 네모(msp, P, x, y, w=2.5, h=5.0):
        msp.add_lwpolyline([P(x, y), P(x + w, y), P(x + w, y + h), P(x, y + h)], close=True)

    def 닫힌(doc, msp, P):
        for i in range(8):
            네모(msp, P, i * 2.5, 0)
        네모(msp, P, 0, 11, 2.6, 5.2)
        네모(msp, P, 3, 11, 3.3, 5)
        네모(msp, P, 7, 11, 6.0, 2.0)

    def 빗(doc, msp, P, 겹=False):
        for i in range(11):
            msp.add_line(P(i * 2.5, 0), P(i * 2.5, 10 if 겹 else 5))
        msp.add_line(P(0, 5 if 겹 else 0), P(25, 5 if 겹 else 0))

    def 블록(doc, msp, P):
        b = doc.blocks.new("S")
        for a, c in (((0, 5), (0, 0)), ((0, 0), (2.5, 0)), ((2.5, 0), (2.5, 5))):
            b.add_line(P(*a), P(*c))
        for i in range(4):
            msp.add_blockref("S", P(i * 2.5, 0))
        msp.add_blockref("S", P(40, 0), dxfattribs={"rotation": 90})
        msp.add_blockref("S", P(60, 20), dxfattribs={"xscale": -1})
        a = msp.add_blockref("S", P(0, 20))
        a.grid(size=(2, 3), spacing=(12 * P(1, 0)[0], 2.5 * P(1, 0)[0]))

    def 사선(doc, msp, P):
        s = 2.5 * math.sqrt(2)
        d = 5 / math.sqrt(2)
        for i in range(7):
            msp.add_line(P(i * s, 0), P(i * s + d, d))
        msp.add_line(P(0, 0), P(6 * s, 0))

    def 중복(doc, msp, P):
        for _ in range(2):
            빗(doc, msp, P)
        for i in range(10):
            네모(msp, P, i * 2.5, 0)

    def 잡선(doc, msp, P):
        빗(doc, msp, P)
        msp.add_lwpolyline([P(-10, -10), P(40, -10), P(40, 30), P(-10, 30)], close=True, dxfattribs={"layer": "대지"})
        for i in range(10):
            네모(msp, P, i * 2.5 + 0.25, 0.6, 2.0, 0.15)  # 바퀴 멈춤턱
        for x in (3, 9, 15):
            네모(msp, P, x, 14, 0.6, 0.6)  # 기둥
        msp.add_line(P(-5, 8), P(33, 8))
        msp.add_line(P(1, 12), P(7, 19))
        msp.add_text("주차장", dxfattribs={"height": P(1, 0)[0]}).set_placement(P(5, 9))

    세어(닫힌, 11, "닫힌 선")
    세어(빗, 10, "빗살 한 줄")
    세어(lambda *a: 빗(*a, 겹=True), 20, "등 맞댄 두 줄")
    세어(블록, 12, "블록·회전·뒤집기·배열")
    세어(사선, 6, "45도")
    세어(중복, 10, "두 번 그린 선")
    세어(빗, 10, "m 단위", units.M, 1)
    세어(빗, 10, "단위 없음(m)", 0, 1)
    세어(잡선, 10, "기둥·잡선·글자")

    점, 종, 건물, _, 여유 = 식재읽기(("20", "10", "느티나무:6:둘레", "회양목:0.5:경계"))
    심기(점, 종, 건물, 여유)
    나무, 울 = 종
    if not (나무["자리"] and 80 <= len(울["자리"]) <= 120):
        raise RuntimeError(f"식재 시험: 나무 {len(나무['자리'])}, 회양목 {len(울['자리'])}")
    for x, y in 나무["자리"]:
        if min(x, y, 20 - x, 10 - y) < 나무["수관"] / 2 - 1e-6 or any(
                math.dist((x, y), q) < (나무["수관"] + 울["수관"]) / 2 - 1e-6 for q in 울["자리"]):
            raise RuntimeError("식재 시험: 나무가 땅 밖으로 나가거나 울타리와 겹칩니다")
    점, 종, 건물, _, 여유 = 식재읽기(("20", "20", "소나무:4:격자:7개", "건물", "0,0,10,20"))
    심기(점, 종, 건물, 여유)
    if len(종[0]["자리"]) != 7 or any(x < 10 for x, _ in 종[0]["자리"]):
        raise RuntimeError(f"식재 시험(건물·개수): {종[0]['자리']}")
