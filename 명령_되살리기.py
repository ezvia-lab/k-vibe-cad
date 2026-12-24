"""tocode — 남이 만든 STEP 파일을 치수(PARAMS)를 바꿀 수 있는 설계(model.py)로 되살린다.

방법(2.5D): 한 방향(Z·Y·X)으로 세워 놓고 높이마다 단면을 떠서 '윤곽 + 두께'로 다시 만든다.
옆에서 뚫은 구멍, 접시머리 자리(원뿔), 윗·아랫면 둥글림/모따기는 잠깐 없앤 뒤 다시 더한다.
만든 설계가 원본과 부피·크기까지 같을 때만 저장한다.
"""
import math
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

from build123d import *

import kcad

오차 = 1e-4  # mm, 같은 자리로 보는 범위
최대면 = 400
최대부품 = 6
축들 = ("Z", "Y", "X")
세우기 = {"Z": None, "Y": (90, 0, 0), "X": (0, -90, 0)}  # 그 축이 위(Z)가 되게
되돌리기 = {"Z": None, "Y": (-90, 0, 0), "X": (0, 90, 0)}
눕히기 = {"X": "Rot(0, 90, 0) * ", "Y": "Rot(-90, 0, 0) * ", "Z": ""}  # Z 방향 원통·원뿔을 그 축으로

윤곽면_코드 = '''def 윤곽면(점들):
    """(x, y)는 다음 점까지 곧은 선, (x, y, 중간x, 중간y)는 중간점을 지나는 호."""
    선들 = []
    for i, 점 in enumerate(점들):
        다음 = 점들[(i + 1) % len(점들)]
        if len(점) == 2:
            선들.append(Line(점, 다음[:2]))
        else:
            선들.append(ThreePointArc(점[:2], 점[2:], 다음[:2]))
    return make_face(선들)
'''

모서리_코드 = '''def 모서리고르기(몸, 위, 아래, 겉만):
    """맨 위·맨 아래 평평한 면의 모서리를 고른다(겉만=True면 바깥 둘레만)."""
    상자 = 몸.bounding_box()
    높이들 = ([상자.max.Z] if 위 else []) + ([상자.min.Z] if 아래 else [])
    고름 = []
    for 면 in 몸.faces():
        b = 면.bounding_box()
        if b.max.Z - b.min.Z < 1e-4 and any(abs(b.min.Z - h) < 1e-4 for h in 높이들):
            고름 += list(면.outer_wire().edges() if 겉만 else 면.edges())
    return 고름
'''


class 안됨(Exception):
    """되살릴 수 없는 까닭(한국어)."""


def _수(v):
    v = round(float(v), 4)
    return int(v) if v == int(v) else v


def _점수(v):
    """점 목록 좌표는 더 자세히(어긋나면 겹침 계산이 틀어진다)."""
    v = round(float(v), 8)
    return int(v) if v == int(v) else v


def _글(v):
    return repr(_수(v))


def _같다(a, b, 허용=오차):
    return abs(a - b) <= 허용


def _부피(모양):
    if 모양 is None:
        return 0.0
    if isinstance(모양, (list, tuple)):
        return sum(_부피(s) for s in 모양)
    return sum(s.volume for s in 모양.solids())


def _다름(a, b):
    """서로 겹치지 않는 부분의 부피 / a의 부피."""
    return (_부피(a - b) + _부피(b - a)) / _부피(a)


def _같은모양(원본, 새것):
    if 새것 is None or len(새것.solids()) != 1:
        return False
    유효 = 새것.is_valid() if callable(새것.is_valid) else 새것.is_valid
    if not 유효 or abs(_부피(새것) - _부피(원본)) > _부피(원본) * 1e-4:
        return False
    a, b = 원본.bounding_box(), 새것.bounding_box()
    if any(abs(getattr(p, k) - getattr(q, k)) > 2e-3 for p, q in ((a.min, b.min), (a.max, b.max)) for k in "XYZ"):
        return False
    return _다름(원본, 새것) < 1e-4


# ---------------------------------------------------------------- 면 살피기
def _곡면(face):
    from nanocct.BRepAdaptor import BRepAdaptor_Surface
    return BRepAdaptor_Surface(face.wrapped)


def _종류(face):
    return str(face.geom_type).split(".")[-1].upper()


def _축이름(방향):
    for k in "XYZ":
        if abs(abs(getattr(방향, k)) - 1) <= 1e-6:
            return k
    return None


def _안쪽(face, axis):
    """원통·원뿔 면이 구멍 쪽(축을 바라봄)인가."""
    p = face.position_at(0.5, 0.5)
    n = face.normal_at(p)
    d, o = axis.direction, axis.position
    바깥 = (p - o) - d * (p - o).dot(d)
    return 바깥.dot(n) < 0


def _2차원면(face):
    """Z로 세웠을 때 2.5D에 맞는 면이면 None, 아니면 까닭."""
    종류 = _종류(face)
    if 종류 == "PLANE":
        nz = abs(face.normal_at(face.center()).Z)
        return None if nz > 1 - 1e-6 or nz < 1e-6 else "비스듬한 면(모따기·경사)"
    if 종류 == "CYLINDER":
        if _축이름(face.axis_of_rotation.direction) == "Z":
            return None
        return "눕거나 기운 둥근 면(둥근 모서리·기운 구멍)"
    return {"CONE": "원뿔 면(모따기·접시 자리)", "TORUS": "둥근 모서리(필렛)", "SPHERE": "공 모양 면"}.get(종류, "자유 곡면(새긴 글자·물결·곡선 면)")


def _막힌까닭(shape):
    return sorted({c for c in (_2차원면(f) for f in shape.faces()) if c})


# ---------------------------------------------------------------- 윤곽 읽기
def _토막들(wire):
    """닫힌 선을 차례대로 [(시작, 끝, 중간, 호 중심 또는 None, 반지름)]."""
    남은 = []
    for e in wire.edges():
        종류 = str(e.geom_type).split(".")[-1].upper()
        if 종류 not in ("LINE", "CIRCLE"):
            raise 안됨("타원·자유 곡선 윤곽")
        a, b, m = e @ 0, e @ 1, e @ 0.5
        c = e.arc_center if 종류 == "CIRCLE" else None
        남은.append([(a.X, a.Y), (b.X, b.Y), (m.X, m.Y), (c.X, c.Y) if c is not None else None,
                   e.radius if c is not None else 0.0])
    차례 = [남은.pop(0)]
    while 남은:
        끝 = 차례[-1][1]
        i = min(range(len(남은)), key=lambda k: min(math.dist(끝, 남은[k][0]), math.dist(끝, 남은[k][1])))
        s = 남은.pop(i)
        if math.dist(끝, s[1]) < math.dist(끝, s[0]):
            s[0], s[1] = s[1], s[0]
        if math.dist(끝, s[0]) > 1e-3:
            raise 안됨("끊어진 윤곽")
        차례.append(s)
    return 차례


def _방향(s):
    dx, dy = s[1][0] - s[0][0], s[1][1] - s[0][1]
    길이 = math.hypot(dx, dy)
    return dx / 길이, dy / 길이


def _합치기(토막):
    """한 줄로 이어진 선, 같은 원의 호를 하나로."""
    토막 = list(토막)
    바뀜 = True
    while 바뀜 and len(토막) > 2:
        바뀜 = False
        for i in range(len(토막)):
            a, b = 토막[i - 1], 토막[i]
            if a[3] is None and b[3] is None:
                u, v = _방향(a), _방향(b)
                if abs(u[0] * v[1] - u[1] * v[0]) < 1e-6 and u[0] * v[0] + u[1] * v[1] > 0:
                    토막[i - 1] = [a[0], b[1], None, None, 0.0]
                    del 토막[i]
                    바뀜 = True
                    break
    return 토막


def _윤곽(wire):
    """('원', x, y, 지름) / ('네모', x, y, 가로, 세로, 각도) / ('둥근네모', x, y, 가로, 세로, 각도, 반지름) / ('점', 점들)."""
    토막 = _토막들(wire)
    호 = [s for s in 토막 if s[3] is not None]
    if len(호) == len(토막) and all(math.dist(s[3], 호[0][3]) < 1e-3 and _같다(s[4], 호[0][4], 1e-3) for s in 호):
        return ("원", _수(호[0][3][0]), _수(호[0][3][1]), _수(호[0][4] * 2))
    토막 = _합치기(토막)
    선 = [s for s in 토막 if s[3] is None]
    네모인가 = len(선) == 4 and (len(토막) == 4 or (
        len(토막) == 8 and all((토막[i][3] is None) != (토막[i - 1][3] is None) for i in range(8))
        and all(_같다(s[4], 호[0][4], 1e-3) for s in 호)))
    if 네모인가:
        d = [_방향(s) for s in 선]
        if all(abs(d[i][0] * d[i - 1][0] + d[i][1] * d[i - 1][1]) < 1e-6 for i in range(4)):
            r = 호[0][4] if 호 else 0.0
            각 = math.degrees(math.atan2(d[0][1], d[0][0])) % 180
            긴 = [math.dist(s[0], s[1]) + 2 * r for s in 선]
            가로, 세로 = 긴[0], 긴[1]
            if 각 >= 135:
                각 -= 180
            elif 각 > 45:
                각, 가로, 세로 = 각 - 90, 세로, 가로
            cx = sum(s[0][0] + s[1][0] for s in 선) / 8
            cy = sum(s[0][1] + s[1][1] for s in 선) / 8
            if not 호:
                return ("네모", _수(cx), _수(cy), _수(가로), _수(세로), _수(각))
            # 모서리가 바깥으로 불룩한 진짜 둥근 네모인지 넓이로 확인
            넓이 = Face(wire).area
            if _같다(넓이, 가로 * 세로 - (4 - math.pi) * r * r, max(1e-3, 넓이 * 1e-6)):
                return ("둥근네모", _수(cx), _수(cy), _수(가로), _수(세로), _수(각), _수(r))
    점들 = []
    for s in 토막:
        시작 = (_점수(s[0][0]), _점수(s[0][1]))
        점들.append(시작 if s[3] is None else 시작 + (_점수(s[2][0]), _점수(s[2][1])))
    k = min(range(len(점들)), key=lambda i: 점들[i][:2])  # 어느 층에서 떠도 같은 모양이면 같은 목록
    return ("점", tuple(점들[k:] + 점들[:k]))


def _층(shape):
    """Z로 세운 모양 -> (높이 목록, [(윤곽, 깊이, 시작층, 끝층)])."""
    높이 = []
    for f in shape.faces():
        if _종류(f) == "PLANE" and abs(f.normal_at(f.center()).Z) > 0.5:
            높이.append(f.center().Z)
    높이.sort()
    z = []
    for h in 높이:
        if not z or h - z[-1] > 오차:
            z.append(h)
    if len(z) < 2:
        raise 안됨("위아래 평평한 면이 없음")
    if len(z) > 25:
        raise 안됨(f"높이 단계가 너무 많음({len(z) - 1}층)")
    상자 = shape.bounding_box()
    크기 = 4 * max(abs(v) for p in (상자.min, 상자.max) for v in (p.X, p.Y)) + 10
    칸 = []
    for k in range(len(z) - 1):
        중간 = (z[k] + z[k + 1]) / 2
        단면 = shape & (Pos(0, 0, 중간) * Rectangle(크기, 크기))
        면들 = 단면.faces() if 단면 is not None and hasattr(단면, "faces") else [f for s in (단면 or []) for f in s.faces()]
        선들 = [w for f in 면들 for w in [f.outer_wire()] + list(f.inner_wires())]
        채움 = [Face(w) for w in 선들]
        점 = [w.edges()[0] @ 0.37 for w in 선들]
        이번 = []
        for i, w in enumerate(선들):
            깊이 = sum(1 for j, g in enumerate(채움) if j != i and g.area > 채움[i].area
                     and g.is_inside(Vector(점[i].X, 점[i].Y, g.center().Z), 1e-5))
            이번.append((_윤곽(w), 깊이))
        칸.append(이번)
    모음 = []
    열림 = {}
    for k, 이번 in enumerate(칸):
        새 = {}
        for key in 이번:
            if key in 열림:
                i = 열림[key]
                모음[i][3] = k + 1
            else:
                i = len(모음)
                모음.append([key[0], key[1], k, k + 1])
            새[key] = i
        열림 = 새
    return z, 모음


# ---------------------------------------------------------------- 덧붙은 것 떼어 내기
def _옆구멍(shape, 세움):
    """세움 축이 아닌 축으로 뚫린 온전한 원통 구멍 -> [(축, a, b, r, lo, hi)]. a, b는 나머지 두 좌표(XYZ 차례)."""
    묶음 = {}
    for f in shape.faces():
        if _종류(f) != "CYLINDER":
            continue
        ax = f.axis_of_rotation
        k = _축이름(ax.direction)
        if k is None or k == 세움 or not _안쪽(f, ax):
            continue
        a, b = [c for c in "XYZ" if c != k]
        box = f.bounding_box()
        key = (k, _수(getattr(ax.position, a)), _수(getattr(ax.position, b)), _수(f.radius))
        묶음.setdefault(key, []).append((getattr(box.min, k), getattr(box.max, k), f.area))
    나온 = []
    for (k, a, b, r), 조각 in 묶음.items():
        조각.sort()
        줄 = []
        for lo, hi, area in 조각:
            if 줄 and lo <= 줄[-1][1] + 1e-3:
                줄[-1] = [줄[-1][0], max(줄[-1][1], hi), 줄[-1][2] + area]
            else:
                줄.append([lo, hi, area])
        for lo, hi, area in 줄:
            if area >= 2 * math.pi * r * (hi - lo) * 0.999:
                나온.append((k, a, b, r, lo, hi))
    return 나온


def _원뿔(shape):
    """구멍 입구의 원뿔(접시머리 자리·모따기·드릴 끝) -> [(축, a, b, 아래r, 위r, lo, hi)]."""
    나온 = {}
    for f in shape.faces():
        if _종류(f) != "CONE":
            continue
        ax = f.axis_of_rotation
        k = _축이름(ax.direction)
        if k is None or not _안쪽(f, ax):
            continue
        a, b = [c for c in "XYZ" if c != k]
        원 = sorted({(_수(getattr(e.arc_center, k)), _수(e.radius)) for e in f.edges()
                    if str(e.geom_type).upper().endswith("CIRCLE")})
        if len(원) == 1:  # 뾰족한 끝
            꼭 = _곡면(f).Cone().Apex()
            원 = sorted(원 + [(_수(getattr(Vector(꼭.X(), 꼭.Y(), 꼭.Z()), k)), 0.0)])
        if len(원) != 2:
            continue
        (lo, r0), (hi, r1) = 원
        나온[(k, _수(getattr(ax.position, a)), _수(getattr(ax.position, b)), r0, r1, lo, hi)] = True
    return list(나온)


def _원통(k, a, b, lo, r, 길이, 윗r=None):
    """축 k 방향 원통(윗r이 있으면 원뿔). lo에서 시작."""
    자리 = dict(zip([c for c in "XYZ" if c != k], (a, b)))
    자리[k] = lo
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    몸 = Cylinder(r, 길이, align=at) if 윗r is None else Cone(r, 윗r, 길이, align=at)
    if k == "X":
        몸 = Rot(0, 90, 0) * 몸
    elif k == "Y":
        몸 = Rot(-90, 0, 0) * 몸
    return Pos(자리["X"], 자리["Y"], 자리["Z"]) * 몸


def _메우기(shape, 구멍, 원뿔):
    몸 = shape
    for k, a, b, r0, r1, lo, hi in 원뿔:
        몸 = 몸 + _원통(k, a, b, lo, r0, hi - lo, r1) if r0 else 몸 + _원통(k, a, b, lo, 0.0, hi - lo, r1)
        if min(r0, r1) > 0:
            몸 = 몸 - _원통(k, a, b, lo, min(r0, r1), hi - lo)
    for k, a, b, r, lo, hi in 구멍:
        몸 = 몸 + _원통(k, a, b, lo, r, hi - lo)
    몸 = 몸.clean()
    if len(몸.solids()) != 1:
        raise 안됨("구멍을 메워 보니 모양이 갈라짐")
    return 몸.solids()[0]


def _덧면빼기(shape):
    """둥글림·모따기 면을 지워 각진 몸을 만든다 -> [(각진 몸, 종류, 크기, 모든모서리인가)]."""
    from nanocct.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    덧 = [f for f in shape.faces() if _2차원면(f)]
    if not 덧:
        return []
    크기 = []
    종류 = "fillet"
    for f in 덧:
        k = _종류(f)
        if k == "TORUS":
            크기.append(_곡면(f).Torus().MinorRadius())
        elif k == "CYLINDER":
            크기.append(f.radius)
        elif k == "SPHERE":
            크기.append(f.radius)
        elif k in ("PLANE", "CONE"):
            종류 = "chamfer"
            box = f.bounding_box()
            크기.append(box.max.Z - box.min.Z)
        else:
            return []
    if not 크기 or max(크기) - min(크기) > 1e-3 or 크기[0] <= 0:
        return []
    값 = _수(크기[0])

    def 지우기(면들):
        일 = BRepAlgoAPI_Defeaturing()
        일.SetShape(shape.wrapped)
        for f in 면들:
            일.AddFaceToRemove(f.wrapped)
        일.Build()
        if not 일.IsDone():
            return None
        몸 = Compound(일.Shape()).solids()
        return 몸[0] if len(몸) == 1 and not _막힌까닭(몸[0]) else None

    나온 = []
    몸 = 지우기(덧)
    if 몸 is not None:
        나온.append((몸, 종류, 값, False))
    if 종류 == "fillet":  # 모든 모서리를 둥글린 경우: 세로 모서리 면도 같이 지운다
        세로 = [f for f in shape.faces() if _종류(f) == "CYLINDER" and not _2차원면(f) and _같다(f.radius, 값, 1e-3)
              and not _안쪽(f, f.axis_of_rotation)]
        if 세로:
            몸 = 지우기(덧 + 세로)
            if 몸 is not None:
                나온.append((몸, 종류, 값, True))
    return 나온


def _모서리찾기(shape, 각진, 종류, 값, 전부):
    """각진 몸의 어느 모서리에 다시 둥글림·모따기를 하면 원본이 되는지."""
    ns = {}
    exec("from build123d import *\n" + 모서리_코드, ns)
    고르기 = [None] if 전부 else []
    고르기 += [(True, False, False), (True, True, False), (False, True, False),
            (True, False, True), (True, True, True), (False, True, True)]
    op = fillet if 종류 == "fillet" else chamfer
    for 고름 in 고르기:
        try:
            모 = 각진.edges() if 고름 is None else ns["모서리고르기"](각진, *고름)
            if not 모:
                continue
            새 = op(모, 값)
            if abs(_부피(새) - _부피(shape)) <= _부피(shape) * 1e-4 and _같은모양(shape, 새):
                return (종류, 값, 고름)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------- 코드 만들기
class _쓰기:
    """부품 하나의 PARAMS와 build 본문."""

    def __init__(self, 머리=""):
        self.머리 = 머리
        self.params = {}
        self.설명 = []
        self.검사 = []
        self.윤곽면 = self.모서리 = False

    def 값(self, 이름, v):
        이름 = self.머리 + 이름
        self.params[이름] = _수(v)
        return f'p["{이름}"]'


def _붙들기(v, 점들):
    """좌표 v를 가까운 기준(가장자리·가운데)에서 잰 식으로. 점들 = [(값, 식)] 아래·(가운데)·위."""
    for 값, 식 in 점들:
        if _같다(v, 값):
            return 식
    값, 식 = min(점들, key=lambda t: abs(v - t[0]))
    차 = _수(v - 값)
    return f"{식} {'+' if 차 > 0 else '-'} {abs(차)}"


def _규칙(자리, cx, cy):
    """여러 개가 규칙적인지: ('격자', nx, ny, px, py) / ('볼트원', 지름, 시작각) / None."""
    n = len(자리)
    if n < 2:
        return None
    xs = sorted({x for x, _ in 자리})
    ys = sorted({y for _, y in 자리})

    def 고름(v, 가운데):
        if len(v) == 1:
            return 0 if _같다(v[0], 가운데, 1e-3) else None
        p = (v[-1] - v[0]) / (len(v) - 1)
        if all(_같다(v[i + 1] - v[i], p, 1e-3) for i in range(len(v) - 1)) and _같다((v[0] + v[-1]) / 2, 가운데, 1e-3):
            return p
        return None

    if len(xs) * len(ys) == n:
        px, py = 고름(xs, cx), 고름(ys, cy)
        if px is not None and py is not None:
            return ("격자", len(xs), len(ys), px, py)
    if n >= 3:
        r = [math.dist(q, (cx, cy)) for q in 자리]
        if r[0] > 1e-3 and all(_같다(v, r[0], 1e-3) for v in r):
            각 = sorted(math.degrees(math.atan2(y - cy, x - cx)) % (360) for x, y in 자리)
            if all(_같다((각[(i + 1) % n] - 각[i]) % 360, 360 / n, 0.01) for i in range(n)):
                return ("볼트원", 2 * r[0], 각[0] % (360 / n))
    return None


네모이름 = {"Z": ("가로", "세로"), "Y": ("가로", "높이"), "X": ("높이", "세로")}  # 세움축별 네모의 두 변


def _본문(쓰, z, 모음, 세움):
    """층 정보 -> build() 안의 코드 줄."""
    줄 = []
    층수 = len(z) - 1
    층이름 = [("두께" if 세움 == "Z" else "폭") if 층수 == 1 else f"{i + 1}층_{'두께' if 세움 == 'Z' else '폭'}" for i in range(층수)]
    for i, n in enumerate(층이름):
        쓰.값(n, z[i + 1] - z[i])
    이름들 = ", ".join(f'"{쓰.머리 + n}"' for n in 층이름) + ("," if 층수 == 1 else "")
    줄 += [f"z = [{_글(z[0])}]  # 층 경계 높이(세움축 {세움})", f"for 이름 in ({이름들}):", "    z.append(z[-1] + p[이름])"]

    # 모양마다 이름 짓기
    넓이 = {"원": lambda s: math.pi * s[3] ** 2 / 4, "네모": lambda s: s[3] * s[4], "둥근네모": lambda s: s[3] * s[4], "점": lambda s: 0}
    몸들 = [m for m in 모음 if m[1] % 2 == 0]
    네모몸 = [m for m in 몸들 if m[0][0] in ("네모", "둥근네모")]
    큰 = max(몸들, key=lambda m: (넓이[m[0][0]](m[0]), m[3] - m[2]))[0] if 몸들 else None
    글 = {}  # 번호 -> [면 식]

    cx = cy = None
    가로식 = 세로식 = None
    점x = 점y = None
    if 큰 and 큰[0] != "점":
        cx, cy = 큰[1], 큰[2]

    번호 = {"몸": 0, "기둥": 0, "구멍": 0, "창": 0, "윤곽": 0}

    지음 = {}  # 같은 모양·같은 자리는 같은 치수 이름을 쓴다
    가, 나 = 네모이름[세움]

    def 기준(크기식, 가운데, 크기):
        return [(가운데 - 크기 / 2, f"{_글(가운데)} - {크기식} / 2"), (가운데, _글(가운데)), (가운데 + 크기 / 2, f"{_글(가운데)} + {크기식} / 2")]

    def 자리식(x, y, 자기=None):
        if 점x is None or 자기 is 큰:
            return _글(x), _글(y)
        return _붙들기(x, 점x), _붙들기(y, 점y)

    def 네모식(m, 자리):
        nonlocal 점x, 점y, 가로식, 세로식
        s = m[0]
        홈 = m[1] % 2 == 1
        if not 홈 and len({n[0] for n in 네모몸}) == 1:
            이름, 둥 = "", "모서리_반지름"
        else:
            종 = "창" if 홈 else "몸"
            if (종, s) not in 지음:
                번호[종] += 1
                지음[(종, s)] = f"{종}{번호[종]}_"
            이름, 둥 = 지음[(종, s)], "둥글기"
        w, h = 쓰.값(이름 + 가, s[3]), 쓰.값(이름 + 나, s[4])
        if s is 큰 and not s[5]:
            점x, 점y = 기준(w, s[1], s[3]), 기준(h, s[2], s[4])
            x, y = _글(s[1]), _글(s[2])
        else:
            x, y = 자리식(s[1], s[2])
        돌 = f" * Rot(0, 0, {_글(s[5])})" if s[5] else ""
        if s[0] == "네모":
            면 = f"Rectangle({w}, {h})"
        else:
            면 = f"RectangleRounded({w}, {h}, {쓰.값(이름 + 둥, s[6])})"
        자리.append(f"Pos({x}, {y}){돌} * {면}")

    # 큰 몸부터 이름을 짓는다(다른 것들의 자리 기준)
    순서 = sorted(range(len(모음)), key=lambda i: (모음[i][0] is not 큰, 모음[i][1], 모음[i][2], 모음[i][0][1:3] if 모음[i][0][0] != "점" else (0, 0)))
    원묶음 = {}
    for i in 순서:
        s, 깊이, a, b = 모음[i]
        if s[0] == "원":
            원묶음.setdefault((깊이, a, b, s[3]), []).append(i)
    끝난 = set()
    for i in 순서:
        if i in 끝난:
            continue
        s, 깊이, a, b = 모음[i]
        if s[0] == "원":
            묶 = 원묶음[(깊이, a, b, s[3])]
            끝난.update(묶)
            종 = "구멍" if 깊이 % 2 else "기둥"
            자리 = [(모음[j][0][1], 모음[j][0][2]) for j in 묶]
            열쇠 = (종, s[3], tuple(sorted(자리)))
            if 열쇠 not in 지음:
                번호[종] += 1
                지음[열쇠] = f"{종}{번호[종]}"
            이름 = 지음[열쇠]
            d = 쓰.값(이름 + "_지름", s[3])
            규 = _규칙(자리, cx, cy) if cx is not None and 모음[i][0] is not 큰 else None
            if 규 and 규[0] == "격자":
                _, nx, ny, px, py = 규
                항, 식 = [], []
                for n, p, c, 말, 축 in ((nx, px, cx, 가, "i"), (ny, py, cy, 나, "j")):
                    if n == 1:
                        식.append(_글(c))
                        continue
                    v = 쓰.값(f"{이름}_간격_{말}", p)
                    식.append(f"{_글(c)} + ({축} - {_글((n - 1) / 2)}) * {v}")
                    항.append(f"for {축} in range({n})")
                    바깥 = 점x if 축 == "i" else 점y
                    if 종 == "구멍" and 바깥:
                        크 = 큰[3] if 축 == "i" else 큰[4]
                        if (n - 1) * p + s[3] < 크:
                            몸가로 = f'p["{쓰.머리}{말}"]' if f"{쓰.머리}{말}" in 쓰.params else None
                            if 몸가로:
                                쓰.검사.append((f"{n - 1} * {v} + {d} >= {몸가로}",
                                              f"{쓰.머리}{이름}이(가) 판 밖으로 나갑니다. {쓰.머리}{이름}_간격_{말}도 같이 바꾸세요"))
                글[i] = [f"*[Pos({식[0]}, {식[1]}) * Circle({d} / 2) {' '.join(항)}]"]
            elif 규:
                D = 쓰.값(이름 + "_볼트원", 규[1])
                n = len(자리)
                글[i] = [f"*[Pos({_글(cx)} + {D} / 2 * cos(radians({_글(규[2])} + {_글(360 / n)} * i)), "
                        f"{_글(cy)} + {D} / 2 * sin(radians({_글(규[2])} + {_글(360 / n)} * i))) * Circle({d} / 2) for i in range({n})]"]
            else:
                곳 = [자리식(x, y, 모음[i][0]) for x, y in 자리]
                글[i] = [f"*[Pos(x, y) * Circle({d} / 2) for x, y in [{', '.join(f'({x}, {y})' for x, y in 곳)}]]"]
        elif s[0] in ("네모", "둥근네모"):
            끝난.add(i)
            네모식(모음[i], 글.setdefault(i, []))
        else:
            끝난.add(i)
            쓰.윤곽면 = True
            번호["윤곽"] += 1
            이름 = f"{쓰.머리}윤곽{번호['윤곽']}"
            줄.append(f"{이름} = {list(s[1])!r}  # {'파낸' if 깊이 % 2 else '몸'} 윤곽 점")
            글[i] = [f"윤곽면({이름})"]

    # 깊이 차례로 더하고 뺀다
    줄.append("몸 = None")
    for 깊이 in range(max(m[1] for m in 모음) + 1):
        조각 = []
        for i in 순서:
            s, d, a, b = 모음[i]
            if d != 깊이 or i not in 글:
                continue
            for 면 in 글[i]:
                if 면.startswith("*["):
                    안 = 면[2:-1]
                    면식, 반복 = 안.split(" for ", 1)
                    조각.append(f"*[기둥({면식}, z[{a}], z[{b}]) for {반복}]")
                else:
                    조각.append(f"기둥({면}, z[{a}], z[{b}])")
        if not 조각:
            continue
        목록 = "[" + ",\n        ".join(조각) + "]"
        if 깊이 == 0:
            줄.append(f"첫, *나머지 = {목록}")
            줄.append("몸 = 첫 + 나머지 if 나머지 else 첫")
        else:
            줄.append(f"몸 {'-' if 깊이 % 2 else '+'}= {목록}")
    return 줄, (점x, 점y)


def _덧붙임(쓰, z, 점x, 점y, 세움, 구멍, 원뿔):
    """옆구멍·접시 자리를 다시 파는 줄(원본 좌표)."""
    줄 = []
    끝 = len(z) - 1
    축점 = [(z[0], "z[0]"), ((z[0] + z[-1]) / 2, f"(z[0] + z[{끝}]) / 2"), (z[-1], f"z[{끝}]")]
    축점 += [(v, f"z[{i}]") for i, v in enumerate(z) if 0 < i < 끝]

    def 좌표(축, v):
        if 축 == 세움:
            for 값, 식 in 축점:
                if _같다(v, 값):
                    return 식
            return _붙들기(v, 축점[:3])
        if 세움 == "Z" and 점x is not None:
            return _붙들기(v, 점x if 축 == "X" else 점y)
        return _글(v)

    def 점(k, a, b, t):
        자리 = dict(zip([c for c in "XYZ" if c != k], (좌표([c for c in "XYZ" if c != k][0], a), 좌표([c for c in "XYZ" if c != k][1], b))))
        자리[k] = t
        return f"Pos({자리['X']}, {자리['Y']}, {자리['Z']})"

    정렬 = "align=(Align.CENTER, Align.CENTER, Align.MIN)"
    지름이름 = {}
    묶음 = {}
    for k, a, b, r, lo, hi in 구멍:
        묶음.setdefault((k, r, _수(hi - lo)), []).append((a, b, lo, hi))
    for n, ((k, r, 길), 목록) in enumerate(sorted(묶음.items()), 1):
        d = 쓰.값(f"옆구멍{n}_지름", 2 * r)
        지름이름[(k, r)] = d
        for a, b, lo, hi in 목록:
            a2, b2 = [c for c in "XYZ" if c != k]
            시작, 마침 = 좌표(k, lo), 좌표(k, hi)
            줄.append(f"몸 -= {점(k, a, b, 시작)} * {눕히기[k]}Cylinder({d} / 2, ({마침}) - ({시작}), {정렬})")
    묶음 = {}
    for k, a, b, r0, r1, lo, hi in 원뿔:
        묶음.setdefault((k, r0, r1, _수(hi - lo)), []).append((a, b, lo, hi))
    n = 0
    for (k, r0, r1, 높), 목록 in sorted(묶음.items()):
        큰r, 작r = max(r0, r1), min(r0, r1)
        위쪽 = r1 > r0  # 넓은 쪽이 축의 큰 쪽
        if 작r > 0:
            n += 1
            D = 쓰.값(f"접시{n}_지름", 2 * 큰r)
            기울 = 높 / (큰r - 작r)
            작식 = 지름이름.get((k, 작r))
            if 작식 is None:  # 곧은 구멍 지름과 같은 값을 쓰는 구멍이 있으면 같이 움직인다
                같음 = [f'p["{key}"]' for key, v in 쓰.params.items()
                      if key.startswith(쓰.머리 + "구멍") and key.endswith("_지름") and _같다(v, 2 * 작r, 1e-3)]
                작식 = 같음[0] if 같음 else _글(2 * 작r)
            작 = f"{작식} / 2"
            높식 = f"({D} / 2 - {작}) * {_수(기울)!r}" if 기울 != 0 else _글(높)
            반 = f"{작}, {D} / 2" if 위쪽 else f"{D} / 2, {작}"
        else:
            높식 = _글(높)
            반 = f"{_글(r0)}, {_글(r1)}"
        for a, b, lo, hi in 목록:
            넓은끝 = 좌표(k, hi if 위쪽 else lo)
            시작 = f"({넓은끝}) - {높식}" if 위쪽 else 넓은끝
            줄.append(f"몸 -= {점(k, a, b, 시작)} * {눕히기[k]}Cone({반}, {높식}, {정렬})")
    return 줄


def _함수(쓰, 함수이름, z, 모음, 세움, 구멍, 원뿔, 덧):
    """부품 하나를 만드는 함수 코드."""
    줄, (점x, 점y) = _본문(쓰, z, 모음, 세움)
    if 덧:
        종류, 값, 고름 = 덧
        이름 = "둥글림_반지름" if 종류 == "fillet" else "모따기"
        v = 쓰.값(이름, 값)
        if 고름 is None:
            줄.append(f"몸 = {종류}(몸.edges(), {v})  # 모든 모서리")
        else:
            쓰.모서리 = True
            줄.append(f"몸 = {종류}(모서리고르기(몸, 위={고름[0]}, 아래={고름[1]}, 겉만={고름[2]}), {v})")
    if 되돌리기[세움]:
        줄.append(f"몸 = Rot{되돌리기[세움]} * 몸  # 눕혀서 원래 방향으로")
    줄 += _덧붙임(쓰, z, 점x, 점y, 세움, 구멍, 원뿔)
    검사 = [f"if {조건}:\n        raise ValueError({말!r})" for 조건, 말 in dict.fromkeys(쓰.검사)]
    안 = ["p = PARAMS"] + 검사 + 줄 + ["return 몸.solids()[0]"]
    return f"def {함수이름}():\n" + "".join(f"    {s}\n" for s in 안)


def _파일(출처, 쓰들, 함수들):
    params = {}
    for 쓰 in 쓰들:
        params.update(쓰.params)
    머리 = ["from build123d import *"]
    if any("radians(" in f for f in 함수들):
        머리.append("from math import cos, radians, sin")
    설 = f"# 받은 파일({' '.join(출처.split())})에서 되살린 설계 (mm). 치수는 PARAMS만 바꾸면 된다.\n"
    설 += "# 같은 이름의 구멍은 지름이 같이 바뀐다. 자리는 가까운 가장자리에서 잰 거리를 지키고, 점 목록 윤곽은 두께만 바뀐다."
    칸 = "".join(f'    "{k}": {v!r},\n' for k, v in params.items())
    코드 = "\n".join(머리) + "\n\n" + 설 + "\nPARAMS = {\n" + 칸 + "}\n"
    코드 += "\n\ndef 기둥(면, 아래, 위):\n    return Pos(0, 0, 아래) * extrude(면, 위 - 아래, dir=(0, 0, 1))\n"
    if any(w.윤곽면 for w in 쓰들):
        코드 += "\n\n" + 윤곽면_코드
    if any(w.모서리 for w in 쓰들):
        코드 += "\n\n" + 모서리_코드
    코드 += "\n\n" + "\n\n".join(함수들)
    if len(쓰들) > 1:
        코드 += "\n\ndef parts():\n    return {" + ", ".join(f'"부품{i}": 부품{i}()' for i in range(1, len(쓰들) + 1)) + "}\n"
        코드 += "\n\ndef build():\n    return Compound(children=list(parts().values()))\n"
    return 코드, params


def _돌려보기(코드):
    ns = {"__name__": "되살림"}
    exec(compile(코드, "model.py", "exec"), ns)
    return ns


# ---------------------------------------------------------------- 되살리기
def _후보(solid):
    """(세움축, z, 모음, 옆구멍, 원뿔, 덧) 후보를 좋은 차례로. 없으면 안됨."""
    까닭 = {}
    for 단계 in ("그대로", "구멍", "둥글림"):
        후보 = []
        for 세움 in 축들:
            try:
                돈 = solid if not 세우기[세움] else Rot(*세우기[세움]) * solid
                구멍, 원뿔, 덧 = [], [], None
                if 단계 == "그대로":
                    막힘 = _막힌까닭(돈)
                    if 막힘:
                        까닭[세움] = 막힘
                        continue
                    z, 모음 = _층(돈)
                else:
                    구멍, 원뿔 = _옆구멍(solid, 세움), _원뿔(solid)
                    메운 = _메우기(solid, 구멍, 원뿔) if 구멍 or 원뿔 else solid
                    돈 = 메운 if not 세우기[세움] else Rot(*세우기[세움]) * 메운
                    if 단계 == "구멍":
                        if not (구멍 or 원뿔):
                            continue
                        막힘 = _막힌까닭(돈)
                        if 막힘:
                            까닭[세움] = 막힘
                            continue
                        z, 모음 = _층(돈)
                    else:
                        for 각진, 종류, 값, 전부 in _덧면빼기(돈):
                            덧 = _모서리찾기(돈, 각진, 종류, 값, 전부)
                            if 덧:
                                z, 모음 = _층(각진)
                                break
                        if not 덧:
                            continue
                후보.append((세움, z, 모음, 구멍, 원뿔, 덧))
            except 안됨 as e:
                까닭[세움] = [str(e)]
            except Exception as e:
                까닭[세움] = [f"계산 실패({type(e).__name__})"]
        # 덧붙은 것이 적고, 조각이 적은(가장 단순한) 방향 먼저
        후보.sort(key=lambda c: (len(c[3]) + len(c[4]), len(c[2]), len(c[1]), 축들.index(c[0])))
        yield from 후보
    최소 = min(까닭.values(), key=len) if 까닭 else ["알 수 없는 모양"]
    raise 안됨(", ".join(최소))


def _부품(solid, 머리, 함수이름, 출처):
    실패 = None
    for n, (세움, z, 모음, 구멍, 원뿔, 덧) in enumerate(_후보(solid)):
        try:
            쓰 = _쓰기(머리)
            함수 = _함수(쓰, 함수이름, z, 모음, 세움, 구멍, 원뿔, 덧)
            코드, _ = _파일(출처, [쓰], [함수] if 함수이름 == "build" else [함수 + f"\n\ndef build():\n    return {함수이름}()\n"])
            if _같은모양(solid, _돌려보기(코드)["build"]()):
                return 쓰, 함수
            실패 = "다시 만든 모양이 원본과 다름"
        except 안됨:
            raise
        except Exception as e:
            실패 = f"다시 만들기 실패({type(e).__name__}: {str(e)[:60]})"
        if n >= 3:
            break
    raise 안됨(실패 or "알 수 없는 모양")


def 되살리기(모양, 출처="step"):
    """모양 -> (model.py 코드, PARAMS). 안 되면 안됨."""
    몸들 = 모양.solids()
    if not 몸들:
        raise 안됨("속이 찬 입체가 없고 면만 있습니다")
    면수 = len(모양.faces())
    if 면수 > 최대면:
        raise 안됨(f"면이 {면수}개로 너무 많습니다({최대면}개까지). 글자·무늬·나사산이 있거나 STL을 바꾼 파일로 보입니다")
    if len(몸들) > 최대부품:
        raise 안됨(f"조립품입니다(덩어리 {len(몸들)}개, {최대부품}개까지). 부품을 하나씩 STEP으로 받아 주세요")
    if len(몸들) == 1:
        쓰, 함수 = _부품(몸들[0], "", "build", 출처)
        return _파일(출처, [쓰], [함수])
    쓰들, 함수들 = [], []
    for i, s in enumerate(몸들, 1):
        try:
            쓰, 함수 = _부품(s, f"부품{i}_", f"부품{i}", 출처)
        except 안됨 as e:
            raise 안됨(f"조립품(덩어리 {len(몸들)}개) 중 {i}번째: {e}") from None
        쓰들.append(쓰)
        함수들.append(함수)
    코드, params = _파일(출처, 쓰들, 함수들)
    새 = _돌려보기(코드)["build"]().solids()
    if len(새) != len(몸들) or abs(sum(s.volume for s in 새) - sum(s.volume for s in 몸들)) > sum(s.volume for s in 몸들) * 1e-4:
        raise 안됨("조립품을 다시 만들면 원본과 다릅니다")
    return 코드, params


def _읽기(source):
    """파일이나 작업 이름 -> (모양, 보여 줄 이름)."""
    path = Path(source)
    끝 = path.suffix.lower()
    if 끝 in (".stl", ".obj", ".3mf"):
        sys.exit("STL(삼각형 그물) 파일은 치수 정보가 없어 설계로 되살릴 수 없습니다.\n"
                 "대신 그 파일을 바로 고칠 수 있습니다: 구멍 뚫기·글자 넣기·자르기·속 비우기·배율. (STEP 파일이 있으면 그것을 주세요)")
    if 끝 in (".step", ".stp"):
        if not path.is_file():
            sys.exit(f"파일이 없습니다: {source}")
        with tempfile.TemporaryDirectory() as tmp:  # 3D 엔진이 한글 경로를 못 읽음
            return import_step(shutil.copy(path, Path(tmp) / "source.step")), path.name
    if 끝:
        sys.exit("STEP 파일(.step, .stp)이나 작업 이름을 주세요.")
    model = kcad.project(source) / "model.py"
    try:
        return runpy.run_path(str(model))["build"](), source
    except Exception as e:
        sys.exit(f"'{source}' 작업을 만들지 못했습니다({type(e).__name__}). 먼저 build {source}가 되는지 확인해 주세요.")


def cmd_tocode(source="", name="", *_):
    """tocode 파일.step 새이름 — 받은 STEP을 치수를 바꿀 수 있는 설계로 만든다."""
    if not source or not name:
        sys.exit("쓰는 법: tocode 받은파일.step 새이름")
    if (kcad.PROJECTS / kcad.safe(name)).exists():
        sys.exit(f"'{name}' 작업이 이미 있습니다. 다른 이름을 주세요.")
    모양, 출처 = _읽기(source)
    try:
        코드, params = 되살리기(모양, 출처)
    except 안됨 as e:
        sys.exit(f"이 파일은 치수를 바꿀 수 있는 설계로 되살리지 못했습니다.\n까닭: {e}\n"
                 "대신 받은 파일을 그대로 고칠 수 있습니다: open으로 가져온 뒤 구멍·글자·자르기, 'set 이름 배율=…'로 크기 조절.")
    from 명령_수정 import _새작업
    _새작업(name, f"tocode {출처}", 코드)
    print(f"\n되살렸습니다: {name} (원본과 부피·크기가 같은지 확인함)")
    for 세움, 말 in (("Y", "앞뒤"), ("X", "좌우")):
        if f"세움축 {세움}" in 코드:
            print(f"참고: '폭'은 {말} 방향 두께입니다.")
    print(f"{'치수 이름':<16}{'값(mm)':>10}")
    for k, v in params.items():
        print(f"  {k:<16}{v:>10g}")
    k = next((k for k in params if k.endswith(("두께", "_폭")) or k == "폭"), next(iter(params)))
    print(f'바꾸려면 이렇게 말하세요: "{k}를 {params[k] + 1:g}로 바꿔 줘"  (명령: set {name} {k}={params[k] + 1:g})')
    if any("윤곽면(윤" in 줄 or "윤곽면(부품" in 줄 for 줄 in 코드.splitlines()):
        print("참고: 네모·원이 아닌 윤곽은 점 목록으로 옮겼습니다. 그 윤곽의 가로·세로는 model.py의 점을 고쳐야 바뀝니다.")


# ---------------------------------------------------------------- 자체시험
def 자체시험():
    """계산이 틀리면 오류를 낸다(selftest가 부른다)."""
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    구 = lambda x, y, r=2, h=20: Pos(x, y, -5) * Cylinder(r, h, align=at)
    판 = Box(60, 40, 5, align=at) - [구(x, y) for x in (-22, 22) for y in (-12, 12)]
    L = Box(30, 20, 4, align=(Align.MIN, Align.MIN, Align.MIN)) + Box(4, 20, 30, align=(Align.MIN, Align.MIN, Align.MIN))
    축 = Cylinder(20, 5, align=at) + Pos(0, 0, 5) * Cylinder(8, 25, align=at)
    축 -= [구(14 * math.cos(math.radians(a)), 14 * math.sin(math.radians(a))) for a in (30, 150, 270)]
    통 = extrude(RectangleRounded(50, 30, 5), 20) - Pos(0, 0, 3) * Box(44, 24, 20, align=at)
    옆 = Box(40, 30, 10, align=at) - Pos(0, 0, 5) * Rot(0, 90, 0) * Cylinder(2.5, 40) - 구(0, 10)

    for 이름, 모양, 있어야, 바꿀, 늘 in [
        ("구멍 4개 판", 판, ("가로", "두께", "구멍1_간격_가로"), ("두께", 8), (2, 8)),
        ("L 받침", L, ("폭",), ("폭", 25), (1, 25)),
        ("계단 축", 축, ("기둥1_지름", "구멍1_볼트원"), ("2층_두께", 30), (2, 35)),
        ("둥근 상자", 통, ("가로", "모서리_반지름", "창1_가로"), ("가로", 60), (0, 60)),
        ("옆구멍 판", 옆, ("가로", "옆구멍1_지름"), ("가로", 50), (0, 50)),
    ]:
        try:
            코드, params = 되살리기(모양)
        except 안됨 as e:
            raise RuntimeError(f"되살리기 {이름}: {e}")
        if any(k not in params for k in 있어야):
            raise RuntimeError(f"되살리기 {이름}: 치수 이름 {list(params)}")
        ns = _돌려보기(코드)
        ns["PARAMS"][바꿀[0]] = 바꿀[1]
        새 = ns["build"]()
        잰 = tuple(새.bounding_box().size)[늘[0]]
        if len(새.solids()) != 1 or not _같다(잰, 늘[1], 1e-3):
            raise RuntimeError(f"되살리기 {이름}: {바꿀[0]}={바꿀[1]} 뒤 크기 {잰} (바른 값 {늘[1]})")
