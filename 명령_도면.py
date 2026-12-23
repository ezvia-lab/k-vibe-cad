"""도면 명령: read(도면 깊게 읽기), to3d(DXF·SVG 도면 → 3D). model.py에서는 도면돌출·도면벽을 쓴다.

DXF는 ezdxf, SVG는 svgelements로 읽는다(새 패키지 없음). 계산은 파이썬으로 먼저 하고,
3D는 build 때 한 번에 합친다(조각마다 합치면 멈춘다). kcad는 함수 안에서 늦게 불러온다.
"""
import math
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from 명령_건축 import ARCHITECT, MIN_WALL, NOTICE, PLATE, UNIT_WORDS, UNITS

ROOT = Path(__file__).resolve().parent
WALL_NAME = re.compile(r"벽|wall|칸막이|partition", re.I)  # 벽 레이어로 볼 이름
WALL_MAX = 800  # 닫힌 도형이 이보다 얇으면(실제 mm) 벽 덩어리, 두꺼우면 방 윤곽선(벽 중심선)으로 본다. 가정
PAIR = (50, 600)  # 평행한 두 선을 겹선 벽으로 볼 간격(실제 mm). 가정
MAX_SEG = 2000  # 벽 선이 이보다 많으면 멈춘다(build가 너무 오래 걸림)
SCALES = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000)
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff", ".pdf"}
KINDS = {"LINE": "선", "LWPOLYLINE": "폴리선", "POLYLINE": "폴리선", "ARC": "호", "CIRCLE": "원", "ELLIPSE": "타원",
         "SPLINE": "곡선", "TEXT": "글자", "MTEXT": "글자", "DIMENSION": "치수"}


class 도면오류(Exception):
    pass


# ---------------------------------------------------------------- 작은 계산
def _넓이(pts):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1])) / 2


def _둘레(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def _안(pt, pts):
    x, y, inside = pt[0], pt[1], False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _상자(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _수(v):
    return f"{v:,.1f}".rstrip("0").rstrip(".")


def _면적글(a):
    return f"{a / 1e6:,.2f}㎡" if a >= 1e6 else f"{a:,.0f}mm²"


def _원본(path):
    """model.py 옆 도면. 없으면(selftest처럼 model.py만 복사된 경우) examples의 같은 이름 폴더에서 찾는다."""
    path = Path(path)
    if not path.exists():
        spare = ROOT / "examples" / path.parent.name / path.name
        if spare.exists():
            return spare
    return path


def _파일(file):
    path = Path(str(file).strip().strip('"'))
    return path if path.exists() or not (ROOT / path).exists() else ROOT / path


def _안내(path):
    """DXF·SVG가 아니면 알맞은 안내 글, 읽을 수 있으면 None."""
    ext = path.suffix.lower()
    if ext == ".dwg":
        return "DWG는 바로 읽지 못합니다. 캐드에서 '다른 이름으로 저장 → DXF'로 저장해 주세요."
    if ext in PICTURES:
        return ("그림·사진·PDF 도면은 이 명령으로 읽지 않습니다. AI 도우미가 눈으로 읽고 `new`로 옮깁니다.\n"
                "보이지 않는 치수는 지어내지 않고 묻습니다.")
    if ext not in (".dxf", ".svg"):
        return "읽을 수 있는 도면은 DXF·SVG입니다. DWG는 DXF로 저장해 주세요."
    if not path.is_file():
        return f"파일이 없습니다: {path}"
    return None


# ---------------------------------------------------------------- 도면 읽기(실제 mm로)
def _풀기(entities, layer=None, depth=0):
    for e in entities:
        lay = layer if layer and e.dxf.layer == "0" else e.dxf.layer
        if e.dxftype() == "INSERT":
            if depth < 4:
                try:
                    yield from _풀기(list(e.virtual_entities()), lay, depth + 1)
                except Exception:
                    pass
        else:
            yield e, lay


def _원(cx, cy, r, layer):
    pts = [(cx + r * math.cos(k * math.pi / 24), cy + r * math.sin(k * math.pi / 24)) for k in range(48)]
    return {"pts": pts, "layer": layer, "circle": (cx, cy, r)}


def _dxf(path, tol0):
    import ezdxf
    from ezdxf import bbox
    from ezdxf import path as ezpath
    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()
    box = bbox.extents(msp, fast=True)
    size0 = max(box.size.x, box.size.y) if box.has_data else 0.0
    tol = size0 / 3000 if size0 else tol0
    loops, opens, texts, kinds, skipped = [], [], [], defaultdict(Counter), 0
    for e, layer in _풀기(msp):
        kind = e.dxftype()
        kinds[layer][KINDS.get(kind, "기타")] += 1
        try:
            if kind == "CIRCLE":
                c = e.dxf.center
                loops.append(_원(c.x, c.y, e.dxf.radius, layer))
            elif kind == "LINE":
                s, t = e.dxf.start, e.dxf.end
                opens.append({"pts": [(s.x, s.y), (t.x, t.y)], "layer": layer})
            elif kind in ("ARC", "LWPOLYLINE", "POLYLINE", "ELLIPSE", "SPLINE"):
                pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(tol)]
                pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-9]
                closed = bool(getattr(e, "closed", False) or getattr(e, "is_closed", False))
                if len(pts) > 2 and math.dist(pts[0], pts[-1]) <= size0 * 1e-6 + 1e-9:
                    pts, closed = pts[:-1], True
                if closed and len(pts) >= 3:
                    loops.append({"pts": pts, "layer": layer, "circle": None})
                elif len(pts) >= 2:
                    opens.append({"pts": pts, "layer": layer})
            elif kind == "TEXT":
                texts.append(e.dxf.text)
            elif kind == "MTEXT":
                texts.append(e.plain_text())
            elif kind == "DIMENSION":
                m = e.get_measurement()
                m = m if isinstance(m, (int, float)) else getattr(m, "magnitude", 0)
                t = e.dxf.get("text", "") or "<>"
                texts.append("치수 " + t.replace("<>", f"{m:g}"))
        except Exception:
            skipped += 1
    return {"code": doc.header.get("$INSUNITS", 0), "size0": size0, "loops": loops, "opens": opens,
            "texts": texts, "kinds": kinds, "skipped": skipped, "count": sum(sum(c.values()) for c in kinds.values())}


def _svg(path):
    from svgelements import SVG, Circle, Close, Line, Move, Path as SPath, Shape
    loops, opens, kinds = [], [], defaultdict(Counter)
    for el in SVG.parse(str(path)).elements():
        if not isinstance(el, Shape):
            continue
        layer = el.id or "svg"
        if isinstance(el, Circle) and abs(el.rx - el.ry) < 1e-9:
            kinds[layer]["원"] += 1
            loops.append(_원(el.cx, -el.cy, el.rx, layer))
            continue
        kinds[layer]["모양"] += 1
        pts, closed = [], False
        for seg in SPath(el).segments():
            if isinstance(seg, Move):
                if len(pts) >= 2:
                    (loops if closed and len(pts) >= 3 else opens).append({"pts": pts, "layer": layer, "circle": None})
                pts, closed = [(seg.end.x, -seg.end.y)], False
            elif isinstance(seg, Close):
                closed = True
            elif isinstance(seg, Line):
                pts.append((seg.end.x, -seg.end.y))
            elif seg.end is not None:
                pts += [(q.x, -q.y) for q in (seg.point(k / 12) for k in range(1, 13))]
        if len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-6:
            pts, closed = pts[:-1], True
        if len(pts) >= 2:
            (loops if closed and len(pts) >= 3 else opens).append({"pts": pts, "layer": layer, "circle": None})
    every = [p for g in loops + opens for p in g["pts"]]
    size0 = max(_상자(every)[2] - _상자(every)[0], _상자(every)[3] - _상자(every)[1]) if every else 0.0
    return {"code": "svg", "size0": size0, "loops": loops, "opens": opens, "texts": [], "kinds": kinds, "skipped": 0,
            "count": sum(sum(c.values()) for c in kinds.values())}


def _잇기(opens, tol):
    """끝이 맞닿은 열린 선(선·호)을 레이어별로 이어, 한 바퀴 닫히면 닫힌 도형으로 바꾼다."""
    def key(p):
        return round(p[0] / tol), round(p[1] / tol)
    loops, rest, groups = [], [], defaultdict(list)
    for o in opens:
        groups[o["layer"]].append(o)
    for layer, items in groups.items():
        ends = defaultdict(list)
        for i, o in enumerate(items):
            ends[key(o["pts"][0])].append(i)
            ends[key(o["pts"][-1])].append(i)
        seen = set()
        for i in range(len(items)):
            if i in seen:
                continue
            comp, stack = set(), [i]
            while stack:
                j = stack.pop()
                if j not in comp:
                    comp.add(j)
                    stack += ends[key(items[j]["pts"][0])] + ends[key(items[j]["pts"][-1])]
            seen |= comp
            nodes = {key(items[j]["pts"][k]) for j in comp for k in (0, -1)}
            if len(comp) < 2 or any(len(ends[n]) != 2 for n in nodes):
                rest += [items[j] for j in comp]
                continue
            j, pts, used = min(comp), list(items[min(comp)]["pts"]), {min(comp)}
            while len(used) < len(comp):
                end = key(pts[-1])
                j = next(k for k in ends[end] if k not in used)
                more = items[j]["pts"] if key(items[j]["pts"][0]) == end else items[j]["pts"][::-1]
                pts += more[1:]
                used.add(j)
            if math.dist(pts[0], pts[-1]) <= tol * 2:
                pts = pts[:-1]
            if len(pts) >= 3:
                loops.append({"pts": pts, "layer": layer, "circle": None})
    return loops, rest


def _읽기(file, 단위=""):
    """도면 → 실제 mm 좌표의 닫힌 도형(loops)·열린 선(opens)·글자·레이어 통계."""
    path = Path(file)
    try:
        raw = _svg(path) if path.suffix.lower() == ".svg" else _dxf(path, 0.01)
    except Exception:
        raise 도면오류(f"도면을 읽지 못했습니다. 파일이 깨졌거나 {path.suffix.upper()[1:]} 파일이 아닐 수 있습니다.")
    tol = max(raw["size0"] * 1e-6, 1e-9)
    more, opens = _잇기(raw["opens"], tol)
    loops = raw["loops"] + more
    walls_named = any(WALL_NAME.search(k) for k in raw["kinds"])
    hint = walls_named or sum(len(o["pts"]) - 1 for o in opens) > len(loops)
    size0, code = raw["size0"], raw["code"]
    if code == "svg":
        name, to_mm, how = "mm", 25.4 / 96, "SVG 크기(96dpi)로 환산"
    elif 단위:
        forced = UNIT_WORDS.get(str(단위).strip().lower())
        if not forced:
            raise 도면오류(f"모르는 단위입니다: {단위}. mm·cm·m·인치·피트 중에서 골라 주세요.")
        (name, to_mm), how = forced, "직접 지정"
    elif code in UNITS:
        (name, to_mm), how = UNITS[code], "파일에 적힘"
    elif walls_named and size0:
        (name, to_mm) = ("m", 1000.0) if size0 < 500 else ("cm", 10.0) if size0 < 5000 else ("mm", 1.0)
        how = "추정: 파일에 단위가 없음, 확인 필요"
    else:
        (name, to_mm), how = ("m", 1000.0) if 0 < size0 < 1 else ("mm", 1.0), "추정: 파일에 단위가 없음, 확인 필요"
    for g in loops + opens:
        g["pts"] = [(x * to_mm, y * to_mm) for x, y in g["pts"]]
        if g.get("circle"):
            cx, cy, r = g["circle"]
            g["circle"] = (cx * to_mm, cy * to_mm, r * to_mm)
    uniq = {}
    for g in loops:
        g["area"] = abs(_넓이(g["pts"]))
        g["box"] = _상자(g["pts"])
        uniq.setdefault((g["layer"], round(g["area"], 3), tuple(round(v, 3) for v in g["box"])), g)
    loops = sorted(uniq.values(), key=lambda g: -g["area"])
    every = [p for g in loops + opens for p in g["pts"]]
    box = _상자(every) if every else (0, 0, 0, 0)
    size = (box[2] - box[0], box[3] - box[1])
    building = walls_named or (hint and max(size) >= 2000)
    return {"unit": name, "to_mm": to_mm, "how": how, "loops": loops, "opens": opens, "texts": raw["texts"],
            "kinds": raw["kinds"], "count": raw["count"], "skipped": raw["skipped"], "box": box, "size": size,
            "building": building, "hint_walls": walls_named}


def _부모(loops):
    """각 닫힌 도형을 감싸는 가장 작은 닫힌 도형 번호(없으면 None). loops는 큰 순."""
    parent = []
    for i, g in enumerate(loops):
        pt = g["circle"][:2] if g.get("circle") else g["pts"][0]
        x0, y0, x1, y1 = g["box"]
        found = None
        for j in range(i - 1, -1, -1):
            h = loops[j]
            a0, b0, a1, b1 = h["box"]
            if h["area"] > g["area"] and a0 <= x0 and b0 <= y0 and a1 >= x1 and b1 >= y1 and _안(pt, h["pts"]):
                found = j
                break
        parent.append(found)
    return parent


def _선분(groups, closed=False):
    out = []
    for g in groups:
        pts = g["pts"] + (g["pts"][:1] if closed else [])
        out += [(a, b) for a, b in zip(pts, pts[1:]) if math.dist(a, b) > 1e-6]
    return out


def _겹선(segs):
    """평행하고 가까운(PAIR 간격) 두 선 = 겹선 벽. [(i, j, 부호있는 간격)]. 선분은 각도 순으로 훑는다."""
    info = []
    for k, (a, b) in enumerate(segs):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        ang = math.atan2(uy, ux) % math.pi
        info.append((ang - math.pi if ang > math.pi - 1e-3 else ang, k, ux, uy, length))
    info.sort()
    cand, best = [], defaultdict(lambda: math.inf)
    for p, (ang, i, ux, uy, li) in enumerate(info):
        a = segs[i][0]
        for ang2, j, _, _, lj in info[p + 1:]:
            if ang2 - ang > 0.02:
                break
            c, e = segs[j]
            d = -uy * (c[0] - a[0]) + ux * (c[1] - a[1])
            if not PAIR[0] <= abs(d) <= PAIR[1]:
                continue
            t1 = ux * (c[0] - a[0]) + uy * (c[1] - a[1])
            t2 = ux * (e[0] - a[0]) + uy * (e[1] - a[1])
            over = min(li, max(t1, t2)) - max(0, min(t1, t2))
            if over >= 0.5 * min(li, lj) and over > abs(d):
                cand.append((i, j, d, min(0, t1, t2), max(li, t1, t2)))
                best[i], best[j] = min(best[i], abs(d)), min(best[j], abs(d))
    return [c for c in cand if abs(c[2]) <= 1.1 * best[c[0]] and abs(c[2]) <= 1.1 * best[c[1]]]


def _벽레이어(G):
    """(레이어 이름, 이유) 목록. 이름에 벽·WALL이 들어가거나 겹선이 여럿 있는 레이어."""
    out = [(k, "이름") for k in G["kinds"] if WALL_NAME.search(k)]
    named = {k for k, _ in out}
    rings = defaultdict(int)
    loops = [g for g in G["loops"] if g["layer"] not in named and not g.get("circle")]
    for g, p in zip(loops, _부모(loops)):
        if p is not None and loops[p]["layer"] == g["layer"]:
            h = loops[p]
            if 2 * (h["area"] - g["area"]) / (_둘레(h["pts"]) + _둘레(g["pts"])) <= WALL_MAX:
                rings[g["layer"]] += 1
    out += [(k, f"닫힌 겹선 벽 {n}개") for k, n in rings.items()]
    named |= set(rings)
    by = defaultdict(list)
    for o in G["opens"]:
        if o["layer"] not in named:
            by[o["layer"]].append(o)
    for layer, items in by.items():
        segs = _선분(items)
        if 4 <= len(segs) <= MAX_SEG and len(_겹선(segs)) >= 2:
            out.append((layer, f"평행한 겹선 {len(_겹선(segs))}쌍"))
    return out


def _고른레이어(G, 레이어):
    names = [s.strip().lower() for s in re.split(r"[,，]", str(레이어 or "")) if s.strip()]
    if not names:
        return None
    chosen = {k for k in G["kinds"] if any(n in k.lower() for n in names)}
    if not chosen:
        raise 도면오류(f"'{레이어}' 레이어를 찾지 못했습니다. 있는 레이어: " + ", ".join(sorted(G["kinds"])[:15]))
    return chosen


def _곡선(G):
    return any(c[k] for c in G["kinds"].values() for k in ("호", "원", "타원", "곡선")) or G["how"].startswith("SVG")


def _축척고르기(size):
    return next((s for s in SCALES if max(size) / s <= PLATE), SCALES[-1])


# ---------------------------------------------------------------- 계획(파이썬만, 3D 전)
def _판계획(G, 축척=1):
    """돌출: 가장 큰 바깥 윤곽 + 그 안의 구멍. 좌표는 모형 mm, 왼쪽 아래가 (0, 0)."""
    loops = G["loops"]
    if not loops:
        raise 도면오류("닫힌 윤곽이 없습니다. 선 끝이 서로 맞닿아 한 바퀴 닫혀야 판으로 세울 수 있습니다. 건물 평면이면 '벽'을 붙여 주세요.")
    if len(loops) > MAX_SEG:
        raise 도면오류(f"닫힌 도형이 너무 많습니다({len(loops):,}개). 필요한 부분만 남긴 DXF로 다시 저장해 주세요.")
    parent = _부모(loops)
    depth = []
    for p in parent:
        depth.append(0 if p is None else depth[p] + 1)
    outers = [i for i, d in enumerate(depth) if d % 2 == 0]
    main = outers[0]
    holes = [j for j, p in enumerate(parent) if p == main]
    x0, y0 = loops[main]["box"][:2]
    s = float(축척)

    def move(g):
        if g.get("circle"):
            cx, cy, r = g["circle"]
            return ("원", (cx - x0) / s, (cy - y0) / s, r / s)
        return [((x - x0) / s, (y - y0) / s) for x, y in g["pts"]]
    notes = []
    if len(outers) > 1:
        notes.append(f"떨어진 모양 {len(outers) - 1}개는 빼고 가장 큰 윤곽만 세웠습니다(조각수 1개 규칙). 따로 필요하면 말해 주세요.")
    if G["opens"]:
        notes.append(f"닫히지 않은 선 {len(G['opens'])}개는 판에 넣지 않았습니다.")
    return {"outer": move(loops[main]), "holes": [move(loops[j]) for j in holes], "notes": notes,
            "area": (loops[main]["area"] - sum(loops[j]["area"] for j in holes)) / s ** 2,
            "size": ((loops[main]["box"][2] - x0) / s, (loops[main]["box"][3] - y0) / s),
            "circles": sum(1 for j in holes if loops[j].get("circle"))}


def _T자르기(runs, tol):
    """다른 선의 끝이 닿는 곳(T자 만남)에서 선을 끊는다. 그래야 갈림길로 알아본다."""
    from bisect import bisect_left, bisect_right
    ends = sorted({p for r in runs for p in (r[0], r[-1])})
    xs = [p[0] for p in ends]
    out = []
    for r in runs:
        cur = [r[0]]
        for a, b in zip(r, r[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            cuts = []
            for p in ends[bisect_left(xs, min(a[0], b[0]) - tol):bisect_right(xs, max(a[0], b[0]) + tol)]:
                t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2
                if 0 < t < 1 and abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / math.sqrt(length2) < tol \
                        and math.dist(p, a) > tol and math.dist(p, b) > tol:
                    cuts.append((t, p))
            for _, p in sorted(cuts):
                out.append(cur + [p])
                cur = [p]
            if b in ends and b != r[-1]:
                out.append(cur + [b])
                cur = [b]
            else:
                cur.append(b)
        out.append(cur)
    return out


def _사슬(runs, tol):
    """끝이 맞닿은 선 여러 개를 한 줄로 잇는다(갈림길에서는 끊음). [(점들, 닫힘)]"""
    def key(p):
        return round(p[0] / tol), round(p[1] / tol)
    ends = defaultdict(list)
    for i, r in enumerate(runs):
        ends[key(r[0])].append(i)
        ends[key(r[-1])].append(i)
    used, out = set(), []
    for i, r in enumerate(runs):
        if i in used:
            continue
        used.add(i)
        pts = list(r)
        for flip in (False, True):
            while True:
                node = key(pts[-1])
                nxt = [j for j in ends[node] if j not in used]
                if len(ends[node]) != 2 or not nxt:
                    break
                j = nxt[0]
                used.add(j)
                pts += (runs[j] if key(runs[j][0]) == node else runs[j][::-1])[1:]
            if not flip:
                pts.reverse()
        closed = len(pts) > 3 and key(pts[0]) == key(pts[-1])
        out.append((pts[:-1] if closed else pts, closed))
    return out


def _띠(a, b, half, ext):
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    a, b = (a[0] - ux * ext, a[1] - uy * ext), (b[0] + ux * ext, b[1] + uy * ext)
    return [(a[0] - uy * half, a[1] + ux * half), (b[0] - uy * half, b[1] + ux * half),
            (b[0] + uy * half, b[1] - ux * half), (a[0] + uy * half, a[1] - ux * half)]


def _벽계획(G, 벽두께=200, 축척=100, 레이어=""):
    """벽 세우기: 선 하나 벽 → 벽두께 띠, 겹선·닫힌 벽 → 그 사이를 채움. 좌표는 모형 mm."""
    s, thin = float(축척), MIN_WALL * float(축척)  # thin: 모형에서 1.2mm가 되는 실제 두께
    chosen = _고른레이어(G, 레이어)
    pick = (lambda g: True) if chosen is None else (lambda g: g["layer"] in chosen)
    loops = [g for g in G["loops"] if pick(g)]
    opens = [g for g in G["opens"] if pick(g)]
    total = len(_선분(opens)) + sum(len(g["pts"]) for g in loops)
    if total > MAX_SEG:
        raise 도면오류(f"벽 선이 너무 많습니다({total:,}개, 한도 {MAX_SEG:,}). 벽 레이어만 남긴 DXF로 저장하거나 '레이어 벽'처럼 골라 주세요.")
    regions, center, notes, bumped = [], [], [], False
    parent, used = _부모(loops), set()
    for i, g in enumerate(loops):
        if i in used:
            continue
        kids = [j for j, p in enumerate(parent) if p == i]
        if kids:
            ring = g["area"] - sum(loops[j]["area"] for j in kids)
            t = 2 * ring / (_둘레(g["pts"]) + sum(_둘레(loops[j]["pts"]) for j in kids))
            if t <= WALL_MAX:
                regions.append((g["pts"], [loops[j]["pts"] for j in kids], t))
                used.update(kids)
                continue
        t = 2 * g["area"] / _둘레(g["pts"])
        if t <= WALL_MAX:
            regions.append((g["pts"], [], t))
        else:
            center.append(g["pts"])
    segs, owner = [], []
    for k, g in enumerate(opens):
        more = _선분([g])
        segs += more
        owner += [k] * len(more)
    pairs = _겹선(segs) if segs else []
    polys, paired = [], set()
    for i, j, d, s0, s1 in pairs:
        paired.update((i, j))
        (a, b) = segs[i]
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        mid, half = d / 2, max(abs(d), thin) / 2
        bumped |= abs(d) < thin
        polys.append([(a[0] + ux * t - uy * n, a[1] + uy * t + ux * n) for t, n in
                      ((s0, mid - half), (s1, mid - half), (s1, mid + half), (s0, mid + half))])
    half = max(벽두께, thin) / 2
    if 벽두께 < thin:
        notes.append(f"벽두께 {벽두께:g}mm는 1:{s:g} 모형에서 {벽두께 / s:.2f}mm → {MIN_WALL}mm로 보강했습니다(출력에 필요한 최소 두께).")
    runs, last = [], None
    for k, (a, b) in enumerate(segs):
        if k in paired or (pairs and math.dist(a, b) <= 1.5 * PAIR[1]):
            last = None
            continue
        if last == owner[k] and runs and runs[-1][-1] == a:
            runs[-1].append(b)
        else:
            runs.append([a, b])
        last = owner[k]
    tol = max(G["size"]) * 1e-6 + 1e-9
    chains = _사슬(_T자르기(runs, tol), tol) + [(pts, True) for pts in center]
    holes_thin = sum(1 for *_, t in regions if t < thin)
    if bumped or holes_thin:
        notes.append(f"도면에 그린 벽 중 1:{s:g} 모형에서 {MIN_WALL}mm보다 얇은 곳을 {MIN_WALL}mm로 넓혔습니다.")
    every = [p for poly in polys for p in poly] + [p for r in regions for p in r[0]]
    for pts, _ in chains:
        x_0, y_0, x_1, y_1 = _상자(pts)
        every += [(x_0 - half, y_0 - half), (x_1 + half, y_1 + half)]
    if not every:
        raise 도면오류("벽으로 쓸 선을 찾지 못했습니다. 있는 레이어: " + ", ".join(sorted(G["kinds"])[:15]))
    x0, y0, x1, y1 = _상자(every)

    def move(pts):
        return [((x - x0) / s, (y - y0) / s) for x, y in pts]
    notes.insert(0, f"벽: 선 하나로 그린 벽 {len(chains)}줄, 겹선 벽 {len(pairs)}쌍, 닫힌 벽 {len(regions)}개.")
    return {"polys": [move(p) for p in polys], "chains": [(move(p), c) for p, c in chains], "half": half / s,
            "regions": [(move(o), [move(h) for h in hs], max(0.0, (thin - t) / s / 2)) for o, hs, t in regions],
            "size": ((x1 - x0) / s, (y1 - y0) / s), "notes": notes, "singles": len(chains),
            "pairs": len(pairs), "closed": len(regions), "layers": sorted(chosen) if chosen else ["(모든 레이어)"]}


# ---------------------------------------------------------------- model.py에서 쓰는 것
def _선(pts):
    from build123d import Pos, Vector, Wire
    if isinstance(pts, tuple) and pts[0] == "원":
        return Pos(pts[1], pts[2]) * Wire.make_circle(pts[3])
    return Wire.make_polygon([Vector(x, y, 0) for x, y in pts], close=True)


def _줄면(pts, closed, half):
    """선 하나로 그린 벽 한 줄 → 벽두께만큼 부풀린 면(모서리는 각지게). 안 되면 선분마다 띠."""
    from build123d import Face, Kind, Side, Vector, Wire
    try:
        wire = Wire.make_polygon([Vector(x, y, 0) for x, y in pts], close=closed)
        if not closed:
            face = Face(wire.offset_2d(half, kind=Kind.INTERSECTION, side=Side.BOTH))
        else:
            a, b = (Face(wire.offset_2d(d, kind=Kind.INTERSECTION)) for d in (half, -half))
            big, small = (a, b) if a.area > b.area else (b, a)
            face = Face(big.outer_wire(), [small.outer_wire()])
        if face.is_valid and face.area > 0:
            return [face]
        raise ValueError
    except Exception:
        ring = pts + pts[:1] if closed else pts
        return [Face(_선(_띠(p, q, half, half))) for p, q in zip(ring, ring[1:]) if math.dist(p, q) > 1e-9]


def _알림(notes):
    from 도우미 import _알려
    for n in notes:
        _알려(n)


def 도면돌출(파일, 두께=3, 단위="", 축척=1):
    """DXF·SVG의 가장 큰 닫힌 윤곽을 두께만큼 세운 판. 안쪽 닫힌 도형·원은 구멍. 축척 1 = 실제 크기."""
    from build123d import Face, Solid
    try:
        plan = _판계획(_읽기(_원본(파일), 단위), 축척)
    except 도면오류 as error:
        sys.exit(str(error))
    if 두께 < MIN_WALL:
        plan["notes"].append(f"두께 {두께:g}mm → {MIN_WALL}mm로 보강했습니다(출력에 필요한 최소 두께).")
        두께 = MIN_WALL
    _알림(plan["notes"])
    face = Face(_선(plan["outer"]), [_선(h) for h in plan["holes"]])
    return Solid.extrude(face, (0, 0, 두께))


def 도면벽(파일, 벽두께=200, 벽높이=2400, 바닥두께=150, 축척=100, 단위="", 레이어=""):
    """평면도의 벽 선을 세운 축척 모형(값은 실제 mm). 바닥판 위에 벽을 한 번에 합친다."""
    from build123d import Face, Solid, extrude, offset
    from 도우미 import 모형치수
    try:
        plan = _벽계획(_읽기(_원본(파일), 단위), 벽두께, 축척, 레이어)
    except 도면오류 as error:
        sys.exit(str(error))
    _알림(plan["notes"])
    floor = 모형치수(바닥두께, 축척)
    top = floor + 벽높이 / 축척
    solids = [Solid.extrude(Face(_선(p)), (0, 0, top)) for p in plan["polys"]]
    for pts, closed in plan["chains"]:
        solids += [Solid.extrude(f, (0, 0, top)) for f in _줄면(pts, closed, plan["half"])]
    for outer, holes, grow in plan["regions"]:
        face = Face(_선(outer), [_선(h) for h in holes])
        solids.append(extrude(offset(face, grow), top) if grow > 0 else Solid.extrude(face, (0, 0, top)))
    w, h = plan["size"]
    slab = Solid.make_box(w, h, floor)
    return slab.fuse(*solids).clean() if solids else slab


# ---------------------------------------------------------------- 명령
def cmd_read(file="", unit="", *_):
    """도면 깊게 읽기: 단위·크기·레이어별 선 종류·닫힌 도형·구멍·글자·도면 종류·벽 레이어."""
    if not file:
        return print("쓰는 법: read 도면.dxf [mm|cm|m|인치|피트]")
    path = _파일(file)
    if _안내(path):
        return print(_안내(path))
    try:
        G = _읽기(path, unit)
    except 도면오류 as error:
        return print(error)
    building, (w, h) = G["building"], G["size"]
    lines = [NOTICE] if building else []
    lines += [f"파일: {path.name} (도형 {G['count']:,}개)", f"단위: {G['unit']} ({G['how']})"]
    if not G["loops"] and not G["opens"]:
        return print("\n".join(lines + ["선이나 도형이 없습니다. 빈 도면이거나 우리가 읽지 못하는 종류만 들어 있습니다."]))
    lines.append(f"전체 크기: {_수(w)} × {_수(h)} mm ({w / 1000:.2f} × {h / 1000:.2f} m)")
    if max(w, h) > 1_000_000 or max(w, h) < 1:
        lines.append(f"※ 크기가 이상해 보입니다. 단위가 틀렸을 수 있으니 'read 파일 mm'처럼 단위를 붙여 다시 보세요.")
    walls = _벽레이어(G)
    why = dict(walls)
    lines.append("레이어별:")
    for k, c in sorted(G["kinds"].items(), key=lambda kv: -sum(kv[1].values()))[:12]:
        mark = f"  ← 벽 같음({why[k]})" if k in why else ""
        lines.append(f"  {k}: " + ", ".join(f"{n} {v}" for n, v in c.most_common()) + mark)
    if len(G["kinds"]) > 12:
        lines.append(f"  … 외 {len(G['kinds']) - 12}개 레이어")
    x0, y0 = G["box"][:2]
    loops = G["loops"]
    if loops:
        lines.append(f"닫힌 도형 {len(loops)}개(큰 순):")
        for g in loops[:8]:
            bx = g["box"]
            what = f"원 지름 {_수(g['circle'][2] * 2)}" if g.get("circle") else f"{_수(bx[2] - bx[0])} × {_수(bx[3] - bx[1])} mm"
            lines.append(f"  {what}, 넓이 {_면적글(g['area'])} ({g['layer']})")
        parent = _부모(loops)
        holes = sorted((g for g, p in zip(loops, parent) if g.get("circle") and p is not None),
                       key=lambda g: (round(g["circle"][0], 3), round(g["circle"][1], 3)))
        if holes:
            lines.append(f"구멍(원) {len(holes)}개, 왼쪽 아래 기준 (가로, 세로) mm:")
            lines.append("  " + ", ".join(f"지름 {_수(2 * g['circle'][2])} @ ({_수(g['circle'][0] - x0)}, {_수(g['circle'][1] - y0)})" for g in holes[:12])
                         + (f" 외 {len(holes) - 12}개" if len(holes) > 12 else ""))
        if _곡선(G):
            lines.append("(곡선은 짧은 직선으로 나눠 계산한 어림값)")
    if G["opens"]:
        lines.append(f"닫히지 않은 선 {len(G['opens']):,}개")
    texts = list(dict.fromkeys(t.strip()[:30] for t in G["texts"] if t and t.strip()))
    if texts:
        lines.append(f"글자·치수 {len(texts)}개(도면 단위 그대로): " + ", ".join(texts[:15]) + (" …" if len(texts) > 15 else ""))
    if G["skipped"]:
        lines.append(f"읽지 못한 도형 {G['skipped']}개는 건너뛰었습니다.")
    quote = f'"{file}"' if " " in str(file) else str(file)
    if building:
        lines.append("도면 종류(추정): 건물 평면처럼 벽 선 위주")
        lines.append("벽 레이어(추정): " + (", ".join(f"{k}({r})" for k, r in walls) if walls else "못 찾음 → 열린 선을 모두 벽으로 봅니다"))
        sc = _축척고르기(G["size"])
        lines.append(f"1:{sc} 모형이면 {_수(w / sc)} × {_수(h / sc)} mm (출력판 {PLATE}mm)")
        lines.append(f"다음: python kcad.py to3d 이름 {quote} 벽 축척 {sc}  (벽두께·높이를 말하지 않으면 가정값을 씁니다)")
    else:
        lines.append("도면 종류(추정): 부품 단면처럼 닫힌 도형 위주")
        lines.append(f"다음: python kcad.py to3d 이름 {quote} 두께 3  (가장 큰 윤곽을 판으로, 안쪽 도형은 구멍)")
    lines.append(f"※ 참고용 어림입니다. 치수는 도면 단위({G['unit']}, {G['how']}) 기준이니 실제와 맞는지 확인하세요.")
    if building:
        lines.append(ARCHITECT)
    print("\n".join(lines))


KEYS = {"두께": "두께", "높이": "벽높이", "벽높이": "벽높이", "벽두께": "벽두께", "바닥두께": "바닥두께",
        "축척": "축척", "단위": "단위", "레이어": "레이어"}
USAGE = "쓰는 법: to3d 이름 도면.dxf [돌출|벽] [두께 3] [높이 2400] [벽두께 200] [축척 100] [단위 mm] [레이어 벽]"


def _값(key, v):
    if key in ("단위", "레이어"):
        return str(v).strip()
    text = str(v).strip()
    found = re.search(r"\d+(?:\.\d+)?", text.split(":", 1)[1] if key == "축척" and ":" in text else text.replace(",", ""))
    if not found or float(found.group()) <= 0:
        raise 도면오류(f"{key} 값을 읽지 못했습니다: {v}")
    return float(found.group())


def cmd_to3d(name="", file="", *opts):
    """도면 → 3D. 닫힌 윤곽은 판으로 세우고(돌출), 건물 평면은 벽을 세운다(벽). 원본 도면은 고치지 않는다."""
    if not name or not file:
        return print(USAGE)
    import kcad
    path = _파일(file)
    if _안내(path):
        return print(_안내(path))
    mode, got, toks, i = "", {}, [str(t) for t in opts], 0
    try:
        while i < len(toks):
            k, eq, v = toks[i].strip().partition("=")
            if k in KEYS and not eq and i + 1 < len(toks):
                v, i = toks[i + 1], i + 1
            if k in KEYS and v:
                got[KEYS[k]] = _값(k, v)
            elif k in ("돌출", "판", "부품"):
                mode = "돌출"
            elif k in ("벽", "벽세우기", "건물", "평면"):
                mode = "벽"
            else:
                return print(f"모르는 말입니다: {toks[i]}\n{USAGE}")
            i += 1
        G = _읽기(path, got.get("단위", ""))
        mode = mode or ("벽" if G["building"] else "돌출")
        assume, extra, s = [], [], got.get("축척")
        if mode == "돌출":
            big = max(G["size"])
            if not s and big > 1000:
                s = _축척고르기(G["size"])
                assume.append(f"축척 1:{s:g}(실제 {_수(big / 1000)}m라 출력판 {PLATE}mm에 들어가게 고름)")
            s = s or 1
            plan = _판계획(G, s)
            if max(plan["size"]) > PLATE:
                extra.append(f"출력판({PLATE}mm)보다 큽니다. 업체 출력기 크기를 확인하거나 나누어 뽑거나 '축척 2'처럼 줄여 주세요.")
            if "두께" not in got:
                assume.append("두께 3mm")
        else:
            layer = got.get("레이어", "")
            if not layer:
                layer = ",".join(k for k, _ in _벽레이어(G))
            if not s:
                s = _축척고르기(G["size"])
                assume.append(f"축척 1:{s:g}(출력판 {PLATE}mm에 들어가게 고름)")
            for key, v in (("벽두께", 200), ("벽높이", 2400), ("바닥두께", 150)):
                if key not in got:
                    assume.append(f"{key} {v}mm")
            plan = _벽계획(G, got.get("벽두께", 200), s, layer)
    except 도면오류 as error:
        return print(error)
    target = kcad.PROJECTS / kcad.safe(name)
    if target.exists():
        return print(f"이미 있는 작업입니다: {name}. 다른 이름을 붙여 주세요.")
    ext = path.suffix.lower()
    if mode == "돌출":
        params = (f'    "두께": {got.get("두께", 3.0)!r},  # 출력 두께 mm' + ("" if "두께" in got else " (가정)") + "\n"
                  f'    "단위": "{G["unit"]}",  # 도면 단위 ({G["how"]})\n'
                  f'    "축척": {s:g},  # 1이면 실제 크기, 2면 절반 크기\n')
        call = '도면돌출(SOURCE, PARAMS["두께"], PARAMS["단위"], PARAMS["축척"])'
        head, helper = "닫힌 윤곽을 판으로 세움(안쪽 도형은 구멍)", "도면돌출"
    else:
        mark = lambda k: "" if k in got else " (가정)"
        params = (f'    "벽두께": {got.get("벽두께", 200)!r},  # 실제 mm, 선 하나로 그린 벽에만 씀{mark("벽두께")}\n'
                  f'    "벽높이": {got.get("벽높이", 2400)!r},  # 실제 mm{mark("벽높이")}\n'
                  f'    "바닥두께": {got.get("바닥두께", 150)!r},  # 실제 mm{mark("바닥두께")}\n'
                  f'    "축척": {s:g},  # 1:{s:g} 모형{mark("축척")}\n'
                  f'    "단위": "{G["unit"]}",  # 도면 단위 ({G["how"]})\n'
                  f'    "레이어": "{layer}",  # 벽으로 볼 레이어(쉼표로 여러 개). 비우면 모든 열린 선\n')
        call = ('도면벽(SOURCE, 벽두께=PARAMS["벽두께"], 벽높이=PARAMS["벽높이"], 바닥두께=PARAMS["바닥두께"],\n'
                '               축척=PARAMS["축척"], 단위=PARAMS["단위"], 레이어=PARAMS["레이어"])')
        head, helper = "평면도의 벽을 세운 축척 모형(참고용)", "도면벽"
    model = (f'"""도면 → 3D: {head}. 원본 도면: 원본{ext}\n\nPARAMS를 고치고 build 하면 원본 도면을 다시 읽어 만든다.\n"""\n'
             f"from pathlib import Path\n\nfrom 명령_도면 import {helper}\n\n"
             f'SOURCE = Path(__file__).resolve().parent / "원본{ext}"\n\nPARAMS = {{\n{params}}}\n\n\n'
             f"def build():\n    return {call}\n")
    target.mkdir(parents=True)
    shutil.copy(path, target / f"원본{ext}")
    (target / "model.py").write_text(model, encoding="utf-8", newline="\n")
    kcad.note(target, f"도면에서 만듦: {path.name} ({mode})")
    out = [NOTICE] if mode == "벽" else []
    out.append(f"도면 → 3D ({'벽 세우기' if mode == '벽' else '돌출'}): 원본은 그대로 두고 projects/{target.name}/원본{ext}로 복사했습니다.")
    out.append(f"단위: {G['unit']} ({G['how']})")
    if mode == "돌출":
        out.append(f"윤곽 {_수(plan['size'][0])} × {_수(plan['size'][1])} mm, 구멍 {len(plan['holes'])}개(그중 원 {plan['circles']}개)")
    else:
        out.append(f"쓴 레이어: {', '.join(plan['layers'])} / 모형 바닥 {_수(plan['size'][0])} × {_수(plan['size'][1])} mm")
    if assume:
        out.append("이렇게 가정했습니다(말하지 않아서): " + ", ".join(assume) + ". 바꾸려면 model.py의 PARAMS를 고치고 build.")
    out += extra
    print("\n".join(out))
    try:
        kcad.cmd_build(target.name)
    except SystemExit as error:
        print(f"3D로 만들지 못했습니다: {error}\n작업 폴더 projects/{target.name}는 남겨 두었습니다. 값을 바꿔 build 하거나 지워 주세요.")
    end = ["※ 참고용입니다. 치수는 도면 단위를 mm로 바꿔 만든 것이니 실제와 맞는지 확인하세요."]
    if mode == "벽":
        end.append("아직 못 만드는 것: 문·창 구멍, 여러 층, 계단·가구·글자." + (" 곡선 벽은 짧은 직선으로 나눴습니다." if _곡선(G) else ""))
        end.append(ARCHITECT)
    else:
        end.append("아직 못 만드는 것: 깊이가 다른 단(층), 모따기·나사산, 열린 선. 판 하나(두께 일정)로만 세웁니다.")
    print("\n".join(end))
