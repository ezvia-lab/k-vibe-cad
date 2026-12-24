"""기계장치 설계: machine 펌프 물펌프 … → 참고 계산 + 치수를 고칠 수 있는 3D 설계(build123d).
계산은 교과서의 간이식과 가정값이라 참고용이며 안전을 보증하지 않는다. 규격 표에 없는 값은 지어내지 않고 '가정'이라고 알린다."""
import json
import math
import re
import sys

import kcad

안전말 = "참고용이며 안전을 보증하지 않습니다."
확인말 = ("압력이 걸리거나 도는 기계는 반드시 기계기술사·제조사의 확인을 받으세요. "
       "3D 프린터로 뽑은 것은 모형·시제품용이며 높은 압력이나 빠른 회전에 쓰면 안 됩니다.")
ρ, g = 1000.0, 9.81

목록글 = """기계 설계 종류 (예시를 그대로 쳐 보세요)
  펌프         machine 펌프 물펌프 50L/분 10m          (유량 양정 [회전수])
  임펠러       machine 임펠러 날개차 90 6 8            (바깥지름 [날개수 축지름 입구지름 날개높이])
  플랜지       machine 플랜지 배관플랜지 50 150 4 115 12  (안지름 [바깥지름 볼트수 볼트원 두께])
  베어링하우징  machine 베어링하우징 베어링집 608        (베어링번호 [축높이])
  커플링       machine 커플링 축이음 5 8 클램프          (축지름1 축지름2 [클램프|무두 바깥지름 길이])
  풀리         machine 풀리 벨트풀리 GT2 20 5           (GT2 이수 축지름 [벨트폭] / V·평: 바깥지름 축지름 [벨트폭])
  모터브라켓    machine 모터브라켓 모터받침 NEMA17       (NEMA14·17·23 [두께])
  팬           machine 팬 환풍날개 120 5 8             (지름 [날개수 축지름])
값은 순서대로 쓰거나 '축지름=8'처럼 이름을 붙여도 됩니다. 안 적은 값은 흔한 값으로 가정해 알려 드립니다."""


# ------------------------------------------------------------------ 말 읽기
def 수읽기(글, 종류="길이"):
    """'50L/분'·'3m3/h'(유량, L/분으로), '10m'(양정, m), '2900rpm', '8'·'1인치'·'2cm'(길이, mm)."""
    말 = str(글).strip().lower().replace(",", "").replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)(.*)", 말)
    if not m:
        raise ValueError(f"'{글}'은(는) 숫자로 읽을 수 없습니다.")
    수, 단위 = float(m[1]), m[2]
    표 = {"유량": {"": 1, "l/분": 1, "l/min": 1, "lpm": 1, "리터": 1, "l": 1, "리터/분": 1, "l/s": 60,
                  "l/초": 60, "m3/h": 1000 / 60, "㎥/h": 1000 / 60, "루베/시": 1000 / 60},
          "양정": {"": 1, "m": 1, "미터": 1, "cm": 0.01},
          "회전": {"": 1, "rpm": 1},
          "길이": {"": 1, "mm": 1, "cm": 10, "m": 1000, "인치": 25.4, '"': 25.4, "inch": 25.4, "도": 1},
          "개수": {"": 1, "개": 1, "장": 1, "t": 1}}[종류]
    if 단위 not in 표:
        raise ValueError(f"'{글}': 여기서는 '{단위}' 단위를 쓸 수 없습니다.")
    return 수 * 표[단위]


def 풀기(말들, 칸):
    """칸 = [(이름, 종류)] 순서. 순서대로 쓴 값과 '이름=값'을 모아 {이름: 값}. '이름='(작업 이름)도 받는다."""
    종류 = dict(칸)
    값, 차례 = {}, []
    for 말 in 말들:
        k, 같, v = str(말).partition("=")
        if not 같:
            차례.append(말)
        elif k == "이름":
            값["이름"] = v
        elif k in 종류:
            값[k] = v
        else:
            raise ValueError(f"'{k}'은(는) 모르는 이름입니다. 쓸 수 있는 이름: {', '.join(종류)}, 이름")
    남은 = [k for k, _ in 칸 if k not in 값]
    if len(차례) > len(남은):
        raise ValueError(f"값이 너무 많습니다. 순서: {' '.join(종류)}")
    값.update(zip(남은, 차례))
    return {k: (v if k == "이름" or 종류[k] == "글" else 수읽기(v, 종류[k])) for k, v in 값.items()}


def _범위(값, 낮, 높, 무엇):
    if not 낮 <= 값 <= 높:
        raise ValueError(f"{무엇}은(는) {낮:g}~{높:g} 사이로 해 주세요 (받은 값 {값:g}).")
    return 값


def _r(x, n=1):
    v = round(float(x), n)
    return int(v) if v == int(v) else v


def _사전값(이름):
    from 도우미 import _사전
    return _사전().get(이름)


def _통과(m):
    return _사전값(f"M{m} 나사")["통과 구멍"]


def _가정(글들):
    if 글들:
        print("이렇게 가정했습니다: " + " / ".join(글들))


def _머리말(회전=True):
    print(안전말)
    if 회전:
        print(확인말)


def _만들기(값, 기본이름, 말, 코드, p):
    from 명령_수정 import _새작업
    이름 = 값.get("이름") or 기본이름
    _새작업(이름, 말, 코드.replace("__PARAMS__", json.dumps(p, ensure_ascii=False)))
    print(f"작업 이름: {이름}  (치수 바꾸기: set {이름} 항목=값, 바꿀 항목 보기: set {이름})")


# ------------------------------------------------------------------ 계산
def 펌프계산(유량, 양정, 회전=2900, 효율=0.5, 축지름=8):
    """유량 L/분, 양정 m → 참고 치수(mm)와 동력(W)."""
    Q = 유량 / 60000
    수력 = ρ * g * Q * 양정
    축 = 수력 / 효율
    비속 = 회전 * math.sqrt(Q) / 양정 ** 0.75  # n[rpm], Q[m3/s], H[m]
    u2 = math.sqrt(2 * g * 양정 / 1.0)  # 양정계수 ψ≈1.0
    D2 = 60 * u2 / (math.pi * 회전) * 1000
    흡입 = math.sqrt(4 * Q / (math.pi * 2.0)) * 1000  # 흡입 유속 2 m/s
    토출 = math.sqrt(4 * Q / (math.pi * 2.5)) * 1000  # 토출 유속 2.5 m/s
    b2 = Q / (math.pi * (D2 / 1000) * (0.1 * u2) * 0.9) * 1000  # 유량계수 0.1, 날개가 막는 몫 0.9
    return {"수력W": 수력, "축W": 축, "비속도": 비속, "u2": u2, "D2": D2, "흡입": 흡입, "토출": 토출, "b2": b2,
            "토크Nm": 축 / (2 * math.pi * 회전 / 60)}


# ------------------------------------------------------------------ 임펠러·펌프
임펠러함수 = '''
def _원뿔대(r바깥, r안, z0, 낮, 높):
    """z0에서 시작해 r바깥에서는 높이 '낮', r안에서는 높이 '높'이 되는 도는 몸."""
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    몸 = Pos(0, 0, z0) * Cylinder(r바깥, 낮, align=자리)
    if 높 - 낮 > 0.05:
        몸 = 몸 + Pos(0, 0, z0 + 낮) * Cone(r바깥, r안, 높 - 낮, align=자리)
    return 몸


def _날개몸(안, 밖):
    """평평한 면만으로 날개 한 장을 만든다(굽은 면으로 자르면 STL에 구멍이 생긴다)."""
    면 = lambda *점: Face(Wire.make_polygon(list(점), close=True))
    면들 = [면(*[q[0] for q in 안 + 밖[::-1]])]
    for i in range(len(안) - 1):
        (a0, a1), (b0, b1) = 안[i], 안[i + 1]
        (c0, c1), (d0, d1) = 밖[i], 밖[i + 1]
        면들 += [면(a1, b1, d1), 면(a1, d1, c1), 면(a0, b0, b1, a1), 면(c0, d0, d1, c1)]
    면들 += [면(q[0][0], q[0][1], r[0][1], r[0][0]) for q, r in (([안[0]], [밖[0]]), ([안[-1]], [밖[-1]]))]
    return Solid(Shell(면들))


def _임펠러(p):
    r1, r2 = p["입구지름"] / 2, p["임펠러지름"] / 2
    tb, t, β = p["뒷판두께"], p["날개두께"], math.radians(p["날개각"])
    h1, h2, n = p["입구날개높이"], p["출구날개높이"], int(p["날개수"])
    축 = p["축지름"] + p["축틈"]
    허브 = 축 / 2 + p["허브살"]
    if r2 < r1 * 1.3:
        raise ValueError("임펠러지름은 입구지름의 1.3배 이상이어야 합니다")
    if r1 < 허브 + 1:
        raise ValueError("입구지름이 작아 축 자리가 들어가지 않습니다. 입구지름을 키우거나 축지름을 줄이세요")
    if h1 < h2:
        raise ValueError("입구날개높이는 출구날개높이 이상이어야 합니다")
    if t < 1.2:
        raise ValueError("날개두께는 1.2mm 이상이어야 합니다")
    if not 15 <= p["날개각"] <= 80 or not 3 <= n <= 12:
        raise ValueError("날개각은 15~80도, 날개수는 3~12장으로 해 주세요")
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    # 뒤로 휜 날개: 반지름이 커질수록 도는 방향(위에서 보아 반시계)의 반대로 감긴다(로그 나선)
    안, 밖 = [], []  # (아랫점, 윗점): 높이는 입구에서 출구로 곧게 낮아진다
    for i in range(25):
        r = r1 * (r2 / r1) ** (i / 24)
        a = -math.log(r / r1) / math.tan(β)
        d = t / 2 / (r * math.sin(β))
        z = tb + h1 + (h2 - h1) * (r - r1) / (r2 - r1)
        for 줄, 각 in ((안, a + d), (밖, a - d)):
            x, y = r * math.cos(각), r * math.sin(각)
            줄.append(((x, y, tb - 0.2), (x, y, z)))
    날개 = _날개몸(안, 밖)
    몸 = Cylinder(r2, tb, align=자리) + Cylinder(허브, tb + h1, align=자리)
    for i in range(n):
        몸 = 몸 + Rot(0, 0, 360 * i / n) * 날개
    구멍 = Cylinder(축 / 2, tb + h1 - p["축끝살"], align=자리)
    if p["D컷깊이"] > 0:  # 헛돌지 않게 구멍 한쪽을 평평하게
        구멍 = 구멍 & Pos(-p["D컷깊이"], 0, 0) * Box(축, 축 + 1, tb + h1, align=자리)
    return 몸 - 구멍
'''

IMPELLER = '''from build123d import *
import math

# 원심 임펠러(뒤로 휜 날개, 앞이 열린 형). 뒷판을 바닥에 놓고 출력한다 (mm). 참고용 모형·시제품.
PARAMS = __PARAMS__
중요 = ["임펠러지름", "축지름"]
''' + 임펠러함수 + '''

def build():
    return _임펠러(PARAMS)
'''

PUMP = '''from build123d import *
import math

# 원심 펌프 모형: 임펠러 + 케이싱(볼류트, 흡입구·토출구) + 뚜껑 (mm). 참고용 모형·시제품이며 축 밀봉은 없다.
PARAMS = __PARAMS__
중요 = ["임펠러지름", "축지름", "흡입안지름", "토출안지름"]
''' + 임펠러함수 + '''

def _치수(p):
    w, c = p["벽두께"], p["틈"]
    r1, r2 = p["입구지름"] / 2, p["임펠러지름"] / 2
    R3 = r2 + max(1.5, 0.02 * p["임펠러지름"])  # 임펠러가 도는 방의 반지름
    z2 = c + p["뒷판두께"] + p["출구날개높이"] + c
    z1 = c + p["뒷판두께"] + p["입구날개높이"] + c
    Dd = p["토출안지름"]
    Hv = max(z1 + 1, Dd + 2 * w)  # 볼류트 높이
    wmax = max(math.pi * Dd ** 2 / 4 / Hv, 5.0)  # 토출구 넓이만큼 점점 넓어진다
    Ro = R3 + 0.6 + wmax
    x0 = R3 + 1.5
    xc = (x0 + Ro) / 2
    밖 = max(Ro + w, xc + Dd / 2 + w)  # 토출부의 가장 바깥 x
    Rb = 밖 + p["볼트구멍"] / 2 + 2  # 볼트원
    Rf = Rb + p["볼트구멍"] / 2 + 3.5
    Ls = 0.9 * math.sqrt((Rf - 1) ** 2 - Ro ** 2)  # 토출 관이 시작하는 곳(여기까지는 뚜껑이 덮는다)
    return dict(밖=밖, w=w, c=c, r1=r1, r2=r2, R3=R3, z1=z1, z2=z2, Dd=Dd, Hv=Hv, wmax=wmax, Ro=Ro, Rb=Rb, Rf=Rf,
                Ls=Ls, x0=x0, xc=xc)


def _볼트자리(p, q):
    n = int(p["볼트수"])
    if not 3 <= n <= 12:
        raise ValueError("볼트수는 3~12개로 해 주세요")
    머리 = p["볼트구멍"] / 2 + 1.5  # 볼트 머리 반지름
    왼, 오른 = min(q["x0"] - q["w"], q["xc"] - q["Dd"] / 2 - q["w"]), q["밖"]

    def 점수(a0):  # 토출부(x는 왼~오른, y는 0 위쪽)에서 가장 가까운 볼트까지의 거리
        멀기 = []
        for i in range(n):
            a = a0 + 2 * math.pi * i / n
            x, y = q["Rb"] * math.cos(a), q["Rb"] * math.sin(a)
            멀기.append(math.hypot(max(왼 - x, 0, x - 오른), min(y, 0)))
        return min(멀기)
    a0 = max((2 * math.pi / n * k / 60 for k in range(60)), key=점수)
    if 점수(a0) < 머리:
        raise ValueError("볼트가 토출구와 부딪힙니다. 볼트수를 줄여 주세요")
    return [(q["Rb"] * math.cos(a0 + 2 * math.pi * i / n), q["Rb"] * math.sin(a0 + 2 * math.pi * i / n)) for i in range(n)]


def _나선(q, 더, 높이):
    점 = []
    for i in range(73):
        a = 2 * math.pi * i / 72
        r = q["R3"] + 0.6 + q["wmax"] * i / 72 + 더
        점.append((r * math.cos(a), r * math.sin(a), 0))
    return extrude(Face(Wire.make_polygon(점, close=True)), amount=높이, dir=(0, 0, 1))


def _관(x, y, z, r, 길이):
    """+Y 쪽으로 뻗는 원기둥."""
    return Pos(x, y, z) * (Rot(-90, 0, 0) * Cylinder(r, 길이, align=(Align.CENTER, Align.CENTER, Align.MIN)))


def _케이싱(p):
    q = _치수(p)
    w, R3, Hv, Ro, Ls, xc, x0, Dd = (q[k] for k in ("w", "R3", "Hv", "Ro", "Ls", "xc", "x0", "Dd"))
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    모 = (Align.MIN, Align.MIN, Align.MIN)
    Ds, Lp = p["흡입안지름"], p["연결관길이"]
    if Ds / 2 > q["r2"]:
        raise ValueError("흡입안지름이 임펠러보다 큽니다")
    zc, ro = w + Dd / 2, Dd / 2 + w  # 토출 관 가운데 높이, 바깥 반지름
    앞 = q["z1"] + w
    # 겉모양
    몸 = _나선(q, w, Hv + w)
    if Hv - q["z1"] > 3 and R3 - w > Ds / 2 + w + 2:  # 가운데 앞면은 낮춰 재료를 아낀다
        몸 = 몸 - Pos(0, 0, 앞) * Cylinder(R3 - w, Hv + w, align=자리)
    몸 = 몸 + Cylinder(q["Rf"], p["테두리두께"], align=자리)
    몸 = 몸 + Pos(x0 - w, 0, 0) * Box(Ro + w - (x0 - w), Ls + w, Hv + w, align=모)
    # 둥근 관이 네모 통로보다 넓으므로 벽 두께만큼 앞에서 시작해 틈을 막는다
    몸 = 몸 + _관(xc, Ls - w, zc, ro, Lp + 2 * w) + Pos(xc - Dd / 4, Ls, 0) * Box(Dd / 2, Lp + w, zc, align=모)
    몸 = 몸 + Pos(0, 0, 앞 - 0.5) * Cylinder(Ds / 2 + w, max(Hv + w - 앞, 0) + Lp + 0.5, align=자리)
    # 속 비우기
    방 = _나선(q, 0, Hv) - Cylinder(R3 - 0.05, Hv, align=자리)
    방 = 방 + _원뿔대(R3, q["r1"], 0, q["z2"], q["z1"])
    몸 = 몸 - 방
    몸 = 몸 - Pos(x0, 0, 0) * Box(Ro - x0, Ls, Hv, align=모)
    몸 = 몸 - _관(xc, Ls - 0.05, zc, Dd / 2, Lp + w + 2)
    몸 = 몸 - Cylinder(Ds / 2, Hv + w + Lp + 5, align=자리)
    for x, y in _볼트자리(p, q):
        몸 = 몸 - Pos(x, y, 0) * Cylinder(p["볼트구멍"] / 2, p["테두리두께"] * 3, align=자리)
    return 몸


def _뚜껑(p):
    q = _치수(p)
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    t = p["뚜껑두께"]
    몸 = Cylinder(q["Rf"], t, align=자리) - Cylinder((p["축지름"] + 0.6) / 2, t, align=자리)
    for x, y in _볼트자리(p, q):
        몸 = 몸 - Pos(x, y, 0) * Cylinder(p["볼트구멍"] / 2, t, align=자리)
    return 몸


def _눕히기(모양, x):
    b = 모양.bounding_box()
    return Pos(x - b.min.X, -(b.min.Y + b.max.Y) / 2, -b.min.Z) * 모양


def parts():
    """출력하기 좋게 바닥에 나란히 놓은 모습."""
    p = PARAMS
    나온, x = {}, 0
    for 이름, 모양 in (("케이싱", _케이싱(p)), ("뚜껑", _뚜껑(p)), ("임펠러", _임펠러(p))):
        나온[이름] = _눕히기(모양, x)
        x = 나온[이름].bounding_box().max.X + 8
    return 나온


def 조립():
    p = PARAMS
    return {"뚜껑": Pos(0, 0, -p["뚜껑두께"]) * _뚜껑(p), "임펠러": Pos(0, 0, p["틈"]) * _임펠러(p), "케이싱": _케이싱(p)}


def build():
    return Compound(children=list(parts().values()))
'''


def _임펠러값(D2, D1, 축, 날개수, h1, h2, 날개각=30):
    return {"임펠러지름": _r(D2), "입구지름": _r(D1), "축지름": _r(축, 2), "날개수": int(날개수), "날개각": 날개각,
            "날개두께": 1.6, "뒷판두께": _r(max(2.4, D2 * 0.025)), "입구날개높이": _r(h1), "출구날개높이": _r(h2),
            "허브살": 2.5, "축끝살": 1.6, "축틈": 0.2, "D컷깊이": _r(축 * 0.06, 2)}


def _펌프(말들, 말):
    v = 풀기(말들, [("유량", "유량"), ("양정", "양정"), ("회전수", "회전"), ("효율", "개수"), ("축지름", "길이"),
                 ("날개수", "개수")])
    가정 = []
    for k, d, 글 in [("유량", 50, "유량 50L/분"), ("양정", 10, "양정 10m"), ("회전수", 2900, "회전수 2900rpm(60Hz 2극은 약 3500)"),
                    ("효율", 0.5, "전체 효율 50%(작은 펌프의 어림값)"), ("축지름", 8, "모터 축 지름 8mm"), ("날개수", 6, "날개 6장")]:
        if k not in v:
            v[k] = d
            가정.append(글)
    if v["효율"] > 1:
        v["효율"] /= 100
    _범위(v["유량"], 1, 2000, "유량(L/분)")
    _범위(v["양정"], 0.5, 80, "양정(m)")
    _범위(v["회전수"], 500, 6000, "회전수(rpm)")
    _범위(v["효율"], 0.1, 0.9, "효율")
    _범위(v["축지름"], 3, 40, "축지름(mm)")
    _범위(v["날개수"], 3, 12, "날개수")
    c = 펌프계산(v["유량"], v["양정"], v["회전수"], v["효율"], v["축지름"])
    축, D2 = v["축지름"], c["D2"]
    D1 = max(c["흡입"], 축 + 0.2 + 5 + 4)
    if D2 < D1 * 1.5:
        raise ValueError(f"계산한 임펠러 지름 {D2:.0f}mm가 흡입구 {D1:.0f}mm에 비해 너무 작습니다. "
                         "회전수를 낮추거나 축지름을 줄여 주세요. 유량이 크고 양정이 낮으면 축류 펌프가 맞습니다.")
    if D2 > 350:
        raise ValueError(f"임펠러 지름이 {D2:.0f}mm가 됩니다. 회전수를 높여 주세요.")
    h2 = max(c["b2"], 3.0)
    h1 = max(h2, D1 * 0.28)
    p = _임펠러값(D2, D1, 축, v["날개수"], h1, h2)
    p.update({"흡입안지름": _r(max(c["흡입"], D1)), "토출안지름": _r(max(c["토출"], 6)), "벽두께": 2.4, "틈": 0.8,
              "테두리두께": 4, "뚜껑두께": 5, "볼트수": 6, "볼트구멍": _통과(4), "연결관길이": _r(max(18, c["토출"] * 0.9))})
    _머리말()
    _가정(가정 + ["양정계수 1.0, 흡입 유속 2m/s, 토출 유속 2.5m/s, 유량계수 0.1", "날개 각 30도(뒤로 휨)", "케이싱 볼트 M4 6개"])
    print(f"계산(참고): 물 동력 {c['수력W']:.0f}W, 축 동력 {c['축W']:.0f}W, 토크 {c['토크Nm']:.2f}N·m, "
          f"모터는 여유 1.5배인 {c['축W'] * 1.5:.0f}W 이상 권장")
    print(f"비속도 {c['비속도']:.0f} (rpm·m3/s·m 기준), 날개 끝 속도 {c['u2']:.1f}m/s, 임펠러 지름 {D2:.0f}mm, "
          f"출구 폭 계산 {c['b2']:.1f}mm → 설계 {h2:.1f}mm, 흡입 {p['흡입안지름']}mm, 토출 {p['토출안지름']}mm")
    if c["비속도"] < 10:
        print("주의: 비속도가 10보다 작습니다. 원심 펌프 효율이 아주 낮은 영역이라 기어·다이어프램 펌프나 더 높은 회전수를 검토하세요.")
    elif c["비속도"] > 80:
        print("주의: 비속도가 큽니다. 이런 조건은 사류·축류 모양이 맞아 이 원심형 설계는 모형으로만 보세요.")
    if c["b2"] < 3:
        print("주의: 출력이 되도록 날개 높이를 3mm로 키워 실제 유량은 계산과 다릅니다.")
    print("주의: 실제 양정·유량은 시험해 봐야 압니다. 축 밀봉(씰)·모터 고정은 설계에 없어 물이 샙니다.")
    _만들기(v, f"펌프_{v['유량']:g}L_{v['양정']:g}m", 말, PUMP, p)
    print("출력: 임펠러·뚜껑은 그대로, 케이싱은 테두리를 바닥에 놓고 안쪽·토출구에 받침이 필요합니다. 분해도: explode 이름")


def _임펠러명령(말들, 말):
    v = 풀기(말들, [("바깥지름", "길이"), ("날개수", "개수"), ("축지름", "길이"), ("입구지름", "길이"), ("날개높이", "길이")])
    가정 = []
    if "바깥지름" not in v:
        v["바깥지름"] = 90
        가정.append("바깥지름 90mm")
    D2 = _범위(v["바깥지름"], 25, 350, "바깥지름(mm)")
    for k, d, 글 in [("날개수", 6, "날개 6장"), ("축지름", min(8, max(3, round(D2 / 10))), "축지름"),
                    ("입구지름", None, "입구지름"), ("날개높이", max(3, D2 * 0.06), "날개 높이")]:
        if k not in v:
            v[k] = d if d is not None else max(D2 * 0.35, v["축지름"] + 9.2)
            가정.append(f"{글} {v[k]:.3g}" + ("" if k == "날개수" else "mm") if k != "날개수" else 글)
    _범위(v["날개수"], 3, 12, "날개수")
    _범위(v["축지름"], 3, 40, "축지름(mm)")
    _범위(v["날개높이"], 2, 60, "날개높이(mm)")
    _범위(v["입구지름"], v["축지름"] + 7.2, D2 / 1.3, "입구지름(mm)")
    p = _임펠러값(D2, v["입구지름"], v["축지름"], v["날개수"], v["날개높이"] * 1.5, v["날개높이"])
    _머리말()
    _가정(가정 + ["날개 각 30도, 입구 쪽 날개는 1.5배 높이"])
    u = math.pi * D2 / 1000 * 2900 / 60
    print(f"참고: 2900rpm이면 날개 끝 속도 {u:.1f}m/s, 양정계수 1.0 어림 양정 {u * u / (2 * g):.1f}m (실제는 시험 필요)")
    print("점검에서 얇은 곳이 나오면 날개 양 끝의 뾰족한 모서리입니다(출력하면 살짝 둥글게 뭉개집니다).")
    _만들기(v, f"임펠러_{D2:g}", 말, IMPELLER, p)


# ------------------------------------------------------------------ 플랜지
FLANGE = '''from build123d import *
import math

# 평판 플랜지 (mm). 치수는 KS·JIS 표가 아니라 받은 값 또는 가정값이다. 압력 배관에는 규격품을 쓴다.
PARAMS = __PARAMS__
중요 = ["안지름", "바깥지름", "볼트원지름", "볼트구멍"]


def build():
    p = PARAMS
    Di, Do, B, d, t, n = p["안지름"], p["바깥지름"], p["볼트원지름"], p["볼트구멍"], p["두께"], int(p["볼트수"])
    if t < 1.2 or n < 2:
        raise ValueError("두께는 1.2mm 이상, 볼트수는 2개 이상이어야 합니다")
    if B - d < Di + 2.4 or B + d > Do - 2.4:
        raise ValueError("볼트 구멍이 안지름이나 바깥 가장자리에 너무 가깝습니다(살 1.2mm 이상)")
    if B * math.sin(math.pi / n) < d + 1.2:
        raise ValueError("볼트가 너무 많아 구멍끼리 붙습니다")
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    몸 = Cylinder(Do / 2, t, align=자리) - Cylinder(Di / 2, t, align=자리)
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        몸 = 몸 - Pos(B / 2 * math.cos(a), B / 2 * math.sin(a), 0) * Cylinder(d / 2, t, align=자리)
    return 몸
'''


def _플랜지(말들, 말):
    v = 풀기(말들, [("안지름", "길이"), ("바깥지름", "길이"), ("볼트수", "개수"), ("볼트원", "길이"), ("두께", "길이"),
                 ("볼트구멍", "길이")])
    가정 = []
    if "안지름" not in v:
        v["안지름"] = 50
        가정.append("안지름 50mm")
    Di = _범위(v["안지름"], 5, 600, "안지름(mm)")
    m = 6 if Di < 25 else 8 if Di < 40 else 12 if Di < 125 else 16
    구멍표 = _사전값(f"M{m} 나사")
    if "볼트구멍" not in v:
        v["볼트구멍"] = 구멍표["통과 구멍"] if 구멍표 else m + 1.5
        가정.append(f"볼트 M{m}(구멍 {v['볼트구멍']:g}mm)")
    d = v["볼트구멍"]
    for k, 값, 글 in [("볼트수", 4 if Di <= 80 else 8, "볼트 {:g}개"), ("바깥지름", Di + 6 * d + 12, "바깥지름 {:g}mm"),
                     ("볼트원", None, "볼트원 {:g}mm"), ("두께", max(5, round(d * 0.9)), "두께 {:g}mm")]:
        if k not in v:
            v[k] = 값 if 값 is not None else _r((Di + v["바깥지름"]) / 2 + d / 4)
            가정.append(글.format(v[k]))
    p = {"안지름": _r(Di, 2), "바깥지름": _r(v["바깥지름"], 2), "볼트수": int(v["볼트수"]), "볼트원지름": _r(v["볼트원"], 2),
         "두께": _r(v["두께"], 2), "볼트구멍": _r(d, 2)}
    if p["볼트원지름"] - d < Di + 2.4 or p["볼트원지름"] + d > p["바깥지름"] - 2.4 or \
            p["볼트원지름"] * math.sin(math.pi / max(p["볼트수"], 2)) < d + 1.2 or p["볼트수"] < 2 or p["두께"] < 1.2:
        raise ValueError("이 치수로는 볼트 구멍이 겹치거나 살이 1.2mm보다 얇아집니다. 바깥지름·볼트원·볼트수를 확인해 주세요.")
    _머리말()
    _가정(가정)
    print("주의: KS·JIS 플랜지 표는 규격 사전에 없어 쓰지 않았습니다. 상대 플랜지의 실물·도면 치수를 넣어 주세요.")
    _만들기(v, f"플랜지_{Di:g}", 말, FLANGE, p)


# ------------------------------------------------------------------ 베어링 하우징
HOUSING = '''from build123d import *

# 베어링 하우징(받침형) (mm). 바닥을 놓고 출력한다. 베어링은 앞(-Y)에서 끼운다.
PARAMS = __PARAMS__
중요 = ["베어링바깥지름", "베어링폭", "축높이"]


def _y원(x, y, z, r, 길이):
    return Pos(x, y, z) * (Rot(-90, 0, 0) * Cylinder(r, 길이, align=(Align.CENTER, Align.CENTER, Align.MIN)))


def build():
    p = PARAMS
    Di, Do, B, w, H = p["베어링안지름"], p["베어링바깥지름"], p["베어링폭"], p["벽두께"], p["축높이"]
    R = Do / 2 + p["끼움틈"] + w
    T, tb, d = B + p["뒤턱두께"], p["바닥두께"], p["볼트구멍"]
    if w < 1.2 or p["뒤턱두께"] < 1.2:
        raise ValueError("벽두께와 뒤턱두께는 1.2mm 이상이어야 합니다")
    if H < R or H < tb + Do / 2 + p["끼움틈"] + 1.2:
        raise ValueError("축높이가 낮습니다. 축높이를 키워 주세요")
    모 = (Align.CENTER, Align.MIN, Align.MIN)
    길이 = 2 * R + 4 * d + 8
    몸 = Box(길이, T, tb, align=모) + Box(2 * R, T, H, align=모) + _y원(0, 0, H, R, T)
    몸 = 몸 - _y원(0, 0, H, Do / 2 + p["끼움틈"], B)
    몸 = 몸 - _y원(0, 0, H, (Di + Do) / 4 + 0.5, T)  # 뒤턱: 바깥 고리만 받치고 안쪽 고리는 닿지 않는다
    for x in (-(R + d + 2), R + d + 2):
        몸 = 몸 - Pos(x, T / 2, 0) * Cylinder(d / 2, tb, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return 몸
'''


def _베어링(말들, 말):
    v = 풀기(말들, [("번호", "글"), ("축높이", "길이"), ("벽두께", "길이")])
    가정 = []
    if "번호" not in v:
        v["번호"] = "608"
        가정.append("608 베어링")
    번호 = str(v["번호"]).upper().replace("베어링", "").strip()
    번호 = re.sub(r"[-]?(ZZ|2RS|RS|Z)$", "", 번호)
    b = _사전값(f"{번호} 베어링")
    if not b or "바깥지름" not in b:
        raise ValueError(f"'{번호}' 베어링은 규격 사전에 없습니다. 예: 608, 623, 625, 6000, 6001, 6203, 6204")
    Do = b["바깥지름"]
    w = v.get("벽두께", max(4, _r(Do * 0.18)))
    H = v.get("축높이", _r(Do / 2 + 0.15 + w + 4))
    m = 4 if Do < 30 else 5 if Do < 45 else 6
    p = {"베어링안지름": b["안지름"], "베어링바깥지름": Do, "베어링폭": b["두께"], "끼움틈": 0.1, "벽두께": w,
         "뒤턱두께": 2.4, "바닥두께": max(5, w), "축높이": H, "볼트구멍": _통과(m)}
    if H < Do / 2 + 0.1 + w:
        raise ValueError(f"축높이는 {Do / 2 + 0.1 + w:.1f}mm 이상이어야 합니다.")
    _범위(w, 1.2, 50, "벽두께(mm)")
    _머리말(False)
    _가정(가정 + [f"벽 {w:g}mm, 축높이 {H:g}mm, 바닥 고정 M{m} 2개, 끼움틈 0.1mm"])
    print(f"베어링 {번호}: 안지름 {b['안지름']} × 바깥지름 {Do} × 폭 {b['두께']}mm (규격 사전). "
          "하중 계산은 하지 않았습니다. 빡빡하면 끼움틈=0.2, 헐거우면 0.05로 바꾸세요.")
    _만들기(v, f"베어링하우징_{번호}", 말, HOUSING, p)


# ------------------------------------------------------------------ 커플링
COUPLING = '''from build123d import *
import math

# 축 커플링(두 축 잇기) (mm). 세워서 출력한다. 큰 힘·빠른 회전에는 금속 제품을 쓴다.
PARAMS = __PARAMS__
방식 = __MODE__
중요 = ["축지름1", "축지름2"]


def _x원(x, y, z, r, 길이):
    """+X 쪽으로 뻗는 원기둥."""
    return Pos(x, y, z) * (Rot(0, 90, 0) * Cylinder(r, 길이, align=(Align.CENTER, Align.CENTER, Align.MIN)))


def build():
    p = PARAMS
    d1, d2, D, L = p["축지름1"], p["축지름2"], p["바깥지름"], p["길이"]
    R, 큰 = D / 2, max(d1, d2)
    if R - 큰 / 2 < 2:
        raise ValueError("바깥지름이 작습니다. 축보다 4mm 이상 커야 합니다")
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    몸 = Cylinder(R, L, align=자리)
    몸 = 몸 - Cylinder((d1 + p["축틈"]) / 2, L / 2, align=자리) - Pos(0, 0, L / 2) * Cylinder((d2 + p["축틈"]) / 2, L / 2, align=자리)
    if 방식 == "클램프":
        d, 머리, 맞변, e = p["볼트구멍"], p["머리지름"], p["너트맞변"], 큰 / 2 + p["볼트구멍"] / 2 + 1.2
        살 = p["홈폭"] / 2 + 2.5
        rp = max(머리 / 2 + 0.2, (맞변 + 0.3) / math.sqrt(3))  # 머리·너트 자리 반지름
        y0 = e - rp - 0.8
        X0 = max(살 + 3.5, math.sqrt(max(0, (큰 / 2 + 1.4) ** 2 - y0 ** 2)))  # 볼트 자리 평평한 면
        최소 = 2 * math.hypot(e + rp + 0.8, X0)
        if D < 최소 - 0.01:
            raise ValueError(f"클램프 볼트 자리가 모자랍니다. 바깥지름을 {math.ceil(최소)}mm 이상으로 하세요")
        몸 = 몸 - Pos(0, R / 2 + 0.5, 0) * Box(p["홈폭"], R + 1, L, align=자리)
        for x in (-X0 - D, X0):  # 볼트 자리 양옆을 평평하게 깎는다
            몸 = 몸 - Pos(x, y0, 0) * Box(D, D, L, align=(Align.MIN, Align.MIN, Align.MIN))
        for z in (L / 4, 3 * L / 4):
            몸 = 몸 - _x원(-R, e, z, d / 2, D)
            몸 = 몸 - _x원(살, e, z, 머리 / 2 + 0.2, D)  # 볼트 머리 자리
            너트 = extrude(RegularPolygon((맞변 + 0.3) / math.sqrt(3), 6), D)
            몸 = 몸 - Pos(-살, e, z) * (Rot(0, -90, 0) * 너트)  # 너트 자리
    else:
        r = p["나사밑구멍"] / 2
        for z in (L / 4, 3 * L / 4):
            몸 = 몸 - _x원(0, 0, z, r, R + 1) - Rot(0, 0, 90) * _x원(0, 0, z, r, R + 1)
    return 몸
'''


def _커플링(말들, 말):
    말들 = list(말들)
    방식 = next((w for w in 말들 if w in ("클램프", "무두", "무두볼트", "세트스크류")), None)
    if 방식:
        말들.remove(방식)
    v = 풀기(말들, [("축지름1", "길이"), ("축지름2", "길이"), ("바깥지름", "길이"), ("길이", "길이")])
    가정 = []
    if not 방식:
        방식 = "클램프"
        가정.append("클램프식(볼트로 조임)")
    방식 = "클램프" if 방식 == "클램프" else "무두볼트"
    for k, d in (("축지름1", 5), ("축지름2", 8)):
        if k not in v:
            v[k] = d
            가정.append(f"{k} {d}mm")
    d1, d2 = _범위(v["축지름1"], 3, 40, "축지름1(mm)"), _범위(v["축지름2"], 3, 40, "축지름2(mm)")
    큰 = max(d1, d2)
    m = 3 if 큰 <= 12 else 4 if 큰 <= 20 else 5
    나사 = _사전값(f"M{m} 나사")
    if 방식 == "클램프":  # model.py의 볼트 자리 계산과 같은 식(홈폭 1.6)
        e = 큰 / 2 + 나사["통과 구멍"] / 2 + 1.2
        rp = max(나사["머리 지름(육각 구멍 볼트)"] / 2 + 0.2, (나사["너트 맞변"] + 0.3) / math.sqrt(3))
        X0 = max(3.3 + 3.5, math.sqrt(max(0, (큰 / 2 + 1.4) ** 2 - (e - rp - 0.8) ** 2)))
        최소 = 2 * math.hypot(e + rp + 0.8, X0)
    else:
        최소 = 큰 + 8
    D = v.get("바깥지름", math.ceil(최소 + (0 if 방식 == "클램프" else 2)))
    L = v.get("길이", math.ceil(max(25, 큰 * 3)))
    if D < 최소:
        raise ValueError(f"바깥지름은 {최소:.0f}mm 이상이어야 볼트 자리가 나옵니다.")
    _범위(L, 4 * 나사["머리 지름(육각 구멍 볼트)"], 200, "길이(mm)")
    for k, 값 in (("바깥지름", D), ("길이", L)):
        if k not in v:
            가정.append(f"{k} {값:g}mm")
    p = {"축지름1": _r(d1, 2), "축지름2": _r(d2, 2), "바깥지름": _r(D), "길이": _r(L), "축틈": 0.15}
    if 방식 == "클램프":
        p.update({"홈폭": 1.6, "볼트구멍": 나사["통과 구멍"], "머리지름": 나사["머리 지름(육각 구멍 볼트)"], "너트맞변": 나사["너트 맞변"]})
    else:
        p["나사밑구멍"] = 나사["나사산 낼 구멍"]
    _머리말()
    _가정(가정 + [f"M{m} 볼트"])
    print(f"필요한 것: M{m} " + ("볼트 2개 + 너트 2개" if 방식 == "클램프" else "무두볼트 4개(구멍에 나사산을 내며 돌려 넣음)")
          + ". 전달할 수 있는 힘(토크)은 계산하지 않았으니 작은 모터·시제품에만 쓰세요.")
    _만들기(v, f"커플링_{d1:g}x{d2:g}", 말, COUPLING.replace("__MODE__", repr(방식)), p)


# ------------------------------------------------------------------ 풀리
PULLEY = '''from build123d import *
import math

# 벨트 풀리 (mm). 눕혀서(구멍이 위를 보게) 출력한다. 치형·홈은 근사 모양이다.
PARAMS = __PARAMS__
종류 = __MODE__
중요 = ["축지름"]


def _링(R, z, h):
    return Pos(0, 0, z) * Cylinder(R, h, align=(Align.CENTER, Align.CENTER, Align.MIN))


def build():
    p = PARAMS
    W, t = p["벨트폭"] + 1, p["턱두께"]  # 홈 사이 폭, 양쪽 턱
    보스R = max(p["보스지름"] / 2, p["축지름"] / 2 + 4)
    if 종류 == "GT2":
        n = int(p["이수"])
        PD = n * 2 / math.pi
        R = (PD - 0.508) / 2  # 이 부분 바깥 반지름
        안쪽 = R - 0.75
        몸 = _링(R + 1.8, 0, t) + _링(R, t, W) + _링(R + 1.8, t + W, t)
        for i in range(n):
            a = 2 * math.pi * i / n
            몸 = 몸 - Pos(0, 0, t) * (Rot(0, 0, math.degrees(a)) * (Pos(R, 0, 0) * Cylinder(0.72, W, align=(Align.CENTER, Align.CENTER, Align.MIN))))
        끝 = 2 * t + W
    elif 종류 == "V":
        R = p["바깥지름"] / 2
        깊이 = p["홈깊이"]
        안쪽 = R - 깊이
        윗폭 = p["벨트폭"]
        밑폭 = 윗폭 - 2 * 깊이 * math.tan(math.radians(p["홈각"] / 2))
        if 밑폭 < 0.8:
            raise ValueError("홈이 너무 깊습니다. 홈깊이를 줄여 주세요")
        끝 = 윗폭 + 2 * t
        홈 = _링(R + 1, t, 윗폭) - (
            Pos(0, 0, t) * Cone(R, 안쪽, (윗폭 - 밑폭) / 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
            + _링(안쪽, t + (윗폭 - 밑폭) / 2 - 0.01, 밑폭 + 0.02)
            + Pos(0, 0, t + (윗폭 + 밑폭) / 2) * Cone(안쪽, R, (윗폭 - 밑폭) / 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        몸 = _링(R, 0, 끝) - 홈
    else:  # 평벨트
        R = p["바깥지름"] / 2
        안쪽 = R
        몸 = _링(R + 2, 0, t) + _링(R, t, W) + _링(R + 2, t + W, t)
        끝 = 2 * t + W
    if 안쪽 - p["축지름"] / 2 < 1.2:
        raise ValueError("축지름에 비해 풀리가 작습니다. 이수나 바깥지름을 키우거나 축지름을 줄이세요")
    보스H = p["보스길이"]
    몸 = 몸 + _링(보스R, 끝, 보스H)
    몸 = 몸 - _링((p["축지름"] + p["축틈"]) / 2, 0, 끝 + 보스H)
    r = p["나사밑구멍"] / 2
    몸 = 몸 - Pos(0, 0, 끝 + 보스H / 2) * (Rot(0, 90, 0) * Cylinder(r, 보스R + 1, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    return 몸
'''


def _풀리(말들, 말):
    말들 = list(말들)
    표 = {"GT2": "GT2", "타이밍": "GT2", "V": "V", "V벨트": "V", "평": "평", "평벨트": "평"}
    종류 = next((표[w.upper()] for w in 말들 if w.upper() in 표), None)
    말들 = [w for w in 말들 if w.upper() not in 표]
    가정 = []
    if not 종류:
        종류 = "GT2"
        가정.append("GT2 타이밍 벨트용")
    첫 = "이수" if 종류 == "GT2" else "바깥지름"
    v = 풀기(말들, [(첫, "개수" if 종류 == "GT2" else "길이"), ("축지름", "길이"), ("벨트폭", "길이")])
    for k, d in ((첫, 20 if 종류 == "GT2" else 60), ("축지름", 5 if 종류 == "GT2" else 8),
                 ("벨트폭", {"GT2": 6, "V": 10, "평": 15}[종류])):
        if k not in v:
            v[k] = d
            가정.append(f"{k} {d}" + ("" if k == "이수" else "mm"))
    축 = _범위(v["축지름"], 3, 40, "축지름(mm)")
    폭 = _범위(v["벨트폭"], 4, 60, "벨트폭(mm)")
    m = 3 if 축 <= 12 else 4
    p = {"축지름": _r(축, 2), "벨트폭": _r(폭), "턱두께": 1.6, "보스길이": 8, "축틈": 0.15,
         "나사밑구멍": _사전값(f"M{m} 나사")["나사산 낼 구멍"]}
    if 종류 == "GT2":
        n = v["이수"]
        if n != int(n):
            raise ValueError("이수는 정수로 적어 주세요.")
        _범위(n, 14, 150, "이수")
        R = (n * 2 / math.pi - 0.508) / 2
        if R - 0.75 - 축 / 2 < 1.2:
            raise ValueError(f"축지름 {축:g}mm에는 이수 {math.ceil((축 / 2 + 2.3) * math.pi)}개 이상이 필요합니다.")
        p.update({"이수": int(n), "보스지름": _r(max(2 * R, 축 + 10))})
        글 = f"GT2 {int(n)}이: 피치 지름 {n * 2 / math.pi:.2f}mm, 이 부분 바깥지름 {2 * R:.2f}mm"
    else:
        D = _범위(v["바깥지름"], 20, 400, "바깥지름(mm)")
        깊이 = _r(min(폭 * 0.9, D / 4)) if 종류 == "V" else 0
        if D / 2 - 깊이 - 축 / 2 < 1.2:
            raise ValueError("축지름에 비해 바깥지름이 작습니다.")
        p.update({"바깥지름": _r(D), "보스지름": _r(min(max(축 + 10, D * 0.35), D))})
        if 종류 == "V":
            p.update({"홈깊이": 깊이, "홈각": 38})
            가정.append(f"V홈 각도 38도, 깊이 {깊이}mm(벨트 규격 표가 아닌 가정값)")
        글 = f"{종류}벨트 풀리: 바깥지름 {D:g}mm (회전비 = 상대 풀리와의 지름 비)"
    _머리말()
    _가정(가정 + [f"고정 무두볼트 M{m} 1개"])
    print(글)
    if 종류 == "GT2":
        print("점검에서 얇은 곳이 나오면 벨트 이 끝부분입니다. 0.4mm 노즐 시험 출력으로 벨트가 맞물리는지 확인하세요.")
    _만들기(v, f"풀리_{종류}_{v[첫]:g}", 말, PULLEY.replace("__MODE__", repr(종류)), p)


# ------------------------------------------------------------------ 모터 브라켓
BRACKET = '''from build123d import *

# 스테핑 모터 ㄱ자 받침 (mm). 옆으로 눕혀 출력하면 튼튼하다.
PARAMS = __PARAMS__
중요 = ["구멍간격", "가운데턱구멍"]
힘방향 = "XZ"


def _y원(x, y, z, r, 길이):
    return Pos(x, y, z) * (Rot(-90, 0, 0) * Cylinder(r, 길이, align=(Align.CENTER, Align.CENTER, Align.MIN)))


def build():
    p = PARAMS
    S, G, t, L, w = p["앞면한변"], p["구멍간격"], p["판두께"], p["바닥길이"], p["옆살두께"]
    if t < 2 or w < 1.2:
        raise ValueError("판두께는 2mm, 옆살두께는 1.2mm 이상이어야 합니다")
    if L < t + 3 * p["바닥구멍"]:
        raise ValueError("바닥길이가 짧습니다")
    W = S + 2 * w + 1
    zc = t + S / 2 + 1  # 모터 축 높이
    H = zc + S / 2
    모 = (Align.CENTER, Align.MIN, Align.MIN)
    몸 = Box(W, t, H, align=모) + Box(W, L, t, align=모)
    for x in (-(W - w) / 2, (W - w) / 2):  # 양옆 보강 살(모터 옆을 비켜 간다)
        세모 = Face(Wire.make_polygon([(x - w / 2, t - 0.2, t - 0.2), (x - w / 2, L, t - 0.2), (x - w / 2, t - 0.2, H)], close=True))
        몸 = 몸 + extrude(세모, amount=w, dir=(1, 0, 0))
    몸 = 몸 - _y원(0, 0, zc, p["가운데턱구멍"] / 2, t)
    for x in (-G / 2, G / 2):
        for z in (zc - G / 2, zc + G / 2):
            몸 = 몸 - _y원(x, 0, z, p["모터나사구멍"] / 2, t)
    for x in (-S / 4, S / 4):
        for y in (t + 1.2 * p["바닥구멍"], L - 1.2 * p["바닥구멍"]):
            몸 = 몸 - Pos(x, y, 0) * Cylinder(p["바닥구멍"] / 2, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return 몸
'''


def _브라켓(말들, 말):
    v = 풀기(말들, [("모터", "글"), ("두께", "길이"), ("바닥길이", "길이")])
    가정 = []
    if "모터" not in v:
        v["모터"] = "NEMA17"
        가정.append("NEMA17")
    번 = re.sub(r"[^0-9]", "", str(v["모터"]))
    s = _사전값(f"NEMA{번} 스테핑 모터")
    if not s:
        raise ValueError("모터는 NEMA14, NEMA17, NEMA23 중에서 적어 주세요.")
    m = 5 if 번 == "23" else 3
    t = _범위(v.get("두께", 6 if 번 == "23" else 4), 2, 20, "두께(mm)")
    바닥 = 5 if 번 == "23" else 4
    L = _범위(v.get("바닥길이", _r(s["앞면 한 변"])), t + 3 * _통과(바닥), 300, "바닥길이(mm)")
    p = {"앞면한변": s["앞면 한 변"], "구멍간격": s["나사 구멍 간격"], "가운데턱구멍": _r(s["가운데 턱 지름"] + 0.5),
         "모터나사구멍": _통과(m), "판두께": t, "바닥길이": L, "옆살두께": 3, "바닥구멍": _통과(바닥)}
    _머리말()
    _가정(가정 + [f"판 {t:g}mm, 바닥길이 {L:g}mm, 모터 나사 M{m}, 바닥 고정 M{바닥} 4개"])
    print(f"NEMA{번} 치수(규격 사전): 앞면 {s['앞면 한 변']}mm, 구멍 간격 {s['나사 구멍 간격']}mm, 가운데 턱 {s['가운데 턱 지름']}mm. "
          "모터 제품마다 조금 다르니 실물을 재 보세요.")
    _만들기(v, f"모터브라켓_NEMA{번}", 말, BRACKET, p)


# ------------------------------------------------------------------ 축류 팬
FAN = '''from build123d import *
import math

# 축류 팬 날개 (mm). 허브를 바닥에 놓고 출력한다(날개 밑에 받침 필요). 고속 회전 금지.
PARAMS = __PARAMS__
중요 = ["지름", "축지름"]


def _단면(폭, 두께, 각, z):
    """날개 단면의 네 귀퉁이(y, z)."""
    a = math.radians(각)
    u = (math.cos(a) * 폭 / 2, math.sin(a) * 폭 / 2)
    n = (-math.sin(a) * 두께 / 2, math.cos(a) * 두께 / 2)
    return [(su * u[0] + sn * n[0], z + su * u[1] + sn * n[1]) for su, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def build():
    p = PARAMS
    R, rh, n, t = p["지름"] / 2, p["허브지름"] / 2, int(p["날개수"]), p["날개두께"]
    a1, a2 = p["뿌리각"], p["끝각"]
    if rh < p["축지름"] / 2 + 2 or R < rh * 1.4 + 6:
        raise ValueError("지름·허브지름·축지름 관계가 맞지 않습니다")
    if t < 1.2 or not 2 <= n <= 12:
        raise ValueError("날개두께는 1.2mm 이상, 날개수는 2~12장이어야 합니다")
    c1 = min(0.75 * 2 * math.pi * rh / n / math.cos(math.radians(a1)), 1.6 * rh)
    c2 = 0.6 * 2 * math.pi * R / n
    H = max(c1 * math.sin(math.radians(a1)), c2 * math.sin(math.radians(a2))) + t + 1
    r0 = rh * 0.85
    c1 = min(c1, 1.6 * r0)  # 뿌리 단면이 허브 안에 들어가게
    뿌리, 끝 = _단면(c1, t, a1, H / 2), _단면(c2, t, a2, H / 2)
    x1 = math.sqrt(R * R - max(y * y for y, z in 끝))  # 날개 끝 귀퉁이가 지름 원에 닿는다
    # 평평한 세모 면으로만 만든다(굽은 면은 STL에 구멍이 생기고 도면 그리기가 아주 느려진다)
    안, 밖 = [(r0, y, z) for y, z in 뿌리], [(x1, y, z) for y, z in 끝]
    면 = lambda a, b, c: Face(Wire.make_polygon([a, b, c], close=True))
    면들 = [면(안[0], 안[1], 안[2]), 면(안[0], 안[2], 안[3]), 면(밖[0], 밖[1], 밖[2]), 면(밖[0], 밖[2], 밖[3])]
    for k in range(4):
        j = (k + 1) % 4
        면들 += [면(안[k], 밖[k], 밖[j]), 면(안[k], 밖[j], 안[j])]
    날개 = Solid(Shell(면들))
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    몸 = Cylinder(rh, H, align=자리)
    for i in range(n):
        몸 = 몸 + Rot(0, 0, 360 * i / n) * 날개
    구멍 = Cylinder((p["축지름"] + p["축틈"]) / 2, H, align=자리)
    if p["D컷깊이"] > 0:
        구멍 = 구멍 & Pos(-p["D컷깊이"], 0, 0) * Box(p["축지름"] + p["축틈"], p["축지름"] + 2, H, align=자리)
    return 몸 - 구멍
'''


def _팬(말들, 말):
    v = 풀기(말들, [("지름", "길이"), ("날개수", "개수"), ("축지름", "길이"), ("회전수", "회전")])
    가정 = []
    for k, d in (("지름", 120), ("날개수", 5), ("축지름", None), ("회전수", 1500)):
        if k not in v:
            v[k] = d if d else min(8, max(2, round(v["지름"] / 20)))
            가정.append(f"{k} {v[k]:g}" + {"지름": "mm", "축지름": "mm", "회전수": "rpm"}.get(k, ""))
    D = _범위(v["지름"], 30, 400, "지름(mm)")
    _범위(v["날개수"], 2, 12, "날개수")
    축 = _범위(v["축지름"], 1.5, 30, "축지름(mm)")
    허브 = _r(max(D * 0.3, 축 + 8))
    _범위(D, 허브 + 16, 400, "지름(mm)")
    p = {"지름": _r(D), "날개수": int(v["날개수"]), "허브지름": 허브, "축지름": _r(축, 2), "뿌리각": 40, "끝각": 22,
         "날개두께": 1.6, "축틈": 0.15, "D컷깊이": _r(축 * 0.06, 2)}
    _머리말()
    _가정(가정 + [f"허브 {허브:g}mm, 날개 각 뿌리 40도·끝 22도"])
    u = math.pi * D / 1000 * v["회전수"] / 60
    print(f"{v['회전수']:g}rpm이면 날개 끝 속도 {u:.1f}m/s. 풍량·소음은 계산하지 않았습니다(시험 필요)."
          + (" 주의: 30m/s를 넘어 출력물이 깨질 수 있습니다." if u > 30 else ""))
    _만들기(v, f"팬_{D:g}", 말, FAN, p)


# ------------------------------------------------------------------ 명령
종류표 = {"펌프": _펌프, "임펠러": _임펠러명령, "플랜지": _플랜지, "베어링하우징": _베어링, "커플링": _커플링,
       "풀리": _풀리, "모터브라켓": _브라켓, "팬": _팬}
별명 = {"워터펌프": "펌프", "물펌프": "펌프", "베어링": "베어링하우징", "커플러": "커플링", "벨트풀리": "풀리",
      "브라켓": "모터브라켓", "브래킷": "모터브라켓", "모터브래킷": "모터브라켓", "환풍기": "팬", "축류팬": "팬", "날개차": "임펠러"}


def cmd_machine(*말):
    """machine 종류 이름 값… — 펌프·임펠러·플랜지·베어링하우징·커플링·풀리·모터브라켓·팬 설계와 참고 계산."""
    if not 말 or 말[0] in ("목록", "도움"):
        return print(목록글)
    종류 = 별명.get(말[0], 말[0])
    if 종류 not in 종류표:
        sys.exit(f"'{말[0]}'은(는) 아직 만들 수 없는 종류입니다.\n{목록글}")
    뒤 = list(말[1:])
    if 뒤 and _작업이름인가(뒤[0]):
        뒤[0] = "이름=" + 뒤[0]
    try:
        종류표[종류](뒤, " ".join(("machine",) + tuple(말)))
    except ValueError as e:
        sys.exit(str(e))


def _작업이름인가(w):
    """종류 바로 뒤의 말이 값이 아니라 작업 이름인지."""
    if "=" in w or w[:1].isdigit() or w[:1] == ".":
        return False
    return not (w.upper() in ("GT2", "V", "V벨트", "평", "평벨트", "타이밍", "클램프", "무두", "무두볼트", "세트스크류")
                or re.fullmatch(r"(?i)(NEMA\s?\d+|MR\d+.*|LM\d+.*)", w))


def 자체시험():
    """계산이 틀리면 오류를 낸다(selftest가 부른다). 3D는 만들지 않는다."""
    def 같다(본, 바른, 무엇, 허용=0.05):
        if abs(본 - 바른) > 허용:
            raise RuntimeError(f"{무엇}: {본} (바른 값 {바른})")

    c = 펌프계산(50, 10)
    같다(c["수력W"], 81.75, "물 동력")
    같다(c["축W"], 163.5, "축 동력")
    같다(c["u2"], math.sqrt(196.2), "날개 끝 속도")
    같다(c["D2"], 92.26, "임펠러 지름")
    같다(c["비속도"], 14.89, "비속도")
    같다(c["토출"], 20.6, "토출 지름")
    for 글, 종류, 바른 in [("50L/분", "유량", 50), ("3m3/h", "유량", 50), ("10m", "양정", 10), ("1인치", "길이", 25.4),
                        ("2cm", "길이", 20), ("2900rpm", "회전", 2900)]:
        같다(수읽기(글, 종류), 바른, f"값 읽기 {글}", 1e-6)
    v = 풀기(["이름=가", "8", "유량=30L/분"], [("유량", "유량"), ("양정", "양정")])
    if v != {"이름": "가", "유량": 30, "양정": 8}:
        raise RuntimeError(f"말 풀기: {v}")
    for 나쁜 in (lambda: 수읽기("많이"), lambda: 수읽기("10kg"), lambda: 풀기(["1", "2"], [("a", "길이")]),
               lambda: 풀기(["b=1"], [("a", "길이")])):
        try:
            나쁜()
        except ValueError:
            continue
        raise RuntimeError("받으면 안 되는 말을 받았습니다")
    if not _작업이름인가("물펌프") or _작업이름인가("NEMA17") or _작업이름인가("608") or _작업이름인가("GT2"):
        raise RuntimeError("작업 이름 가리기")
    for 번호 in ("608", "6000"):
        if not _사전값(f"{번호} 베어링"):
            raise RuntimeError(f"규격 사전에 {번호} 베어링이 없습니다")
    for 코드 in (IMPELLER, PUMP, FLANGE, HOUSING, COUPLING.replace("__MODE__", "'클램프'"),
               PULLEY.replace("__MODE__", "'GT2'"), BRACKET, FAN):
        compile(코드.replace("__PARAMS__", "{}"), "model.py", "exec")
