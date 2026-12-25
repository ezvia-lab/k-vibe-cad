"""캐드 쓰는 사람이 자주 찾는 계산·검사 명령: props(무게·무게중심), section(단면도), interfere(간섭 검사),
fit(끼워맞춤 H7/g6), stack(공차 쌓기), gear(기어 치수), unit(단위 바꾸기), measure(구멍 사이 거리),
bolt(나사 구멍 치수), grid(격자 구멍), pcd(원형 구멍), cutlist(판재 재단), expand(열팽창·수축), bend(판금 전개), stock(소재 무게), taper(테이퍼),
matcompare(재료별 무게), inertia(단면 2차모멘트), slope(경사), arc(원호), spring(스프링 상수), torque(조임 토크), polyarea(꼭짓점 넓이).
모두 참고용. 새 패키지 없이 build123d·표준 라이브러리만 쓴다. kcad는 함수 안에서 늦게 불러온다.
"""
import json
import math
import re
import sys
from pathlib import Path

REF = "※ 참고용이며 안전을 보증하지 않습니다."
# 재료별 밀도 g/cm3 (흔한 값, 가정)
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "나일론": 1.14, "알루미늄": 2.70, "강철": 7.85, "스테인리스": 8.0,
           "황동": 8.5, "구리": 8.96, "아크릴": 1.19, "소나무": 0.5, "합판": 0.6, "콘크리트": 2400 / 1000}


def _k():
    import kcad
    return kcad


def _step(name):
    """(작업 폴더, 최신 버전 폴더, 모양) — build 한 model.step을 읽는다. 못 하면 안내하고 None."""
    from build123d import import_step
    k = _k()
    try:
        path = k.project(name)
    except SystemExit as e:
        print(e.code)
        return None
    done = k.versions(path)
    if not done or not (done[-1] / "model.step").exists():
        print(f"{name}: 먼저 build 하세요(model.step이 없습니다).")
        return None
    return path, done[-1], import_step(str(done[-1] / "model.step"))


def _num(text):
    m = re.search(r"-?\d+(?:\.\d+)?", str(text).replace(",", ""))
    return float(m.group()) if m else None


# ------------------------------------------------------------------ props
def cmd_props(이름="", 재료="PLA", *_):
    """props 이름 [재료] — 부피·겉넓이·무게·무게중심·크기."""
    if not 이름:
        return print("쓰는 법: props 이름 [재료]   예: props 상자 PETG\n재료: " + " ".join(DENSITY))
    got = _step(이름)
    if not got:
        return
    shape = got[2]
    rho = DENSITY.get(재료)
    if rho is None:
        return print(f"재료 '{재료}'를 모릅니다. 가능한 말: " + " ".join(DENSITY))
    vol, area = shape.volume, sum(f.area for f in shape.faces())
    c, b = shape.center(), shape.bounding_box()
    print(f"{이름} 물성 ({재료} 밀도 {rho} g/cm³ 가정)")
    print(f"- 부피 {vol / 1000:.2f} cm³, 겉넓이 {area / 100:.1f} cm²")
    print(f"- 무게 {vol / 1000 * rho:.1f} g (속이 꽉 찬 것으로 계산. 출력물은 채움·벽에 따라 적습니다: cost 명령)")
    print(f"- 무게중심 x={c.X:.1f}, y={c.Y:.1f}, z={c.Z:.1f} mm (바닥에서 높이 {c.Z - b.min.Z:.1f}mm, 전체 높이 {b.size.Z:.1f}mm)")
    print(f"- 크기 {b.size.X:.1f} × {b.size.Y:.1f} × {b.size.Z:.1f} mm")
    print(REF)


# ------------------------------------------------------------------ section
def _polys(face, step=24):
    """면의 바깥·안쪽 테두리를 점 목록으로."""
    out = []
    for wire in [face.outer_wire()] + list(face.inner_wires()):
        pts = []
        for edge in wire.edges():
            n = 2 if str(edge.geom_type).upper().endswith("LINE") else step
            seg = [edge.position_at(i / (n - 1)) for i in range(n)]
            pts += seg if not pts else seg[1:]
        out.append(pts)
    return out


def cmd_section(이름="", 축="", 위치="", *_):
    """section 이름 [x|y|z] [위치mm] — 잘라 본 단면도(해칭) SVG. 기본: 앞뒤(y) 방향 가운데."""
    if not 이름:
        return print("쓰는 법: section 이름 [x|y|z] [위치]  예: section 상자 y   (가운데를 앞에서 본 단면)\n  z=수평으로 자름(위에서 봄), y=앞뒤로 자름, x=좌우로 자름. 위치는 모양 가운데에서 mm만큼(+/-)")
    got = _step(이름)
    if not got:
        return
    from build123d import Face, Plane
    path, ver, shape = got
    axis = (축 or "y").lower()
    if axis not in "xyz" or len(axis) != 1:
        return print("축은 x, y, z 중 하나로 말해 주세요.")
    b = shape.bounding_box()
    mid = {"x": b.center().X, "y": b.center().Y, "z": b.center().Z}[axis]
    pos = mid + (_num(위치) or 0.0)
    big = max(b.size.X, b.size.Y, b.size.Z) * 3
    plane = {"x": Plane.YZ, "y": Plane.XZ, "z": Plane.XY}[axis].offset(0)
    origin = {"x": (pos, 0, 0), "y": (0, pos, 0), "z": (0, 0, pos)}[axis]
    from build123d import Location, Vector
    plane = Plane(origin=origin, x_dir=plane.x_dir, z_dir=plane.z_dir)
    cut = shape.intersect(Face.make_rect(big, big, plane))
    faces = list(cut.faces()) if cut is not None else []
    if not faces:
        return print("그 위치에서는 잘리는 곳이 없습니다. 위치를 모양 안쪽으로 바꿔 보세요.")
    # 2D 좌표: z자름=(x,y), y자름=(x,z), x자름=(y,z). y자름은 앞(-Y)에서 보므로 x가 오른쪽.
    pick = {"z": lambda p: (p.X, p.Y), "y": lambda p: (p.X, p.Z), "x": lambda p: (p.Y, p.Z)}[axis]
    loops = []
    for f in faces:
        loops.append([[pick(p) for p in ring] for ring in _polys(f)])
    xs = [x for fl in loops for ring in fl for x, _ in ring]
    ys = [y for fl in loops for ring in fl for _, y in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = x1 - x0, y1 - y0
    pad = max(w, h) * 0.12 + 6
    sc = 1.0
    vw, vh = w + 2 * pad, h + 2 * pad + 8
    d = []
    for fl in loops:
        for ring in fl:
            d.append("M" + "L".join(f"{x - x0 + pad:.3f} {y1 - y + pad:.3f}" for x, y in ring) + "Z")
    name = {"z": "수평 단면(위에서 본)", "y": "앞뒤 단면(앞에서 본)", "x": "좌우 단면(오른쪽에서 본)"}[axis]
    gap = max(w, h) / 40 + 1.2
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.2f} {vh:.2f}" width="{900}" height="{900 * vh / vw:.0f}">'
           f'<defs><pattern id="h" width="{gap:.2f}" height="{gap:.2f}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
           f'<line x1="0" y1="0" x2="0" y2="{gap:.2f}" stroke="#222" stroke-width="{gap / 12:.3f}"/></pattern></defs>'
           f'<rect width="100%" height="100%" fill="#fff"/>'
           f'<path d="{"".join(d)}" fill="url(#h)" fill-rule="evenodd" stroke="#111" stroke-width="{max(w, h) / 300 + 0.2:.3f}"/>'
           f'<text x="{pad}" y="{vh - 4:.2f}" font-size="{vw / 45:.2f}" font-family="Malgun Gothic, sans-serif">{name} · {axis}={pos:.1f}mm · {w:.1f}×{h:.1f}mm · 참고용</text></svg>')
    target = ver / f"단면도_{axis}.svg"
    target.write_text(svg, encoding="utf-8")
    print(f"단면도: {target} ({name}, {axis}={pos:.1f}mm, 잘린 면 {len(faces)}개, 사선 해칭)")
    print("여러 곳을 보려면 위치를 바꿔 다시 말해 주세요(예: section 상자 z 10). " + REF)


# ------------------------------------------------------------------ interfere
def cmd_interfere(이름1="", 이름2="", dx="0", dy="0", dz="0", *_):
    """interfere 이름1 이름2 [dx dy dz] — 두 부품이 겹치는지(간섭). 이름2를 dx·dy·dz(mm)만큼 옮겨 본다."""
    if not 이름1 or not 이름2:
        return print("쓰는 법: interfere 이름1 이름2 [옮길 x y z]   예: interfere 상자 상자뚜껑 0 0 30")
    a, b = _step(이름1), _step(이름2)
    if not a or not b:
        return
    from build123d import Location
    mv = tuple(_num(v) or 0.0 for v in (dx, dy, dz))
    moved = b[2].moved(Location(mv))
    common = a[2].intersect(moved)
    parts = list(common) if hasattr(common, "__iter__") and not hasattr(common, "volume") else ([common] if common is not None else [])
    parts = [x for x in parts if getattr(x, "volume", 0) > 0]
    vol = sum(x.volume for x in parts)
    if vol < 1e-3:
        print(f"겹치지 않습니다({이름1} ↔ {이름2}, {이름2}를 {mv}mm 옮김).")
        ab, bb = a[2].bounding_box(), moved.bounding_box()
        gx = max(ab.min.X - bb.max.X, bb.min.X - ab.max.X, 0)
        gy = max(ab.min.Y - bb.max.Y, bb.min.Y - ab.max.Y, 0)
        gz = max(ab.min.Z - bb.max.Z, bb.min.Z - ab.max.Z, 0)
        print(f"바깥 상자 기준 떨어진 거리: x {gx:.1f}, y {gy:.1f}, z {gz:.1f} mm (딱 맞는 끼움이면 틈 0.3mm가 있어야 합니다)")
    else:
        cb = max(parts, key=lambda x: x.volume).bounding_box()
        print(f"겹칩니다: 부피 {vol:.1f} mm³ ({vol / 1000:.3f} cm³), 겹친 곳 크기 {cb.size.X:.1f}×{cb.size.Y:.1f}×{cb.size.Z:.1f}mm")
        print("끼워 맞추는 부품이면 정상일 수 있으니 위치(옮길 값)를 확인하세요.")
    print(REF)


# ------------------------------------------------------------------ fit
# 기본 공차 등급 IT (μm): 호칭 치수 구간(초과~이하) 별 IT5~IT9. ISO 286-1 / KS B 0401 표 값(원문 확인 필요).
_IT_RANGES = [(1, 3), (3, 6), (6, 10), (10, 18), (18, 30), (30, 50), (50, 80), (80, 120), (120, 180)]
_IT = {5: [4, 5, 6, 8, 9, 11, 13, 15, 18], 6: [6, 8, 9, 11, 13, 16, 19, 22, 25], 7: [10, 12, 15, 18, 21, 25, 30, 35, 40],
       8: [14, 18, 22, 27, 33, 39, 46, 54, 63], 9: [25, 30, 36, 43, 52, 62, 74, 87, 100]}


def _it(grade, d):
    for i, (lo, hi) in enumerate(_IT_RANGES):
        if lo < d <= hi:
            return _IT[grade][i], (lo, hi)
    return None, None


def _shaft_dev(letter, grade, d, rng):
    """축 위·아래 치수 허용차(μm) (es, ei). 기초 치수 허용차는 ISO 286 식으로 어림(반올림 차이가 있을 수 있음)."""
    dm = math.sqrt(rng[0] * rng[1]) if rng[0] >= 3 else math.sqrt(1 * 3)
    it, _ = _it(grade, d)
    if letter == "h":
        es = 0.0
    elif letter == "g":
        es = -2.5 * dm ** 0.34
    elif letter == "f":
        es = -5.5 * dm ** 0.41
    elif letter == "e":
        es = -11 * dm ** 0.41
    elif letter == "k":
        ei = 0.6 * dm ** (1 / 3) if grade <= 7 else 0.0
        return round(ei + it), round(ei)
    elif letter == "n":
        ei = 5 * dm ** 0.34
        return round(ei + it), round(ei)
    else:
        return None
    es = round(es)
    return es, es - it


def cmd_fit(지름="", 맞춤="H7/g6", *_):
    """fit 지름 H7/g6 — 구멍·축 한계 치수(구멍 기준 H, 축 e f g h k n). 3D 출력 때 권장 틈도 알려 준다."""
    d = _num(지름)
    if d is None or "/" not in 맞춤:
        return print("쓰는 법: fit 지름mm 맞춤   예: fit 10 H7/g6   (구멍은 H, 축은 e f g h k n 과 등급 5~9)\n흔한 맞춤: H7/g6 정밀 미끄럼, H7/h6 미끄럼, H7/f7 헐거운, H7/k6 중간, H7/n6 억지에 가까움")
    hole, shaft = 맞춤.split("/", 1)
    mh, ms = re.fullmatch(r"H(\d)", hole.strip()), re.fullmatch(r"([a-z])(\d)", shaft.strip())
    if not mh or not ms or int(mh.group(1)) not in _IT or int(ms.group(2)) not in _IT:
        return print("구멍은 H와 등급(5~9) 하나, 축은 e f g h k n 중 하나와 등급(5~9)으로 말해 주세요. 예: H7/g6")
    it_h, rng = _it(int(mh.group(1)), d)
    if it_h is None:
        return print("지름은 1mm 넘고 180mm 이하로 말해 주세요.")
    dev = _shaft_dev(ms.group(1), int(ms.group(2)), d, rng)
    if dev is None:
        return print("축 기호는 e f g h k n 만 지원합니다.")
    es, ei = dev
    h_max, h_min = d + it_h / 1000, d
    s_max, s_min = d + es / 1000, d + ei / 1000
    print(f"Ø{d:g} {맞춤} (구간 {rng[0]}~{rng[1]}mm, 단위 mm)")
    print(f"- 구멍: {h_min:.3f} ~ {h_max:.3f}  (+{it_h}μm / 0)")
    print(f"- 축  : {s_min:.3f} ~ {s_max:.3f}  ({es:+d}μm / {ei:+d}μm)")
    loose, tight = h_max - s_min, h_min - s_max
    kind = "헐거운 끼워맞춤" if tight > 0 else "억지 끼워맞춤" if loose < 0 else "중간 끼워맞춤"
    print(f"- 틈: 최대 {loose:+.3f}, 최소 {tight:+.3f} → {kind}")
    print("3D 프린터(FDM)는 이 정밀도가 안 나옵니다. 출력물끼리는 구멍을 0.2~0.4mm 크게(규칙 0.3mm) 잡고 시험 조각으로 맞춰 보세요.")
    print("값은 ISO 286 식으로 어림한 것입니다. 제출·가공용은 KS B 0401 표 원문으로 확인하세요. " + REF)


# ------------------------------------------------------------------ stack
def cmd_stack(*항목):
    """stack 10±0.1 -4±0.05 … — 공차 쌓기(최악 경우·제곱합). '-'는 빼는 치수."""
    if not 항목:
        return print("쓰는 법: stack 치수±공차 …   예: stack 50±0.2 -20±0.1 -28±0.1   (앞에 -를 붙이면 틈에서 빼는 치수)")
    total, worst, sq = 0.0, 0.0, 0.0
    for it in 항목:
        m = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*(?:[±+]\s*/?-?\s*(\d+(?:\.\d+)?))?\s*", it.replace("+-", "±"))
        if not m:
            return print(f"'{it}'을 읽지 못했습니다. 예: 50±0.2")
        v, t = float(m.group(1)), float(m.group(2) or 0)
        total += v
        worst += t
        sq += t * t
        print(f"- {v:+g} ± {t:g}")
    print(f"결과 치수(틈): {total:.3f} mm")
    print(f"최악의 경우 ±{worst:.3f} → {total - worst:.3f} ~ {total + worst:.3f}")
    print(f"통계(제곱합) ±{math.sqrt(sq):.3f} → {total - math.sqrt(sq):.3f} ~ {total + math.sqrt(sq):.3f}")
    if total - worst < 0:
        print("주의: 최악의 경우 틈이 0 아래(부딪힘)가 됩니다. 공차를 줄이거나 틈을 더 주세요.")
    print(REF)


# ------------------------------------------------------------------ gear
def cmd_gear(모듈="", 잇수1="", 잇수2="", *_):
    """gear 모듈 잇수 [잇수2] — 평기어 치수(표준 기어, 압력각 20°)."""
    m, z1 = _num(모듈), _num(잇수1)
    if not m or not z1:
        return print("쓰는 법: gear 모듈 잇수 [맞물릴 잇수]   예: gear 2 20 40   (모듈 2, 20잇수와 40잇수)")
    zs = [z1] + ([_num(잇수2)] if _num(잇수2) else [])
    print(f"표준 평기어, 모듈 {m:g}, 압력각 20° (KS B 1400 계열의 일반식, 원문 확인 필요)")
    for z in zs:
        print(f"- 잇수 {z:g}: 피치원 지름 {m * z:g}, 이끝원 지름 {m * (z + 2):g}, 이뿌리원 지름 {m * (z - 2.5):g}, 이 높이 {2.25 * m:g}, 원주 피치 {math.pi * m:.3f}")
    if len(zs) == 2:
        print(f"- 중심 거리 {m * (zs[0] + zs[1]) / 2:g}mm, 속도비 {zs[1] / zs[0]:.3f}:1 (큰 기어가 {zs[1] / zs[0]:.2f}배 느리게 돕니다)")
        print("  3D 프린트 기어는 중심 거리에 0.2~0.4mm 여유를 더하세요.")
    if min(zs) < 17:
        print("주의: 잇수 17개 미만이면 이뿌리가 파여(언더컷) 약해집니다.")
    print(REF)


# ------------------------------------------------------------------ unit
UNITS = {"mm": 1.0, "밀리": 1.0, "cm": 10.0, "센티": 10.0, "m": 1000.0, "미터": 1000.0, "인치": 25.4, "in": 25.4, "피트": 304.8, "ft": 304.8,
         "자": 303.03, "치": 30.303, "푼": 3.0303, "간": 1818.18, "척": 303.03}
AREA = {"㎡": 1.0, "m2": 1.0, "평": 3.305785, "ft2": 0.092903, "제곱피트": 0.092903}


def cmd_unit(값="", 단위="mm", *_):
    """unit 값 단위 — 길이(mm cm m 인치 피트 자 치 푼 간)와 넓이(평 ㎡) 바꾸기."""
    v = _num(값)
    if v is None:
        return print("쓰는 법: unit 값 단위   예: unit 3 인치   unit 30 평   unit 2.5 자")
    if 단위 in AREA:
        sq = v * AREA[단위]
        return print(f"{v:g}{단위} = {sq:.2f}㎡ = {sq / 3.305785:.2f}평 = {sq / 0.092903:.1f}제곱피트")
    if 단위 not in UNITS:
        return print("단위는 mm cm m 인치 피트 자 치 푼 간 평 ㎡ 중에서 말해 주세요.")
    mm = v * UNITS[단위]
    print(f"{v:g}{단위} = {mm:g}mm = {mm / 10:g}cm = {mm / 1000:g}m = {mm / 25.4:.3f}인치 = {mm / 304.8:.3f}피트 = {mm / 303.03:.3f}자")
    print("도면은 mm로 만듭니다. (인치 화면 크기는 대각선 길이이니 가로·세로는 따로 확인)")


# ------------------------------------------------------------------ measure
def cmd_measure(이름="", 번호1="", 번호2="", *_):
    """measure 이름 번호1 번호2 — build 한 구멍 두 개 사이의 거리(치수 도면 번호)."""
    if not 이름 or not 번호1 or not 번호2:
        return print("쓰는 법: measure 이름 구멍번호 구멍번호   예: measure 벽걸이고리 1 2  (번호는 치수도면.svg의 번호)")
    k = _k()
    try:
        path = k.project(이름)
    except SystemExit as e:
        return print(e.code)
    done = k.versions(path)
    if not done:
        return print("먼저 build 하세요.")
    holes = json.loads((done[-1] / "info.json").read_text(encoding="utf-8")).get("구멍") or []
    by = {h["번호"]: h for h in holes}
    try:
        a, b = by[int(번호1)], by[int(번호2)]
    except (KeyError, ValueError):
        return print(f"구멍 번호가 없습니다. 있는 번호: {sorted(by) or '구멍이 없습니다'}")
    axes = [k_ for k_ in "xyz" if k_ in a and k_ in b]
    if not axes:
        return print("두 구멍이 서로 다른 면에 있어 바로 거리를 잴 수 없습니다.")
    diff = {ax: b[ax] - a[ax] for ax in axes}
    dist = math.sqrt(sum(v * v for v in diff.values()))
    print(f"구멍 {번호1}(Ø{a['지름_mm']}, {a['면']}) ↔ 구멍 {번호2}(Ø{b['지름_mm']}, {b['면']})")
    print("- " + ", ".join(f"{ax} 방향 {abs(v):g}mm" for ax, v in diff.items()) + f" → 중심 사이 {dist:.2f}mm")
    gap = dist - (a["지름_mm"] + b["지름_mm"]) / 2
    print(f"- 구멍 가장자리 사이 {gap:.2f}mm" + (" (1.2mm 미만이면 사이 벽이 얇습니다)" if len(axes) == 2 and gap < 1.2 else ""))
    print(REF)


# ------------------------------------------------------------------ bolt
# 나사별 (통과구멍, 머리 구멍 지름, 머리 구멍 깊이, 탭 밑구멍, 열삽입 구멍) mm. 보통 알려진 값, 원문(ISO 273·4762) 확인 필요.
BOLT = {"M2": (2.4, 4.5, 2.2, 1.6, 3.2), "M2.5": (2.9, 5.5, 2.8, 2.05, 3.6), "M3": (3.4, 6.5, 3.4, 2.5, 4.0), "M4": (4.5, 8.0, 4.4, 3.3, 5.6),
        "M5": (5.5, 10.0, 5.4, 4.2, 6.4), "M6": (6.6, 11.0, 6.5, 5.0, 8.0), "M8": (9.0, 15.0, 8.6, 6.8, 10.0), "M10": (11.0, 18.0, 10.8, 8.5, 12.0)}


def cmd_bolt(나사="", *_):
    """bolt M4 — 통과 구멍·머리 묻는 구멍·탭 밑구멍·열삽입 구멍 치수."""
    key = 나사.upper().replace("엠", "M")
    if key not in BOLT:
        return print("쓰는 법: bolt 나사   예: bolt M4   (지원: " + " ".join(BOLT) + ")")
    t, cb, cd, tap, ins = BOLT[key]
    print(f"{key} 구멍 치수 (mm)")
    print(f"- 통과 구멍(볼트가 헐겁게 지나감) Ø{t}  → 3D 출력은 Ø{t + 0.2:.1f} 권장")
    print(f"- 머리 묻는 구멍(육각 구멍 볼트): Ø{cb} 깊이 {cd}  → 출력은 Ø{cb + 0.3:.1f}")
    print(f"- 탭 밑구멍(나사산 직접 내기): Ø{tap}  (플라스틱에 직접 조이면 약해 반복 조립엔 부적합)")
    print(f"- 열삽입 너트 구멍(인두로 박는 황동 너트): Ø{ins} 안팎 (너트 규격표 확인)")
    print("model.py에서는 도우미의 나사 구멍 함수를 쓰면 됩니다. 값은 흔한 표 기준이니 쓰는 볼트로 시험 조각을 뽑아 맞춰 보세요. " + REF)


# ------------------------------------------------------------------ grid / pcd
def cmd_grid(가로="", 세로="", 개수x="", 개수y="", 여백="0", *_):
    """grid 가로 세로 개수x 개수y [여백] — 판 위에 구멍을 격자로 놓을 때 중심 좌표."""
    try:
        w, h, nx, ny, m = float(가로), float(세로), int(개수x), int(개수y), float(여백 or 0)
    except ValueError:
        return print("쓰는 법: grid 가로 세로 개수x 개수y [여백]   예: grid 100 60 4 3 10   (여백은 가장자리에서 첫 구멍 중심까지)")
    if nx < 1 or ny < 1:
        return print("개수는 1 이상이어야 합니다.")
    dx = (w - 2 * m) / (nx - 1) if nx > 1 else 0
    dy = (h - 2 * m) / (ny - 1) if ny > 1 else 0
    print(f"{w:g}×{h:g}mm 판, {nx}×{ny}={nx * ny}개, 간격 x {dx:.2f}mm · y {dy:.2f}mm, 가장자리 여백 {m:g}mm")
    rows = []
    for j in range(ny):
        rows.append(", ".join(f"({m + i * dx:.1f},{m + j * dy:.1f})" for i in range(nx)))
    print("좌표(왼쪽 아래 모서리 기준 x,y mm), 아래 줄부터:")
    for r in rows:
        print("  " + r)
    print("가운데 기준으로 쓰려면 x에서 가로/2, y에서 세로/2를 빼세요. " + REF)


def cmd_pcd(지름="", 개수="", 시작각="0", *_):
    """pcd 지름 개수 [시작각] — 원 위에 같은 간격으로 놓는 구멍 좌표(볼트 원, 플랜지)."""
    try:
        d, n, a0 = float(지름), int(개수), float(시작각 or 0)
    except ValueError:
        return print("쓰는 법: pcd 원지름 개수 [시작각도]   예: pcd 60 6   (지름 60mm 원 위 6개)")
    if n < 1:
        return print("개수는 1 이상이어야 합니다.")
    r = d / 2
    print(f"원 지름(PCD) {d:g}mm, {n}개, {360 / n:.2f}° 간격, 시작 {a0:g}° (오른쪽=0°, 반시계)")
    for i in range(n):
        a = math.radians(a0 + 360 * i / n)
        print(f"- {i + 1}번 {a0 + 360 * i / n:.1f}°: ({r * math.cos(a):.2f}, {r * math.sin(a):.2f})")
    if n > 1:
        print(f"이웃 구멍 중심 거리 {2 * r * math.sin(math.pi / n):.2f}mm. 좌표는 원 가운데가 (0,0). " + REF)


# ------------------------------------------------------------------ cutlist
def cmd_cutlist(판="", *부품):
    """cutlist 1220x2440 600x400 600x400x2 … — 판재 재단 배치(톱날 두께 3mm)와 재단도 SVG."""
    def parse(t):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)(?:\s*[x×*]\s*(\d+))?\s*", t)
        return (float(m.group(1)), float(m.group(2)), int(m.group(3) or 1)) if m else None
    sheet = parse(판) if 판 else None
    if not sheet or not 부품:
        return print("쓰는 법: cutlist 판가로x판세로 부품가로x부품세로[x개수] …   예: cutlist 1220x2440 600x400x4 300x300x2\n톱날 두께는 3mm로 잡고, 결을 신경 쓰지 않고 돌려 놓을 수 있다고 가정합니다.")
    W, H, _ = sheet
    kerf = 3.0
    items = []
    for t in 부품:
        p = parse(t)
        if not p:
            return print(f"'{t}'을 읽지 못했습니다. 예: 600x400x2")
        a, b, n = p
        if max(a, b) > max(W, H) or min(a, b) > min(W, H):
            return print(f"{t}는 판({W:g}×{H:g})보다 큽니다.")
        items += [(max(a, b), min(a, b)) for _ in range(n)]
    items.sort(key=lambda x: (-x[1], -x[0]))
    sheets = []  # 각 판: 줄(shelf) 목록 [y, 줄높이, 쓴 가로], 놓인 조각 [(x,y,w,h)]
    for (a, b) in items:
        placed = False
        for sh in sheets:
            for shelf in sh["shelves"]:
                for (pw, ph) in ((a, b), (b, a)):
                    if ph <= shelf["h"] and shelf["used"] + pw <= W:
                        sh["pieces"].append((shelf["used"], shelf["y"], pw, ph))
                        shelf["used"] += pw + kerf
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break
            ytop = sum(s["h"] + kerf for s in sh["shelves"])
            for (pw, ph) in ((a, b), (b, a)):
                if ytop + ph <= H and pw <= W:
                    sh["shelves"].append({"y": ytop, "h": ph, "used": pw + kerf})
                    sh["pieces"].append((0, ytop, pw, ph))
                    placed = True
                    break
            if placed:
                break
        if not placed:
            pw, ph = (a, b) if a <= W and b <= H else (b, a)
            sheets.append({"shelves": [{"y": 0, "h": ph, "used": pw + kerf}], "pieces": [(0, 0, pw, ph)]})
    area = sum(a * b for a, b in items)
    total = len(sheets) * W * H
    print(f"판 {W:g}×{H:g}mm, 부품 {len(items)}개 → 판 {len(sheets)}장 필요 (톱날 {kerf:g}mm 가정)")
    print(f"부품 넓이 합 {area / 1e6:.2f}㎡, 판 넓이 {total / 1e6:.2f}㎡, 버리는 부분 {100 * (1 - area / total):.1f}%")
    k = _k()
    out = k.ROOT / "projects"
    out.mkdir(exist_ok=True)
    gap = 40
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {(W + gap) * len(sheets):.0f} {H + 60:.0f}" width="{min(1600, 360 * len(sheets))}">',
           '<rect width="100%" height="100%" fill="#fff"/>']
    for i, sh in enumerate(sheets):
        ox = i * (W + gap)
        svg.append(f'<rect x="{ox}" y="40" width="{W}" height="{H}" fill="#f4efe6" stroke="#333" stroke-width="3"/>')
        svg.append(f'<text x="{ox}" y="30" font-size="28" font-family="Malgun Gothic">{i + 1}번 판 · {W:g}×{H:g}</text>')
        for (x, y, w, h) in sh["pieces"]:
            svg.append(f'<rect x="{ox + x}" y="{40 + y}" width="{w}" height="{h}" fill="#cfe3ff" stroke="#145" stroke-width="2"/>')
            svg.append(f'<text x="{ox + x + w / 2}" y="{40 + y + h / 2}" font-size="{max(14, min(w, h) / 6):.0f}" text-anchor="middle" font-family="Malgun Gothic">{w:g}×{h:g}</text>')
        print(f"- {i + 1}번 판: {len(sh['pieces'])}조각 " + ", ".join(f"{w:g}×{h:g}" for _, _, w, h in sh["pieces"]))
    svg.append("</svg>")
    (out / "재단도.svg").write_text("".join(svg), encoding="utf-8")
    print(f"재단도: {out / '재단도.svg'}")
    print("줄 단위로 놓는 간단한 방법이라 최적은 아닙니다(더 아끼려면 재단 프로그램 확인). 결·두께·판 가장자리 손상은 반영하지 않았습니다. " + REF)


# ------------------------------------------------------------------ expand
CTE = {"PLA": 68, "PETG": 60, "ABS": 90, "ASA": 95, "나일론": 80, "아크릴": 70, "알루미늄": 23, "강철": 12, "스테인리스": 17, "황동": 19, "구리": 17}  # 1e-6/K, 흔한 값
SHRINK = {"PLA": 0.3, "PETG": 0.4, "ABS": 0.7, "ASA": 0.6, "나일론": 1.5}  # 출력 후 수축 %, 흔한 값(가정)


def cmd_expand(길이="", 재료="PLA", 온도차="30", *_):
    """expand 길이 재료 온도차 — 온도가 바뀔 때 늘어나는 길이와 출력 수축 보정."""
    L, dT = _num(길이), _num(온도차)
    if L is None or dT is None:
        return print("쓰는 법: expand 길이mm 재료 온도차   예: expand 200 PLA 40   (자동차 안 여름 같은 곳)\n재료: " + " ".join(CTE))
    a = CTE.get(재료)
    if a is None:
        return print(f"재료 '{재료}'를 모릅니다. 가능한 말: " + " ".join(CTE))
    d = L * a * 1e-6 * dT
    print(f"{재료} {L:g}mm가 {dT:g}℃ 변하면 {d:.3f}mm 늘어납니다(열팽창 {a}×10⁻⁶/℃ 가정). 끼움 틈에 이만큼 여유를 더 두세요.")
    if 재료 in SHRINK:
        s = SHRINK[재료]
        print(f"출력 수축: {재료}는 식으면서 약 {s}% 줄 수 있어 {L:g}mm가 {L * s / 100:.2f}mm 짧아질 수 있습니다(프린터·온도마다 다름). 꼭 맞아야 하면 시험 조각을 재서 크기를 {100 + s:.1f}%로 키워 보세요.")
    print(REF)


# ------------------------------------------------------------------ bend
def cmd_bend(두께="", 각도="", 안쪽반지름="", 바깥1="", 바깥2="", K="0.33", *_):
    """bend 두께 각도 안쪽R 바깥치수1 바깥치수2 [K] — 판금 굽힘 전개 길이."""
    try:
        t, ang, r, a, b, k = (float(x) for x in (두께, 각도, 안쪽반지름, 바깥1, 바깥2, K or 0.33))
    except ValueError:
        return print("쓰는 법: bend 두께 굽힘각도 안쪽반지름 바깥치수1 바깥치수2 [K계수]   예: bend 2 90 2 30 40   (2T 판을 90°로 접어 겉 치수 30·40)\nK 계수는 보통 0.33~0.5(재료·금형마다 다름)")
    th = math.radians(ang)
    ba = th * (r + k * t)
    ossb = math.tan(th / 2) * (r + t)
    bd = 2 * ossb - ba
    print(f"판금 {t:g}T, 굽힘 {ang:g}°, 안쪽 R{r:g}, K={k:g}")
    print(f"- 굽힘 허용(BA, 중립면 호 길이) {ba:.3f}mm")
    print(f"- 굽힘 공제(BD) {bd:.3f}mm")
    print(f"- 펼친 길이 = {a:g} + {b:g} − {bd:.3f} = {a + b - bd:.2f}mm")
    print("K 계수와 실제 길이는 시험 굽힘으로 확인하세요(스프링백도 있음). " + REF)


# ------------------------------------------------------------------ stock
def cmd_stock(종류="", *값):
    """stock 판|봉|파이프|각파이프 … — 재료 무게(소재 구매·운반 어림)."""
    use = list(값)
    rho, mat = 7.85, "강철"
    for m in list(DENSITY):
        if m in use:
            rho, mat = DENSITY[m], m
            use.remove(m)
    try:
        v = [float(x) for x in use]
    except ValueError:
        v = []
    form = {"판": (3, "가로 세로 두께", lambda a, b, c: a * b * c), "봉": (2, "지름 길이", lambda d, l: math.pi * d * d / 4 * l),
            "파이프": (3, "바깥지름 안지름 길이", lambda d, i, l: math.pi * (d * d - i * i) / 4 * l),
            "각파이프": (4, "가로 세로 두께 길이", lambda a, b, t, l: (a * b - (a - 2 * t) * (b - 2 * t)) * l)}
    if 종류 not in form or len(v) != form[종류][0]:
        return print("쓰는 법: stock 종류 치수… [재료]   (mm, 재료 기본 강철)\n  stock 판 300 200 3 알루미늄\n  stock 봉 20 1000\n  stock 파이프 30 26 1000 스테인리스\n  stock 각파이프 40 20 2 1000\n재료: " + " ".join(DENSITY))
    vol = form[종류][2](*v)
    print(f"{종류} {' × '.join(f'{x:g}' for x in v)}mm ({form[종류][1]}), {mat} 밀도 {rho} g/cm³ 가정")
    print(f"- 부피 {vol / 1000:.1f} cm³, 무게 {vol / 1000 * rho:.1f} g ({vol / 1000 * rho / 1000:.2f} kg)")
    print("가격은 어림하지 않습니다(업체 단가 확인). " + REF)


# ------------------------------------------------------------------ taper
def cmd_taper(*값):
    """taper 큰지름 작은지름 길이 — 원뿔(테이퍼) 각도·구배."""
    try:
        D, d, L = (float(x) for x in 값[:3])
    except ValueError:
        D = None
    if D is None or len(값) < 3 or L <= 0:
        return print("쓰는 법: taper 큰지름 작은지름 길이   예: taper 20 10 50   (지름이 20에서 10으로 줄어드는 길이 50)")
    half = math.degrees(math.atan((D - d) / 2 / L))
    ratio = (D - d) / L
    print(f"테이퍼: 반각 {half:.3f}°, 전체 각 {2 * half:.3f}°, 구배(지름 변화/길이) 1:{1 / ratio:.2f} = {ratio * 100:.2f}%" if ratio else "지름이 같아 테이퍼가 아닙니다.")
    print("출력 때 45° 넘게 벌어지는 면은 받침이 필요합니다. " + REF)


# ------------------------------------------------------------------ matcompare
def cmd_matcompare(이름="", *_):
    """matcompare 이름 — 같은 모양을 여러 재료로 만들면 무게가 얼마인지 한 번에."""
    if not 이름:
        return print("쓰는 법: matcompare 이름   예: matcompare 상자")
    got = _step(이름)
    if not got:
        return
    v = got[2].volume / 1000
    print(f"{이름} 부피 {v:.2f} cm³ (속이 꽉 찬 것으로 계산)")
    for m, r in sorted(DENSITY.items(), key=lambda x: x[1]):
        print(f"- {m:<6} {v * r:9.1f} g")
    print(REF)


# ------------------------------------------------------------------ inertia
def cmd_inertia(종류="", *값):
    """inertia 사각|원|파이프|각파이프 치수… — 단면적·단면 2차모멘트·단면계수(휨 계산용)."""
    try:
        v = [float(x) for x in 값]
    except ValueError:
        v = []
    f = {"사각": (2, "가로 높이", lambda b, h: (b * h, b * h ** 3 / 12, h / 2)),
         "원": (1, "지름", lambda d: (math.pi * d * d / 4, math.pi * d ** 4 / 64, d / 2)),
         "파이프": (2, "바깥지름 안지름", lambda D, d: (math.pi * (D * D - d * d) / 4, math.pi * (D ** 4 - d ** 4) / 64, D / 2)),
         "각파이프": (3, "가로 높이 두께", lambda b, h, t: (b * h - (b - 2 * t) * (h - 2 * t), (b * h ** 3 - (b - 2 * t) * (h - 2 * t) ** 3) / 12, h / 2))}
    if 종류 not in f or len(v) != f[종류][0]:
        return print("쓰는 법: inertia 종류 치수… (mm, 사각은 높이가 힘을 받는 방향)\n  inertia 사각 20 5\n  inertia 원 10\n  inertia 파이프 30 26\n  inertia 각파이프 40 20 2")
    A, I, c = f[종류][2](*v)
    print(f"{종류} {' × '.join(f'{x:g}' for x in v)}mm ({f[종류][1]})")
    print(f"- 단면적 {A:.1f} mm²")
    print(f"- 단면 2차모멘트 I = {I:.1f} mm⁴ (클수록 안 휨. 높이가 2배면 8배)")
    print(f"- 단면계수 Z = {I / c:.1f} mm³")
    print("처짐·여유는 model.py의 ARM과 calc 명령이 계산합니다. " + REF)


# ------------------------------------------------------------------ slope
def cmd_slope(높이="", 길이="", *_):
    """slope 높이 수평길이 — 경사(각도·퍼센트·1:n)."""
    h, l = _num(높이), _num(길이)
    if h is None or l is None or l == 0:
        return print("쓰는 법: slope 높이 수평길이   예: slope 150 1800   (같은 단위면 됩니다)")
    print(f"경사 {math.degrees(math.atan(h / l)):.2f}°, {h / l * 100:.1f}%, 1:{l / h:.1f}" if h else "높이가 0이라 평평합니다.")
    print("경사로·계단·지붕 기준은 법령마다 다르니 해당 조문을 확인하세요. 3D 출력은 수평에서 45° 넘게 기운 아래면에 받침이 필요합니다. " + REF)


# ------------------------------------------------------------------ arc
def cmd_arc(*값):
    """arc 반지름 현길이 — 원호의 중심각·호 길이·높이(활꼴)."""
    try:
        r, c = (float(x) for x in 값[:2])
    except ValueError:
        r = None
    if r is None or len(값) < 2 or r <= 0 or c <= 0 or c > 2 * r:
        return print("쓰는 법: arc 반지름 현길이   예: arc 50 80   (현 = 호의 양 끝을 잇는 직선, 지름보다 짧아야 함)")
    th = 2 * math.asin(c / (2 * r))
    print(f"중심각 {math.degrees(th):.2f}°, 호 길이 {r * th:.2f}mm, 현 {c:g}mm")
    print(f"활꼴 높이(현에서 호 꼭대기까지) {r - math.sqrt(r * r - c * c / 4):.2f}mm")
    print(REF)


# ------------------------------------------------------------------ spring
def cmd_spring(선지름="", 평균지름="", 감김수="", 재료="강철", *_):
    """spring 선지름 평균지름 유효감김수 [재료] — 코일 스프링 상수 어림."""
    d, D, n = _num(선지름), _num(평균지름), _num(감김수)
    G = {"강철": 79300, "스테인리스": 69000, "황동": 39000, "구리": 44000}.get(재료)
    if None in (d, D, n) or G is None or d <= 0 or n <= 0:
        return print("쓰는 법: spring 선지름 평균지름 유효감김수 [강철|스테인리스|황동|구리]   예: spring 1 10 8   (mm)")
    k = G * d ** 4 / (8 * D ** 3 * n)
    print(f"스프링 상수 k = {k:.3f} N/mm (1mm 누를 때 {k:.2f}N ≈ {k / 9.81 * 1000:.0f}g힘), 전단탄성계수 {G} MPa 가정")
    print(f"스프링 지수 D/d = {D / d:.1f} ({'보통 4~12가 만들기 좋음' if 4 <= D / d <= 12 else '범위 밖이라 감기 어렵거나 약함'})")
    print("압축 코일 스프링 기본식입니다. 한계 하중·피로는 계산하지 않습니다. 3D 출력 플라스틱 스프링은 값이 크게 다릅니다. " + REF)


# ------------------------------------------------------------------ torque
AS = {"M3": 5.03, "M4": 8.78, "M5": 14.2, "M6": 20.1, "M8": 36.6, "M10": 58.0, "M12": 84.3, "M16": 157.0}  # 유효 단면적 mm²
PROOF = {"4.8": 310, "8.8": 580, "10.9": 830, "12.9": 970}  # 보증 응력 MPa


def cmd_torque(나사="", 등급="8.8", *_):
    """torque M6 [8.8] — 강철 볼트 조임 토크 어림(축력 = 보증하중의 75%, 나사 마찰 K=0.2)."""
    key = 나사.upper()
    if key not in AS or 등급 not in PROOF:
        return print("쓰는 법: torque 나사 [등급]   예: torque M6 8.8   (나사: " + " ".join(AS) + " / 등급: " + " ".join(PROOF) + ")")
    d = float(key[1:])
    F = 0.75 * PROOF[등급] * AS[key]
    T = 0.2 * d * F / 1000
    print(f"{key} 강도 {등급}: 조임 힘(축력) 약 {F / 1000:.2f} kN, 조임 토크 약 {T:.1f} N·m ({T * 10.2:.0f} kgf·cm)")
    print("윤활·도금·재질에 따라 ±30% 이상 달라집니다. 플라스틱·알루미늄에 박은 나사는 이 값으로 조이면 나사산이 뭉개지니 훨씬 약하게. " + REF)


# ------------------------------------------------------------------ polyarea
def cmd_polyarea(*점):
    """polyarea x,y x,y x,y … — 꼭짓점 좌표로 넓이·둘레·무게중심(대지·판 모양)."""
    try:
        pts = [tuple(float(t) for t in p.split(",")) for p in 점]
        assert len(pts) >= 3 and all(len(p) == 2 for p in pts)
    except (ValueError, AssertionError):
        return print("쓰는 법: polyarea x,y x,y x,y …   예: polyarea 0,0 10,0 10,5 0,5   (꼭짓점을 순서대로, 단위는 아무거나)")
    a = cx = cy = per = 0.0
    for i, (x1, y1) in enumerate(pts):
        x2, y2 = pts[(i + 1) % len(pts)]
        cr = x1 * y2 - x2 * y1
        a += cr
        cx += (x1 + x2) * cr
        cy += (y1 + y2) * cr
        per += math.hypot(x2 - x1, y2 - y1)
    area = a / 2
    if area == 0:
        return print("점이 한 줄로 놓여 넓이가 0입니다.")
    print(f"꼭짓점 {len(pts)}개, 넓이 {abs(area):g}, 둘레 {per:.3f}, 무게중심 ({cx / (6 * area):.3f}, {cy / (6 * area):.3f})")
    print("m 좌표면 ㎡, 평으로는 unit 명령(`unit 값 ㎡`)을 쓰세요. 선이 서로 꼬이면 값이 틀립니다. " + REF)


# ------------------------------------------------------------------ gentol
_GT = [(3, "f", .05, "m", .1, "c", .2), (6, "f", .05, "m", .1, "c", .3), (30, "f", .1, "m", .2, "c", .5),
       (120, "f", .15, "m", .3, "c", .8), (400, "f", .2, "m", .5, "c", 1.2), (1000, "f", .3, "m", .8, "c", 2.0),
       (2000, "f", .5, "m", 1.2, "c", 3.0), (4000, None, None, "m", 2.0, "c", 4.0)]


def cmd_gentol(치수="", 등급="m", *_):
    """gentol 치수 [f|m|c] — 공차 표시 없는 치수의 일반공차(ISO 2768-1 계열) 어림."""
    v = _num(치수)
    g = 등급.lower()
    if v is None or g not in ("f", "m", "c") or not 0.5 <= v <= 4000:
        return print("쓰는 법: gentol 치수 [f|m|c]   예: gentol 50 m   (길이 치수 0.5~4000mm, f=정밀 m=보통 c=거친)")
    for row in _GT:
        if v <= row[0]:
            t = row[{"f": 2, "m": 4, "c": 6}[g]]
            break
    if t is None:
        return print("이 구간에는 정밀(f) 등급 값이 없습니다. m 또는 c를 쓰세요.")
    print(f"{v:g}mm, 일반공차 {g}급: ±{t:g}mm → {v - t:.3f} ~ {v + t:.3f}")
    print("KS B ISO 2768-1 계열의 길이 치수 표 값입니다(각도·모따기 값은 따로). 3D 출력은 ±0.2~0.3mm 맞추기도 어려울 수 있어 도면정보의 '공차'에 실제로 쓸 값을 적으세요. 현행 KS 원문 확인 필요. " + REF)


# ------------------------------------------------------------------ paper
def cmd_paper(*값):
    """paper 가로 세로 높이 — 3면도가 들어가는 가장 작은 용지와 척도(제도 양식 계산과 같음)."""
    try:
        v = [float(x) for x in 값]
        assert len(v) == 3 and min(v) > 0
    except (ValueError, AssertionError):
        return print("쓰는 법: paper 가로 세로 높이 (mm)   예: paper 200 120 80")
    from 명령_양식 import choose
    paper, pw, ph, n, d = choose(tuple(v))
    print(f"전체 {v[0]:g}×{v[1]:g}×{v[2]:g}mm → {paper} 가로({pw}×{ph}mm), 척도 {n}:{d}")
    print("도면_KS.svg가 같은 기준으로 용지·척도를 고릅니다. 바꾸려면 model.py의 도면정보에 '용지'·'척도'를 적으세요. 일반적인 양식이며 현행 KS A 0106(제도 용지)·KS A 0005(척도) 원문 확인 필요. " + REF)


# ------------------------------------------------------------------ tri
def cmd_tri(*값):
    """tri a b c — 세 변으로 삼각형의 각도, tri a b 각° — 두 변과 사이각으로 나머지."""
    try:
        if len(값) == 3 and 값[2].endswith(("°", "도")):
            a, b = float(값[0]), float(값[1])
            C = math.radians(float(값[2][:-1]))
            c = math.sqrt(a * a + b * b - 2 * a * b * math.cos(C))
        else:
            a, b, c = (float(x) for x in 값)
        assert len(값) == 3 and min(a, b, c) > 0 and a + b > c and a + c > b and b + c > a
    except (ValueError, AssertionError):
        return print("쓰는 법: tri 3 4 5 (세 변)  또는  tri 3 4 90° (두 변과 그 사이각)   — 삼각형이 만들어지는 길이여야 합니다")
    A = math.degrees(math.acos((b * b + c * c - a * a) / (2 * b * c)))
    B = math.degrees(math.acos((a * a + c * c - b * b) / (2 * a * c)))
    C2 = 180 - A - B
    s = (a + b + c) / 2
    area = math.sqrt(s * (s - a) * (s - b) * (s - c))
    print(f"변 {a:.3f}, {b:.3f}, {c:.3f} / 각 {A:.2f}°, {B:.2f}°, {C2:.2f}° (각 A는 변 a의 맞은편)")
    print(f"넓이 {area:.3f}, 둘레 {2 * s:.3f}")
    print(REF)


# ------------------------------------------------------------------ circ3
def cmd_circ3(*점):
    """circ3 x,y x,y x,y — 세 점을 지나는 원의 중심·반지름."""
    try:
        (x1, y1), (x2, y2), (x3, y3) = [tuple(float(t) for t in p.split(",")) for p in 점]
    except ValueError:
        return print("쓰는 법: circ3 x,y x,y x,y   예: circ3 0,0 10,0 0,10")
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return print("세 점이 한 줄 위에 있어 원이 없습니다.")
    ux = ((x1 ** 2 + y1 ** 2) * (y2 - y3) + (x2 ** 2 + y2 ** 2) * (y3 - y1) + (x3 ** 2 + y3 ** 2) * (y1 - y2)) / d
    uy = ((x1 ** 2 + y1 ** 2) * (x3 - x2) + (x2 ** 2 + y2 ** 2) * (x1 - x3) + (x3 ** 2 + y3 ** 2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    print(f"중심 ({ux:.3f}, {uy:.3f}), 반지름 {r:.3f}, 지름 {2 * r:.3f}")
    print("측정한 점으로 호의 반지름을 알아낼 때 쓰세요. " + REF)


# ------------------------------------------------------------------ snap
_STRAIN = {"PLA": 2.0, "PETG": 4.0, "ABS": 2.5, "ASA": 2.5, "나일론": 5.0, "TPU": 20.0}


def cmd_snap(길이="", 두께="", 변위="", 재료="PETG", *_):
    """snap 길이 두께 변위 [재료] — 걸쇠(스냅핏) 팔을 휘게 할 때 변형률 점검."""
    L, t, y = _num(길이), _num(두께), _num(변위)
    if None in (L, t, y) or min(L, t, y) <= 0 or 재료.upper() not in {k.upper() for k in _STRAIN}:
        return print("쓰는 법: snap 팔길이 팔두께 휘는거리 [PLA|PETG|ABS|ASA|나일론|TPU]   예: snap 12 1.6 1.0 PETG (mm)")
    key = next(k for k in _STRAIN if k.upper() == 재료.upper())
    eps = 1.5 * t * y / L ** 2 * 100
    lim = _STRAIN[key]
    ok = eps <= lim
    print(f"한쪽이 고정된 직사각 팔: 변형률 ε = 1.5·두께·변위/길이² = {eps:.2f}%  ({key} 어림 한계 {lim:g}%)")
    print("→ " + ("한계 안입니다. 그래도 반복해서 끼우면 피로로 부러질 수 있어 시험 출력이 필요합니다." if ok else
                  f"한계를 넘습니다. 팔을 길게(현재의 {math.sqrt(eps / lim):.2f}배 이상) 하거나 얇게, 변위를 줄이세요."))
    print("적층 방향에 수직으로 휘면 층 사이가 갈라지기 쉬우니 출력 방향도 고려하세요. 한계값은 흔한 어림이며 프린터·온도마다 다릅니다. " + REF)


# ------------------------------------------------------------------ clearance
def cmd_clearance(*_):
    """clearance — 3D 프린트(FDM) 끼움 틈 어림표."""
    print("3D 프린트(FDM, 0.4mm 노즐) 한쪽 면 기준 끼움 틈 어림 (구멍을 키우거나 축을 줄임)")
    for k, v, d in (("움직이는 헐거운 끼움", "0.4~0.5", "손으로 돌리거나 미끄러지는 부품"),
                    ("미끄럼 끼움(기본)", "0.3", "이 도구의 기본값, 뚜껑·서랍"),
                    ("꼭 맞는 끼움", "0.15~0.2", "빼려면 힘이 드는 정도, 시험 조각 필수"),
                    ("눌러 끼우는 압입", "0.05~0.1", "플라스틱이 늘어나 조여짐, 반복 조립 불가"),
                    ("볼트가 지나가는 구멍", "+0.2~0.3(지름)", "작은 구멍은 출력 때 더 줄어듦: bolt 명령 참고"),
                    ("수평 구멍 지름 보정", "+0.1~0.3(지름)", "작은 구멍일수록 많이 줄어듦")):
        print(f"- {k}: {v}mm — {d}")
    print("프린터·재료·온도마다 다르니 `TEST`로 시험 조각을 먼저 뽑아 맞추세요. " + REF)


# ------------------------------------------------------------------ beam
_E = {"PLA": 3500, "PETG": 2100, "ABS": 2200, "나일론": 1700, "알루미늄": 69000, "강철": 200000, "스테인리스": 193000, "소나무": 9000, "합판": 7000, "아크릴": 3000}  # MPa 어림


def cmd_beam(받침="", 길이="", 폭="", 높이="", 하중N="", 재료="PLA", *_):
    """beam 한쪽|양쪽 길이 폭 높이 하중N [재료] — 직사각 단면 보에 끝(가운데) 점하중이 걸릴 때 처짐·응력."""
    L, b, h, P = _num(길이), _num(폭), _num(높이), _num(하중N)
    키 = next((k for k in _E if k.upper() == 재료.upper()), None)
    if 받침 not in ("한쪽", "양쪽") or None in (L, b, h, P) or min(L, b, h) <= 0 or 키 is None:
        return print("쓰는 법: beam 한쪽|양쪽 길이 폭 높이 하중N [재료]   예: beam 한쪽 100 20 3 5 PLA   (mm, 하중은 N: 1kg≈9.8N)\n  한쪽=한 끝만 고정, 끝에 하중 / 양쪽=양 끝을 받치고 가운데에 하중. 재료: " + " ".join(_E))
    E = _E[키]
    I = b * h ** 3 / 12
    if 받침 == "한쪽":
        d, M = P * L ** 3 / (3 * E * I), P * L
    else:
        d, M = P * L ** 3 / (48 * E * I), P * L / 4
    sig = M * (h / 2) / I
    print(f"{받침} 받침, {L:g}×{b:g}×{h:g}mm {키}(E={E} MPa 어림), 하중 {P:g}N ≈ {P / 9.81 * 1000:.0f}g")
    print(f"- 처짐 약 {d:.2f}mm (길이의 1/{L / d:.0f})" if d > 0 else "- 처짐 거의 없음")
    print(f"- 가장 큰 휨 응력 약 {sig:.1f} MPa")
    print("3D 출력물은 층 방향·채움에 따라 강도가 절반 이하일 수 있고 오래 걸어 두면 늘어집니다. 안전 여유 계산은 ARM·calc 명령도 보세요. " + REF)


# ------------------------------------------------------------------ thread
_PITCH = {"M2": (0.4, None), "M2.5": (0.45, None), "M3": (0.5, 0.35), "M4": (0.7, 0.5), "M5": (0.8, 0.5), "M6": (1.0, 0.75),
          "M8": (1.25, 1.0), "M10": (1.5, 1.25), "M12": (1.75, 1.5), "M16": (2.0, 1.5)}


def cmd_thread(나사="", *_):
    """thread M8 — 미터 나사의 피치(보통·가는), 작은지름 어림."""
    k = 나사.upper()
    if k not in _PITCH:
        return print("쓰는 법: thread 나사   예: thread M8   (" + " ".join(_PITCH) + ")")
    d = float(k[1:])
    c, f = _PITCH[k]
    print(f"{k}: 보통나사 피치 {c}mm" + (f", 가는나사 피치 {f}mm" if f else "") + f" (호칭 {k}x{c})")
    print(f"- 암나사 밑구멍(탭 지름) 약 {d - c:.2f}mm, 나사산 높이 약 {0.6134 * c:.2f}mm")
    print("3D 출력으로 직접 낸 나사는 피치 1.0 이상(M6↑)이 비교적 잘 됩니다. 작은 나사는 열삽입 너트를 권합니다(bolt 명령). 값은 ISO 261 계열의 흔한 표를 따른 것이며 KS B 0201 원문 확인 필요. " + REF)


# ------------------------------------------------------------------ volume
def cmd_volume(종류="", *값):
    """volume 원통 지름 높이 | 상자 가로 세로 높이 | 구 지름 — 용량(리터)과 겉넓이."""
    try:
        v = [float(x) for x in 값]
    except ValueError:
        v = []
    f = {"원통": (2, lambda d, h: (math.pi * d * d / 4 * h, math.pi * d * h + math.pi * d * d / 2)),
         "상자": (3, lambda a, b, c: (a * b * c, 2 * (a * b + b * c + a * c))),
         "구": (1, lambda d: (math.pi * d ** 3 / 6, math.pi * d * d))}
    if 종류 not in f or len(v) != f[종류][0] or min(v, default=0) <= 0:
        return print("쓰는 법: volume 원통 지름 높이 / volume 상자 가로 세로 높이 / volume 구 지름   (mm)\n  예: volume 원통 100 200")
    vol, area = f[종류][1](*v)
    print(f"{종류} {' × '.join(f'{x:g}' for x in v)}mm: 부피 {vol / 1000:.2f} cm³ = {vol / 1e6:.3f} L, 겉넓이 {area / 100:.1f} cm²")
    print("속이 빈 통이면 안쪽 치수로 넣으세요(벽 두께만큼 줄어듭니다). " + REF)


# ------------------------------------------------------------------ rpm
def cmd_rpm(지름="", 속도="", *_):
    """rpm 지름mm 절삭속도m/min — 선반·밀링·드릴 회전수 n = 1000·v/(π·d)."""
    d, v = _num(지름), _num(속도)
    if not d or not v or d <= 0 or v <= 0:
        return print("쓰는 법: rpm 지름mm 절삭속도(m/min)   예: rpm 20 100\n  절삭속도 어림(공구 설명서가 우선): 알루미늄 100~300, 연강 25~40(고속도강), 아크릴·플라스틱 50~150, 목재 300~1000")
    n = 1000 * v / (math.pi * d)
    print(f"지름 {d:g}mm, 절삭속도 {v:g}m/min → 회전수 약 {n:.0f} rpm")
    print("절삭속도는 재료·공구에 따라 크게 다릅니다. 기계 최대 회전수를 넘으면 그 값으로 맞추세요. " + REF)


# ------------------------------------------------------------------ it (ISO 286 공차 등급)
_IT_RANGE = [(3, "≤3"), (6, "3~6"), (10, "6~10"), (18, "10~18"), (30, "18~30"), (50, "30~50"), (80, "50~80"), (120, "80~120"), (180, "120~180"), (250, "180~250")]
_IT = {6: (6, 8, 9, 11, 13, 16, 19, 22, 25, 29), 7: (10, 12, 15, 18, 21, 25, 30, 35, 40, 46), 8: (14, 18, 22, 27, 33, 39, 46, 54, 63, 72),
       9: (25, 30, 36, 43, 52, 62, 74, 87, 100, 115), 10: (40, 48, 58, 70, 84, 100, 120, 140, 160, 185), 11: (60, 75, 90, 110, 130, 160, 190, 220, 250, 290)}


def cmd_it(치수="", 등급="7", *_):
    """it 25 7 — 치수 구분에서 IT 공차 등급의 공차 폭(µm)."""
    x = _num(치수)
    g = _num(등급)
    g = int(g) if g is not None else None
    if x is None or x <= 0 or x > 250 or g not in _IT:
        return print("쓰는 법: it 치수mm 등급   예: it 25 7   (치수 250mm 이하, 등급 6~11)\n  IT가 작을수록 정밀합니다. 보통 구멍 H7, 축 g6(끼워맞춤은 fit 명령).")
    i = next(k for k, (hi, _) in enumerate(_IT_RANGE) if x <= hi)
    t = _IT[g][i]
    print(f"{x:g}mm (구분 {_IT_RANGE[i][1]}mm), IT{g}: 공차 폭 {t}µm = {t / 1000:.3f}mm")
    print("3D 프린터는 보통 IT12~13(±0.1~0.3mm) 수준이라 IT7 같은 정밀도는 가공이 필요합니다. 값은 ISO 286-1 표를 따른 것이며 KS B 0401 원문 확인 필요. " + REF)


# ------------------------------------------------------------------ chamfer
def cmd_chamfer(크기="", *_):
    """chamfer 1 — 모따기 C1 표기의 뜻(45° 한 변 길이, 빗변)과 제거되는 단면적."""
    c = _num(크기)
    if not c or c <= 0:
        return print("쓰는 법: chamfer 크기mm   예: chamfer 1   (C1 = 45°로 한 변 1mm 깎기)")
    print(f"C{c:g}: 모서리에서 양쪽 {c:g}mm씩 45°로 깎음 → 빗변 {c * math.sqrt(2):.2f}mm, 깎이는 단면 {c * c / 2:.3f}mm²")
    print("R(둥글림)이면 `R" + f"{c:g}` 표기입니다. 3D 출력은 바닥 모서리를 0.4~0.6mm 모따기하면 첫 층 번짐(코끼리 발)이 줄어듭니다. " + REF)


# ------------------------------------------------------------------ rough
_ROUGH = {"모래주조": "12.5~50", "단조": "6.3~25", "밀링": "1.6~6.3", "선삭": "0.8~6.3", "드릴": "3.2~12.5", "연삭": "0.2~1.6",
          "래핑": "0.025~0.4", "레이저컷": "3.2~12.5", "FDM출력": "10~25(층 두께에 따라)", "레진출력": "1~5"}


def cmd_rough(공정="", *_):
    """rough [공정] — 공정별로 흔히 나오는 표면 거칠기 Ra(µm) 어림."""
    if 공정 and 공정 in _ROUGH:
        print(f"{공정}: 보통 Ra {_ROUGH[공정]} µm")
    else:
        print("공정별 흔한 표면 거칠기 Ra (µm):")
        for k, v in _ROUGH.items():
            print(f"- {k}: {v}")
        print("거칠기를 도면에 넣으려면 model.py의 도면정보에 \"거칠기\": \"Ra 6.3\"")
    print("실제 값은 공구·조건에 따라 달라지는 흔한 범위일 뿐입니다. " + REF)


# ------------------------------------------------------------------ partlist
def cmd_partlist(*항목):
    """partlist 이름:수량:재질 … — 부품표(번호·품명·수량·재질) 표와 총 수량."""
    rows = []
    for t in 항목:
        a = t.split(":")
        if not a[0]:
            continue
        q = _num(a[1]) if len(a) > 1 else 1
        rows.append((a[0], int(q) if q and q > 0 else 1, a[2] if len(a) > 2 else "-"))
    if not rows:
        return print("쓰는 법: partlist 이름:수량:재질 …   예: partlist 몸통:1:PLA 뚜껑:1:PLA 볼트M3:4:강철\n  도면의 부품번호(풍선) 번호가 이 표의 번호와 같게 쓰세요.")
    print("번호 | 품명 | 수량 | 재질")
    for i, (n, q, m) in enumerate(rows, 1):
        print(f"{i} | {n} | {q} | {m}")
    print(f"총 {len(rows)}종, {sum(q for _, q, _ in rows)}개. " + REF)


# ------------------------------------------------------------------ cone
def cmd_cone(큰지름="", 작은지름="", 높이="", *_):
    """cone 큰지름 작은지름 높이 — 원뿔대(깔때기·컵) 부피·옆면 전개 정보."""
    D, d, h = _num(큰지름), _num(작은지름), _num(높이)
    if None in (D, d, h) or D <= 0 or d < 0 or h <= 0 or d > D:
        return print("쓰는 법: cone 큰지름 작은지름 높이   예: cone 80 50 100   (작은지름 0이면 원뿔)")
    R, r = D / 2, d / 2
    vol = math.pi * h / 3 * (R * R + R * r + r * r)
    sl = math.hypot(R - r, h)
    print(f"원뿔대 {D:g}/{d:g}×{h:g}mm: 부피 {vol / 1000:.1f} cm³ ({vol / 1e6:.3f} L), 모선 길이 {sl:.2f}mm, 옆면 넓이 {math.pi * (R + r) * sl / 100:.1f} cm²")
    if R > r:
        L2 = sl * R / (R - r)
        print(f"- 종이·판금 전개: 부채꼴 중심각 {360 * R / L2:.1f}°, 바깥 반지름 {L2:.1f}mm, 안쪽 반지름 {L2 - sl:.1f}mm")
    print(REF)


# ------------------------------------------------------------------ pulley
def cmd_pulley(지름1="", 지름2="", rpm="", *_):
    """pulley 구동지름 피동지름 [구동rpm] — 벨트·기어 속도비와 피동 회전수."""
    a, b, n = _num(지름1), _num(지름2), _num(rpm)
    if not a or not b or a <= 0 or b <= 0:
        return print("쓰는 법: pulley 구동지름 피동지름 [구동rpm]   예: pulley 40 80 1200   (기어면 잇수를 넣어도 됨)")
    ratio = b / a
    print(f"속도비 {a:g}:{b:g} → 피동 회전수는 구동의 {1 / ratio:.3f}배, 토크는 약 {ratio:.2f}배(손실 제외)")
    if n:
        print(f"- 구동 {n:g}rpm이면 피동 약 {n / ratio:.0f}rpm")
    print(REF)


# ------------------------------------------------------------------ shrink
_SHRINK = {"PLA": 0.3, "PETG": 0.4, "ABS": 0.8, "ASA": 0.6, "나일론": 1.5, "TPU": 0.5}


def cmd_shrink(치수="", 재료="PLA", *_):
    """shrink 100 ABS — 출력 수축을 미리 보정한 설계 치수(흔한 수축률 어림)."""
    x = _num(치수)
    키 = next((k for k in _SHRINK if k.upper() == 재료.upper()), None)
    if not x or x <= 0 or 키 is None:
        return print("쓰는 법: shrink 치수mm [재료]   예: shrink 100 ABS   (" + " ".join(_SHRINK) + ")")
    r = _SHRINK[키]
    print(f"{키}는 식으면서 보통 약 {r}% 줄어듭니다(출력 조건에 따라 크게 달라짐).")
    print(f"- 목표 {x:g}mm → 설계 약 {x / (1 - r / 100):.2f}mm로 키우면 맞을 수 있어요")
    print("작은 부품은 영향이 거의 없고, 큰 ABS·나일론 부품에서 중요합니다. 시험 조각으로 실제 값을 재서 맞추세요. " + REF)


# ------------------------------------------------------------------ layers
def cmd_layers(높이="", 층두께="0.2", *_):
    """layers 60 0.2 — 높이·층 두께로 층 수."""
    h, t = _num(높이), _num(층두께)
    if not h or not t or h <= 0 or t <= 0:
        return print("쓰는 법: layers 높이mm [층두께mm]   예: layers 60 0.2")
    n = h / t
    print(f"높이 {h:g}mm ÷ 층 {t:g}mm = 약 {n:.0f}층" + ("" if abs(n - round(n)) < 0.01 else " (딱 나누어떨어지지 않아 마지막 층이 달라질 수 있어요)"))
    print("층을 얇게 하면 매끈하지만 시간이 비례해 늘어납니다(0.1mm는 0.2mm의 약 2배). " + REF)


# ------------------------------------------------------------------ bearing
_BRG = {"623": (3, 10, 4), "624": (4, 13, 5), "625": (5, 16, 5), "626": (6, 19, 6), "607": (7, 19, 6), "608": (8, 22, 7), "683": (3, 7, 3), "684": (4, 9, 4),
        "685": (5, 11, 5), "686": (6, 13, 5), "687": (7, 14, 5), "688": (8, 16, 4), "693": (3, 8, 4), "6000": (10, 26, 8), "6001": (12, 28, 8), "6002": (15, 32, 9),
        "6003": (17, 35, 10), "6200": (10, 30, 9), "6201": (12, 32, 10), "6202": (15, 35, 11), "6203": (17, 40, 12), "6204": (20, 47, 14), "6205": (25, 52, 15), "6206": (30, 62, 16)}


def cmd_bearing(번호="", *_):
    """bearing 608 — 흔한 볼베어링의 안지름×바깥지름×폭과 3D 출력용 자리 지름."""
    k = 번호.upper().replace("ZZ", "").replace("2RS", "").strip()
    if k not in _BRG:
        return print("쓰는 법: bearing 번호   예: bearing 608\n  있는 번호: " + " ".join(_BRG))
    d, D, B = _BRG[k]
    print(f"{k}: 안지름 {d} × 바깥지름 {D} × 폭 {B} mm")
    print(f"- 베어링 자리(구멍) 지름은 약 {D + 0.1:.1f}~{D + 0.2:.1f}mm, 깊이 {B}mm 이상으로 설계(3D 출력은 +0.1~0.2 여유, 압입하려면 +0)")
    print(f"- 축은 약 {d - 0.05:g}~{d}mm. 제조사별로 조금씩 달라 실물을 재서 맞추세요. " + REF)


# ------------------------------------------------------------------ key
_KEY = [(8, "6~8", "2×2", 1.2), (10, "8~10", "3×3", 1.8), (12, "10~12", "4×4", 2.5), (17, "12~17", "5×5", 3.0), (22, "17~22", "6×6", 3.5), (30, "22~30", "8×7", 4.0),
        (38, "30~38", "10×8", 5.0), (44, "38~44", "12×8", 5.0), (50, "44~50", "14×9", 5.5), (58, "50~58", "16×10", 6.0), (65, "58~65", "18×11", 7.0)]


def cmd_key(축지름="", *_):
    """key 20 — 축 지름에 맞는 평행키 폭×높이와 축 키홈 깊이."""
    d = _num(축지름)
    if not d or d <= 6 or d > 65:
        return print("쓰는 법: key 축지름mm   예: key 20   (6 초과 65 이하)")
    hi, rng, wh, t1 = next(r for r in _KEY if d <= r[0])
    print(f"축 Ø{d:g}mm (구분 {rng}mm): 평행키 {wh}mm, 축 키홈 깊이 약 {t1}mm")
    print("키 길이는 축 지름의 1~1.5배가 흔합니다. 값은 ISO 773 계열의 흔한 표를 따른 것이며 KS B 1311 원문 확인 필요. " + REF)


# ------------------------------------------------------------------ boltlen
_NUT = {"M3": 2.4, "M4": 3.2, "M5": 4.7, "M6": 5.2, "M8": 6.8, "M10": 8.4, "M12": 10.8}
_LEN = [6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90, 100]


def cmd_boltlen(두께="", 나사="M4", *_):
    """boltlen 12 M4 — 판 두께 합과 너트로 필요한 볼트 길이(표준 길이로 올림)."""
    t, k = _num(두께), 나사.upper()
    if not t or t <= 0 or k not in _NUT:
        return print("쓰는 법: boltlen 조이는 두께 합mm [나사]   예: boltlen 12 M4   (" + " ".join(_NUT) + ")")
    p = _PITCH[k][0]
    need = t + _NUT[k] + 2 * p
    std = next((x for x in _LEN if x >= need), None)
    print(f"{k}: 두께 {t:g} + 너트 {_NUT[k]} + 나사산 여유 2피치({2 * p:g}) = 최소 {need:.1f}mm")
    print(f"- 표준 길이로는 {std}mm" if std else "- 표준 길이를 넘습니다(맞춤 볼트나 스터드)")
    print("머리가 판에 묻히는 접시머리·카운터보어면 그만큼 더 짧게 봅니다. 너트 높이는 보통 너트 기준 어림. " + REF)


# ------------------------------------------------------------------ stair
def cmd_stair(층고="", 목표챌판="170", *_):
    """stair 2800 [170] — 층고로 계단 단 수·챌판(오름)·디딤판(밟는 폭) 어림."""
    H, r0 = _num(층고), _num(목표챌판)
    if not H or not r0 or H <= 0 or r0 <= 0:
        return print("쓰는 법: stair 층고mm [목표 챌판mm]   예: stair 2800 170")
    n = max(1, round(H / r0))
    r = H / n
    t = 630 - 2 * r
    print(f"층고 {H:g}mm → {n}단(오름 {n}개), 챌판 {r:.1f}mm, 디딤판 약 {t:.0f}mm (2×챌판+디딤판=630 기준), 수평 길이 약 {(n - 1) * t / 1000:.2f}m")
    print(f"- 경사 약 {math.degrees(math.atan(r / t)):.1f}°. 편한 계단은 챌판 150~190, 디딤판 250~300이 흔합니다. 건축법·장소별 최대 챌판/최소 디딤판 기준은 현행 조문 확인. " + REF)


# ------------------------------------------------------------------ resistor
_E12 = [10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82]


def cmd_resistor(전원V="", LED전압V="", 전류mA="20", *_):
    """resistor 5 2 20 — LED 직렬 저항 값(E12 표준값으로 올림)과 저항 발열."""
    V, Vf, I = _num(전원V), _num(LED전압V), _num(전류mA)
    if not V or not Vf or not I or V <= Vf or I <= 0:
        return print("쓰는 법: resistor 전원V LED전압V [전류mA]   예: resistor 5 2 20   (빨강 약 2V, 흰·파랑 약 3V)")
    R = (V - Vf) / (I / 1000)
    cand = None
    for dec in (1, 10, 100, 1000, 10000, 100000):
        for m in _E12:
            if m * dec / 10 >= R:
                cand = m * dec / 10
                break
        if cand:
            break
    print(f"R = (전원 {V:g} − LED {Vf:g}) ÷ {I:g}mA = {R:.0f}Ω → 표준값(E12) {cand:.0f}Ω 이상 사용")
    print(f"- 저항 발열 약 {(V - Vf) * I / 1000 * 1000:.0f}mW(보통 1/4W=250mW 저항이면 충분). 실제 LED 순방향 전압은 제품마다 달라 데이터시트 확인. " + REF)


# ------------------------------------------------------------------ battery
def cmd_battery(용량mAh="", 전류mA="", *_):
    """battery 2000 500 — 배터리 사용 시간 어림(효율 80% 가정)."""
    c, i = _num(용량mAh), _num(전류mA)
    if not c or not i or c <= 0 or i <= 0:
        return print("쓰는 법: battery 용량mAh 소비전류mA   예: battery 2000 500")
    h = c / i
    print(f"{c:g}mAh ÷ {i:g}mA = 이론 {h:.1f}시간, 실사용 약 {h * 0.8:.1f}시간(효율 80% 가정)")
    print("배터리 전압이 다른 회로면 전력(Wh)으로 비교하세요: Wh = V × Ah. 겨울·고전류에서는 더 줄어듭니다. " + REF)


# ------------------------------------------------------------------ 조경 (landscape)
def cmd_plant(면적="", 간격="", *_):
    """plant 100 0.5 — 면적(㎡)·식재 간격(m)으로 나무·꽃 수량(정방형·삼각형 배식)."""
    A, g = _num(면적), _num(간격)
    if not A or not g or A <= 0 or g <= 0:
        return print("쓰는 법: plant 면적㎡ 간격m   예: plant 100 0.5   (간격 = 포기 사이 거리)")
    sq = A / (g * g)
    tri = A / (0.866 * g * g)
    print(f"{A:g}㎡에 간격 {g:g}m로 심으면: 정방형 배식 약 {math.ceil(sq)}주, 삼각형(지그재그) 배식 약 {math.ceil(tri)}주")
    print("가장자리 여유와 고사 대비로 5~10% 더 주문하는 경우가 많습니다. 수종별 권장 간격은 식재 설계 기준·묘목 규격 확인. " + REF)


def cmd_turf(면적="", *_):
    """turf 50 — 잔디 면적(㎡)으로 떼장·롤 수량(로스 10%)."""
    A = _num(면적)
    if not A or A <= 0:
        return print("쓰는 법: turf 면적㎡   예: turf 50")
    ea = A / 0.09
    print(f"{A:g}㎡: 떼장(30×30cm 1장 0.09㎡) 약 {math.ceil(ea)}장, 로스 10% 더하면 {math.ceil(ea * 1.1)}장")
    print(f"- 롤 잔디(1㎡ 롤 기준)면 {math.ceil(A * 1.1)}롤. 규격은 판매처마다 달라 확인하세요. 깔기 전 토양 정지·배수 구배 1~2% 확보. " + REF)


_SOIL_DENS = {"토사": 1.6, "마사토": 1.7, "자갈": 1.6, "모래": 1.6, "배양토": 1.0, "바크": 0.3}


def cmd_soil(면적="", 두께mm="", 재료="토사", *_):
    """soil 30 300 토사 — 면적(㎡)·두께(mm)로 성토·객토·멀칭 부피와 대략 무게."""
    A, t = _num(면적), _num(두께mm)
    키 = next((k for k in _SOIL_DENS if k == 재료), None)
    if not A or not t or A <= 0 or t <= 0 or 키 is None:
        return print("쓰는 법: soil 면적㎡ 두께mm [재료]   예: soil 30 300 토사   (" + " ".join(_SOIL_DENS) + ")")
    v = A * t / 1000
    d = _SOIL_DENS[키]
    print(f"{키} {A:g}㎡ × {t:g}mm = {v:.2f} m³ (다짐·로스 10% 더하면 {v * 1.1:.2f} m³)")
    print(f"- 무게 약 {v * d:.1f}톤(밀도 약 {d} t/m³ 어림). 덤프 5톤이면 약 {math.ceil(v * d / 5)}대분. 함수율·다짐에 따라 달라집니다. " + REF)


def cmd_paving(면적="", 가로mm="", 세로mm="", *_):
    """paving 20 300 300 — 면적(㎡)·블록 크기(mm)로 포장재 수량(줄눈·로스 5%)."""
    A, w, h = _num(면적), _num(가로mm), _num(세로mm)
    if not A or not w or not h or A <= 0 or w <= 0 or h <= 0:
        return print("쓰는 법: paving 면적㎡ 가로mm 세로mm   예: paving 20 300 300")
    ea = A / (w * h / 1e6)
    print(f"{A:g}㎡에 {w:g}×{h:g}mm 블록: 약 {math.ceil(ea)}장, 로스 5% 더하면 {math.ceil(ea * 1.05)}장")
    print("줄눈 폭만큼 장수가 약간 줄 수 있습니다. 자르는 판석·곡선 구간은 로스를 10% 이상 잡으세요. 기층(잡석·모래) 두께는 `soil` 명령으로 계산. " + REF)


def cmd_grade(높이차="", 길이="", *_):
    """grade 0.5 10 — 구배(조경·배수) 높이차·수평 길이로 경사 %와 각도(배수·휠체어·계단 판단)."""
    dh, L = _num(높이차), _num(길이)
    if dh is None or not L or L <= 0:
        return print("쓰는 법: grade 높이차 수평길이(같은 단위)   예: grade 0.5 10")
    pct = dh / L * 100
    print(f"경사 {pct:.1f}% (약 {math.degrees(math.atan(dh / L)):.2f}°, 1:{L / dh:.1f})" if dh else "경사 0% (평평함)")
    print("- 마당 배수는 보통 1~2% 이상, 포장 위 물빠짐은 1.5~2%가 흔합니다. 휠체어 경사로는 약 1:12(8.3%) 이하가 일반적이며 법정 기준은 현행 조문 확인. " + REF)


def cmd_fence(길이="", 간격="2", *_):
    """fence 30 2 — 울타리 길이·기둥 간격으로 기둥(말뚝) 수와 가로대 길이."""
    L, g = _num(길이), _num(간격)
    if not L or not g or L <= 0 or g <= 0:
        return print("쓰는 법: fence 길이m [기둥 간격m]   예: fence 30 2")
    n = math.ceil(L / g) + 1
    print(f"{L:g}m, 간격 {g:g}m: 말뚝 {n}개, 칸 {n - 1}개 (닫힌 사각 둘레면 모서리 중복으로 1개 줄어듭니다)")
    print(f"- 가로대 한 줄이면 약 {L:g}m, 두 줄이면 {L * 2:g}m. 모서리·문기둥은 더 굵게, 기초 깊이는 지역 동결 깊이를 확인. " + REF)


def cmd_sprinkler(면적="", 반경="", *_):
    """sprinkler 100 4 — 면적(㎡)·살수 반경(m)으로 스프링클러 헤드 수 어림."""
    A, r = _num(면적), _num(반경)
    if not A or not r or A <= 0 or r <= 0:
        return print("쓰는 법: sprinkler 면적㎡ 살수반경m   예: sprinkler 100 4")
    n = math.ceil(A / (r * r))
    print(f"{A:g}㎡, 반경 {r:g}m: 헤드 간격을 반경과 같게(헤드-투-헤드) 정방 배치하면 약 {n}개")
    print("살수 범위가 겹쳐야 마른 곳이 없습니다. 바람·수압·헤드 종류에 따라 달라지니 제품 데이터시트의 살수 반경으로 확인하세요. " + REF)


def cmd_irrigation(면적="", 깊이mm="5", *_):
    """irrigation 100 5 — 면적(㎡)·하루 물 깊이(mm)로 하루 필요한 물(리터)."""
    A, d = _num(면적), _num(깊이mm)
    if not A or not d or A <= 0 or d <= 0:
        return print("쓰는 법: irrigation 면적㎡ [하루 mm]   예: irrigation 100 5   (1mm = ㎡당 1리터)")
    print(f"{A:g}㎡ × {d:g}mm = 하루 약 {A * d:.0f}리터 ({A * d / 1000:.2f} m³)")
    print("여름 잔디는 하루 4~6mm 안팎으로 보기도 하나, 토양·수종·날씨에 따라 크게 다릅니다. " + REF)


# ------------------------------------------------------------------ 건축·시공 물량
def cmd_concrete(면적="", 두께mm="", *_):
    """concrete 20 150 — 면적(㎡)·두께(mm)로 콘크리트 물량과 레미콘 차 수."""
    A, t = _num(면적), _num(두께mm)
    if not A or not t or A <= 0 or t <= 0:
        return print("쓰는 법: concrete 면적㎡ 두께mm   예: concrete 20 150")
    v = A * t / 1000
    print(f"{A:g}㎡ × {t:g}mm = {v:.2f} m³, 로스 5% 더하면 {v * 1.05:.2f} m³ → 레미콘(6m³/대) 약 {math.ceil(v * 1.05 / 6)}대")
    print("소량은 대수보다 최소 주문량·할증을 업체에 확인하세요. 거푸집 높이·기초 굴착 깊이는 별도입니다. " + REF)


_REBAR = {"D10": 0.560, "D13": 0.995, "D16": 1.56, "D19": 2.25, "D22": 3.04, "D25": 3.98}


def cmd_rebar(가로m="", 세로m="", 간격mm="", 규격="D10", *_):
    """rebar 5 4 200 D10 — 슬래브 철근 격자(가로·세로) 개수·총 길이·중량."""
    a, b, g = _num(가로m), _num(세로m), _num(간격mm)
    k = 규격.upper()
    if not a or not b or not g or a <= 0 or b <= 0 or g <= 0 or k not in _REBAR:
        return print("쓰는 법: rebar 가로m 세로m 간격mm [규격]   예: rebar 5 4 200 D10   (" + " ".join(_REBAR) + ")")
    n_y = math.ceil(b * 1000 / g) + 1  # 가로 방향 철근 개수
    n_x = math.ceil(a * 1000 / g) + 1
    total = n_y * a + n_x * b
    print(f"{k} @{g:g}mm 격자: 가로 방향 {n_y}개(각 {a:g}m) + 세로 방향 {n_x}개(각 {b:g}m) = 총 {total:.0f}m, 약 {total * _REBAR[k]:.1f}kg")
    print("겹침 이음·정착·피복·단부 꺾임은 포함하지 않았습니다. 단위중량은 흔한 값이며 KS D 3504 원문 확인 필요. 구조 설계는 구조기술사 몫입니다. " + REF)


def cmd_tile(면적="", 가로mm="", 세로mm="", 줄눈mm="3", *_):
    """tile 10 300 600 3 — 면적(㎡)·타일 크기·줄눈으로 타일 수량(로스 10%)."""
    A, w, h, j = _num(면적), _num(가로mm), _num(세로mm), _num(줄눈mm)
    if not A or not w or not h or j is None or A <= 0 or w <= 0 or h <= 0:
        return print("쓰는 법: tile 면적㎡ 가로mm 세로mm [줄눈mm]   예: tile 10 300 600 3")
    ea = A / ((w + j) * (h + j) / 1e6)
    print(f"{A:g}㎡에 {w:g}×{h:g}mm 타일(줄눈 {j:g}mm): 약 {math.ceil(ea)}장, 로스 10% 더하면 {math.ceil(ea * 1.1)}장")
    print("대각선 시공·큰 타일·모양이 많은 방은 로스를 더 잡으세요. 박스 단위 포장이면 올림해서 주문합니다. " + REF)


def cmd_paint(면적="", 도포율="10", 횟수="2", *_):
    """paint 50 10 2 — 면적(㎡)·도포율(㎡/L)·덧칠 횟수로 페인트 양(리터)."""
    A, c, n = _num(면적), _num(도포율), _num(횟수)
    if not A or not c or not n or A <= 0 or c <= 0 or n <= 0:
        return print("쓰는 법: paint 면적㎡ [도포율 ㎡/L] [칠 횟수]   예: paint 50 10 2")
    L = A * n / c
    print(f"{A:g}㎡ × {n:g}회 ÷ {c:g}㎡/L = 약 {L:.1f}리터, 여유 10% 포함 {L * 1.1:.1f}리터")
    print("도포율은 페인트·바탕에 따라 6~14㎡/L 정도로 다르니 제품 설명서 값을 쓰세요. 창문·문 면적은 빼고 넣으세요. " + REF)


_BRICK = {"0.5B": 75, "1.0B": 149}


def cmd_brick(면적="", 쌓기="0.5B", *_):
    """brick 20 0.5B — 벽 면적(㎡)·쌓기 두께로 표준 벽돌 매수(로스 5%)."""
    A = _num(면적)
    k = 쌓기.upper().replace("1B", "1.0B").replace("0.5", "0.5") if 쌓기 else "0.5B"
    if k == "1.0B" or k == "1B":
        k = "1.0B"
    if not A or A <= 0 or k not in _BRICK:
        return print("쓰는 법: brick 면적㎡ [0.5B|1.0B]   예: brick 20 0.5B   (표준 190×90×57, 줄눈 10mm 기준)")
    n = A * _BRICK[k]
    print(f"{A:g}㎡ {k} 쌓기: 약 {n:.0f}매, 로스 5% 더하면 {math.ceil(n * 1.05)}매 (㎡당 {_BRICK[k]}매 기준)")
    print("㎡당 매수는 흔한 표준 품셈 값입니다. 현행 품셈·벽돌 규격 확인, 개구부는 빼세요. " + REF)


# ------------------------------------------------------------------ 목공·설비·전기
_WOOD = {"소나무": 500, "삼나무": 380, "참나무": 750, "합판": 600, "MDF": 750}


def cmd_lumber(가로mm="", 세로mm="", 길이mm="", 수종="소나무", *_):
    """lumber 90 90 3000 [수종] — 각재 부피·재(材) 수·대략 무게."""
    a, b, L = _num(가로mm), _num(세로mm), _num(길이mm)
    k = next((x for x in _WOOD if x.upper() == 수종.upper()), None)
    if not a or not b or not L or a <= 0 or b <= 0 or L <= 0 or k is None:
        return print("쓰는 법: lumber 가로mm 세로mm 길이mm [수종]   예: lumber 90 90 3000 소나무   (" + " ".join(_WOOD) + ")")
    v = a * b * L / 1e9
    jae = v / (0.0303 * 0.0303 * 3.636)
    print(f"{a:g}×{b:g}×{L:g}mm: 부피 {v * 1000:.2f} L ({v:.4f} m³), 약 {jae:.1f}재(1재 = 1치×1치×12자), {k} 기준 약 {v * _WOOD[k]:.1f}kg")
    print("수종·함수율에 따라 밀도가 달라 무게는 어림입니다. 실제 규격은 건조 후 치수가 약간 작아질 수 있어요(제재·대패 치수 차이 확인). " + REF)


def cmd_flow(지름mm="", 유속="1.5", *_):
    """flow 50 1.5 — 배관 안지름(mm)·유속(m/s)으로 유량(L/분)."""
    d, v = _num(지름mm), _num(유속)
    if not d or not v or d <= 0 or v <= 0:
        return print("쓰는 법: flow 안지름mm [유속m/s]   예: flow 50 1.5   (급수는 보통 1~2 m/s)")
    q = math.pi / 4 * (d / 1000) ** 2 * v
    print(f"안지름 {d:g}mm, 유속 {v:g}m/s: 유량 약 {q * 60000:.1f} L/분 ({q * 3600:.2f} m³/시간)")
    print("관 안지름은 호칭 지름과 달라요(재질·두께별 확인). 마찰 손실·수압·소음 검토는 설비 설계 기준을 확인하세요. " + REF)


def cmd_wire(길이m="", 전류A="", 단면mm2="", 전압V="220", *_):
    """wire 50 10 2.5 220 — 구리 전선 길이·전류·단면적으로 전압강하(단상 왕복)."""
    L, I, A, V = _num(길이m), _num(전류A), _num(단면mm2), _num(전압V)
    if not L or not I or not A or not V or min(L, I, A, V) <= 0:
        return print("쓰는 법: wire 편도길이m 전류A 단면적mm² [전압V]   예: wire 50 10 2.5 220")
    drop = 2 * L * I * 0.0175 / A
    print(f"편도 {L:g}m, {I:g}A, {A:g}mm²: 전압강하 약 {drop:.1f}V ({drop / V * 100:.1f}%)")
    print("일반적으로 몇 % 이내로 제한하는 기준이 있으나 용도별 기준은 현행 전기설비기준 확인. 허용 전류·차단기 선정은 전기 기술자 몫입니다. " + REF)


def cmd_amps(전력W="", 전압V="220", *_):
    """amps 2000 220 — 전력(W)·전압으로 전류(A)와 차단기 여유 어림."""
    P, V = _num(전력W), _num(전압V)
    if not P or not V or P <= 0 or V <= 0:
        return print("쓰는 법: amps 전력W [전압V]   예: amps 2000 220")
    I = P / V
    print(f"{P:g}W ÷ {V:g}V = 약 {I:.1f}A (역률 1 가정, 모터·형광등 등은 더 큼)")
    print(f"- 연속 사용이면 전류의 125% 안팎({I * 1.25:.1f}A)을 보고 차단기·전선을 고르는 방식이 흔합니다. 실제 선정은 전기 기술자 확인. " + REF)


def cmd_roof(스팬m="", 구배="4", *_):
    """roof 6 4 — 맞배 지붕 스팬(m)과 구배(10 수평당 N)로 높이·경사 길이·각도."""
    S, n = _num(스팬m), _num(구배)
    if not S or not n or S <= 0 or n <= 0:
        return print("쓰는 법: roof 스팬m 구배   예: roof 6 4   (구배 4 = 수평 10에 높이 4)")
    run = S / 2
    rise = run * n / 10
    print(f"스팬 {S:g}m, 구배 {n:g}/10: 높이 {rise:.2f}m, 한쪽 경사 길이 {math.hypot(run, rise):.2f}m, 각도 {math.degrees(math.atan(n / 10)):.1f}°")
    print(f"- 한쪽 지붕 면 길이 × 건물 길이로 지붕 면적을 구합니다. 눈·바람 하중과 재료별 최소 구배는 현행 기준 확인. " + REF)


def cmd_belt(큰지름="", 작은지름="", 중심거리="", *_):
    """belt 100 50 300 — 두 풀리 지름·중심거리로 벨트 길이(개방형)."""
    D, d, C = _num(큰지름), _num(작은지름), _num(중심거리)
    if not D or not d or not C or d > D or C <= (D - d) / 2 or min(D, d, C) <= 0:
        return print("쓰는 법: belt 큰지름 작은지름 중심거리   예: belt 100 50 300   (같은 단위)")
    L = 2 * C + math.pi * (D + d) / 2 + (D - d) ** 2 / (4 * C)
    print(f"벨트 길이 약 {L:.1f}mm (개방형, 두 지름 {D:g}/{d:g}, 중심거리 {C:g})")
    print("실제 벨트는 규격 길이(호칭)로 판매되니 가장 가까운 길이를 고르고 중심거리를 조절하세요. 지름은 피치 지름 기준. " + REF)


# ------------------------------------------------------------------ 전원·출력 장비
def cmd_strip(길이m="", 와트mm="", 전압V="12", *_):
    """strip 5 14.4 12 — LED 스트립 길이(m)·W/m·전압으로 총 전력·전류·전원 용량."""
    L, w, V = _num(길이m), _num(와트mm), _num(전압V)
    if not L or not w or not V or min(L, w, V) <= 0:
        return print("쓰는 법: strip 길이m W/m [전압V]   예: strip 5 14.4 12")
    P = L * w
    print(f"총 {P:g}W, {V:g}V면 {P / V:.1f}A. 전원은 20% 여유로 약 {P * 1.2:.0f}W({P * 1.2 / V:.1f}A) 이상을 고르는 방식이 흔합니다.")
    print("긴 스트립은 끝이 어두워지니(전압강하) 양쪽 급전이나 굵은 전선을 쓰세요. 전원·전선 선정은 전기 기술자 확인. " + REF)


def cmd_solar(패널W="", 일조시간="3.5", *_):
    """solar 400 3.5 — 태양광 패널 용량(W)·일 일조시간으로 하루 발전량 어림."""
    W, h = _num(패널W), _num(일조시간)
    if not W or not h or W <= 0 or h <= 0:
        return print("쓰는 법: solar 패널W [하루 일조 시간]   예: solar 400 3.5   (우리나라는 보통 3~4시간 안팎으로 보기도 함)")
    e = W * h * 0.75
    print(f"{W:g}W × {h:g}시간 × 종합효율 0.75 = 하루 약 {e:.0f}Wh ({e / 1000:.2f}kWh), 한 달 약 {e * 30 / 1000:.1f}kWh")
    print("효율·각도·그늘·계절에 따라 크게 달라집니다. 지역별 일사량은 공공 자료를 확인하세요. " + REF)


_FIL = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "나일론": 1.14}


def cmd_filament(지름mm="", 양="", 재료="PLA", *_):
    """filament 1.75 100m PLA — 필라멘트 길이↔무게 환산(`1000g`처럼 g를 붙이면 길이로)."""
    d = _num(지름mm)
    k = next((x for x in _FIL if x.upper() == 재료.upper()), None)
    t = 양.strip().lower()
    q = _num(t.rstrip("mg"))
    if not d or not q or q <= 0 or d <= 0 or k is None or not t:
        return print("쓰는 법: filament 지름mm 길이m|무게g [재료]   예: filament 1.75 100m PLA   /   filament 1.75 1000g PLA   (" + " ".join(_FIL) + ")")
    area = math.pi / 4 * (d / 10) ** 2  # cm2
    rho = _FIL[k]
    if t.endswith("g"):
        L = q / (area * rho) / 100
        print(f"{k} {d:g}mm {q:g}g ≈ 길이 약 {L:.0f}m")
    else:
        g = area * q * 100 * rho
        print(f"{k} {d:g}mm {q:g}m ≈ 무게 약 {g:.0f}g")
    print(f"- 밀도 {rho} g/cm³ 기준 어림(제품마다 다름, 스풀 무게 제외). " + REF)


def cmd_flowrate(선폭mm="0.4", 층mm="0.2", 속도="150", *_):
    """flowrate 0.4 0.2 150 — 출력 속도가 요구하는 체적 유량(mm³/s)."""
    w, h, v = _num(선폭mm), _num(층mm), _num(속도)
    if not w or not h or not v or min(w, h, v) <= 0:
        return print("쓰는 법: flowrate 선폭mm 층mm 속도mm/s   예: flowrate 0.4 0.2 150")
    q = w * h * v
    print(f"{w:g} × {h:g} × {v:g} = {q:.1f} mm³/s")
    print("일반 0.4mm 노즐 핫엔드는 PLA에서 10~15 mm³/s 근처가 한계인 경우가 많고, 이를 넘으면 밀림·약한 층이 생길 수 있습니다(고유량 핫엔드는 더 높음). 프린터·필라멘트별 확인. " + REF)


def cmd_stepsmm(스텝수="", 마이크로스텝="", 값1="", 값2="", *_):
    """stepsmm 200 16 20 2 — 스텝모터 스텝/mm(벨트: 풀리 잇수 피치, 리드스크류: 리드)."""
    s_, m, a, b = _num(스텝수), _num(마이크로스텝), _num(값1), _num(값2)
    if not s_ or not m or not a or min(s_, m, a) <= 0:
        return print("쓰는 법: stepsmm 모터스텝/회 마이크로스텝 [풀리잇수 벨트피치]  또는  [리드mm]\n  예: stepsmm 200 16 20 2 (GT2 20T)  /  stepsmm 200 16 8 (리드 8mm)")
    if b:
        r = s_ * m / (a * b)
        print(f"벨트(풀리 {a:g}T, 피치 {b:g}mm): {r:.2f} 스텝/mm, 1스텝 {1 / r * 1000:.1f}µm")
    else:
        r = s_ * m / a
        print(f"리드스크류(리드 {a:g}mm): {r:.2f} 스텝/mm, 1스텝 {1 / r * 1000:.1f}µm")
    print("펌웨어에 넣는 값입니다. 기어 감속(익스트루더 등)이 있으면 기어비를 곱하세요. " + REF)


# ------------------------------------------------------------------ 건축 마감·전자 기초
def cmd_ramp(높이mm="", 구배="12", *_):
    """ramp 600 12 — 높이차(mm)와 구배(1:N)로 경사로 길이."""
    h, n = _num(높이mm), _num(구배)
    if not h or not n or h <= 0 or n <= 0:
        return print("쓰는 법: ramp 높이차mm [구배 N(1:N)]   예: ramp 600 12")
    L = h * n
    print(f"높이차 {h:g}mm, 구배 1:{n:g}: 경사로 수평 길이 {L:.0f}mm ({L / 1000:.2f}m), 각도 {math.degrees(math.atan(1 / n)):.1f}°")
    print("접근로 경사로는 흔히 1:12 이하를 기준으로 하나, 용도·길이·참(쉼터) 조건은 현행 편의시설 기준 확인. " + REF)


def cmd_baluster(길이m="", 틈mm="100", 살두께mm="20", *_):
    """baluster 3 100 20 — 난간 길이·허용 틈·살 두께로 세로 살 개수와 실제 틈."""
    L, g, t = _num(길이m), _num(틈mm), _num(살두께mm)
    if not L or not g or not t or min(L, g, t) <= 0:
        return print("쓰는 법: baluster 난간길이m [최대 틈mm] [살 두께mm]   예: baluster 3 100 20")
    n = math.ceil((L * 1000 - g) / (t + g))
    real = (L * 1000 - n * t) / (n + 1)
    print(f"난간 {L:g}m: 세로 살 {n}개, 실제 틈 약 {real:.1f}mm (최대 {g:g}mm 이하)")
    print("틈 한도(어린이 추락 방지로 흔히 10cm 이하)와 난간 높이는 현행 건축 기준 확인. 기둥 자리 수는 별도입니다. " + REF)


def cmd_stud(벽길이m="", 간격mm="450", *_):
    """stud 4 450 — 벽 길이와 간격으로 경량 스터드(기둥) 개수."""
    L, g = _num(벽길이m), _num(간격mm)
    if not L or not g or L <= 0 or g <= 0:
        return print("쓰는 법: stud 벽길이m [간격mm]   예: stud 4 450   (간격 450·600이 흔함)")
    n = math.ceil(L * 1000 / g) + 1
    print(f"벽 {L:g}m, 간격 {g:g}mm: 스터드 약 {n}개 (양 끝 포함). 개구부·모서리 보강은 별도로 더하세요.")
    print("규격·간격은 벽 종류(방화·차음)에 따라 다릅니다. 제품 시공 기준 확인. " + REF)


def cmd_drywall(면적="", 가로mm="900", 세로mm="1800", *_):
    """drywall 20 — 석고보드 장수(기본 900×1800, 로스 10%)."""
    A, w, h = _num(면적), _num(가로mm), _num(세로mm)
    if not A or not w or not h or min(A, w, h) <= 0:
        return print("쓰는 법: drywall 면적㎡ [가로mm 세로mm]   예: drywall 20   (기본 900×1800)")
    a = w * h / 1e6
    print(f"{A:g}㎡ ÷ {a:.2f}㎡ = 약 {math.ceil(A / a)}장, 로스 10% 더하면 {math.ceil(A * 1.1 / a)}장 ({w:g}×{h:g}mm)")
    print("양면·이중 시공이면 면적을 겹수만큼 곱하세요. 나사·퍼티·테이프는 별도입니다. " + REF)


def cmd_ohm(전압V="", 전류A="", *_):
    """ohm 12 2 — 전압(V)과 전류(A)로 저항(Ω)과 전력(W)."""
    V, I = _num(전압V), _num(전류A)
    if not V or not I or V <= 0 or I <= 0:
        return print("쓰는 법: ohm 전압V 전류A   예: ohm 12 2")
    print(f"{V:g}V, {I:g}A: 저항 {V / I:.2f}Ω, 전력 {V * I:.2f}W")
    print("발열이 있는 부품은 전력의 2배 안팎 여유 정격을 고르는 경우가 많습니다. " + REF)


def cmd_rc(저항ohm="", 용량uF="", *_):
    """rc 10000 100 — 저항(Ω)·용량(µF)으로 RC 시정수."""
    R, C = _num(저항ohm), _num(용량uF)
    if not R or not C or R <= 0 or C <= 0:
        return print("쓰는 법: rc 저항Ω 용량µF   예: rc 10000 100")
    tau = R * C * 1e-6
    print(f"시정수 {tau:.3g}초, 충전·방전이 거의 끝나는 데(약 5배) {5 * tau:.3g}초")
    print("실제 커패시터는 오차(±20%도 흔함)와 누설이 있습니다. " + REF)


# ------------------------------------------------------------------ 가공·기계 기초
_TAPD = {"M3": (0.5, 2.5), "M4": (0.7, 3.3), "M5": (0.8, 4.2), "M6": (1.0, 5.0), "M8": (1.25, 6.8), "M10": (1.5, 8.5), "M12": (1.75, 10.2)}


def cmd_tapdrill(나사="M6", *_):
    """tapdrill M6 — 탭 가공용 밑구멍 지름(보통 나사)."""
    k = 나사.upper()
    if k not in _TAPD:
        return print("쓰는 법: tapdrill M6   (" + " ".join(_TAPD) + ")")
    pitch, d = _TAPD[k]
    print(f"{k} (피치 {pitch:g}mm): 탭 밑구멍 약 {d:g}mm 드릴")
    print("3D 프린트 구멍에 탭을 낼 때는 수축 때문에 더 작게 나오니 시험 출력 후 조정하세요. 탭·드릴 규격은 제조사 표 확인. " + REF)


def cmd_feed(날수="", rpm="", 날당이송mm="", *_):
    """feed 2 3000 0.03 — 날 수·회전수·날당 이송으로 테이블 이송속도(mm/분)."""
    z, n, fz = _num(날수), _num(rpm), _num(날당이송mm)
    if not z or not n or not fz or min(z, n, fz) <= 0:
        return print("쓰는 법: feed 날수 rpm 날당이송mm   예: feed 2 3000 0.03")
    print(f"{z:g}날 × {n:g}rpm × {fz:g}mm = 이송속도 {z * n * fz:.0f} mm/분")
    print("날당 이송은 공구·재료 제조사 권장값을 쓰세요(소형 CNC는 낮게 시작). " + REF)


def cmd_lever(힘N="", 팔1mm="", 팔2mm="", *_):
    """lever 100 300 100 — 지레(받침점 기준 입력 팔 1, 출력 팔 2)로 출력 힘."""
    F, a, b = _num(힘N), _num(팔1mm), _num(팔2mm)
    if not F or not a or not b or min(F, a, b) <= 0:
        return print("쓰는 법: lever 입력힘N 입력팔mm 출력팔mm   예: lever 100 300 100")
    print(f"입력 {F:g}N × {a:g}mm ÷ {b:g}mm = 출력 {F * a / b:.1f}N (이득 {a / b:.2f}배, 이동거리는 반대로 {b / a:.2f}배)")
    print("마찰·휨은 빼고 계산한 이상값입니다. 받침점·축 강도는 별도 점검. " + REF)


def cmd_pressure(지름mm="", 압력bar="", *_):
    """pressure 50 6 — 실린더 지름(mm)·압력(bar)으로 밀어내는 힘."""
    d, p = _num(지름mm), _num(압력bar)
    if not d or not p or d <= 0 or p <= 0:
        return print("쓰는 법: pressure 지름mm 압력bar   예: pressure 50 6")
    F = math.pi / 4 * (d / 1000) ** 2 * p * 1e5
    print(f"지름 {d:g}mm, {p:g}bar: 힘 약 {F:.0f}N (약 {F / 9.80665:.0f}kgf)")
    print("피스톤 로드 쪽은 면적이 줄어 당기는 힘이 작습니다. 마찰 손실·안전율은 제조사 확인. " + REF)


def cmd_power(토크Nm="", rpm="", *_):
    """power 2 3000 — 토크(N·m)와 회전수로 축 출력(W)."""
    T, n = _num(토크Nm), _num(rpm)
    if not T or not n or T <= 0 or n <= 0:
        return print("쓰는 법: power 토크Nm rpm   예: power 2 3000")
    P = T * n * 2 * math.pi / 60
    print(f"{T:g}N·m × {n:g}rpm = 축 출력 약 {P:.0f}W ({P / 745.7:.2f}마력)")
    print("효율·정격 토크 범위는 모터 사양서 확인. " + REF)


# ------------------------------------------------------------------ 기하·레이아웃 기초
def cmd_servo(토크kgcm="", 팔길이cm="", *_):
    """servo 10 5 — 서보 토크(kg·cm)와 팔 길이(cm)로 끝에서 낼 수 있는 힘."""
    T, r = _num(토크kgcm), _num(팔길이cm)
    if not T or not r or T <= 0 or r <= 0:
        return print("쓰는 법: servo 토크kg·cm 팔길이cm   예: servo 10 5")
    F = T / r
    print(f"{T:g}kg·cm ÷ {r:g}cm = 팔 끝에서 약 {F:.2f}kgf ({F * 9.80665:.1f}N), 토크는 {T * 0.0980665:.2f}N·m")
    print("정격 토크 근처로 계속 쓰면 과열·기어 파손이 잘 납니다. 실제 사용은 정격의 절반 안팎으로 잡는 경우가 많습니다. " + REF)


def cmd_angle(높이="", 거리="", *_):
    """angle 3 4 — 높이와 수평 거리로 경사 각도·빗변."""
    h, d = _num(높이), _num(거리)
    if h is None or not d or d <= 0 or h < 0:
        return print("쓰는 법: angle 높이 수평거리   예: angle 3 4 (같은 단위)")
    print(f"높이 {h:g}, 수평 {d:g}: 각도 {math.degrees(math.atan2(h, d)):.2f}°, 빗변 {math.hypot(h, d):.3f}, 구배 {h / d * 100:.1f}%")
    print("각도로 거꾸로 구하려면 tri 나 slope 를 쓰세요. " + REF)


def cmd_diag(가로="", 세로="", *_):
    """diag 3000 4000 — 직사각형 대각선 길이(직각 확인용)."""
    a, b = _num(가로), _num(세로)
    if not a or not b or a <= 0 or b <= 0:
        return print("쓰는 법: diag 가로 세로   예: diag 3000 4000")
    print(f"{a:g}×{b:g}: 대각선 {math.hypot(a, b):.2f}. 현장에서 두 대각선 길이가 같으면 직각입니다.")
    print("바닥·틀 직각 확인은 두 대각선 차이가 허용 오차 이내인지 보면 됩니다. " + REF)


def cmd_circle(지름="", *_):
    """circle 100 — 원의 둘레·넓이·구의 부피."""
    d = _num(지름)
    if not d or d <= 0:
        return print("쓰는 법: circle 지름   예: circle 100 (mm)")
    print(f"지름 {d:g}: 둘레 {math.pi * d:.2f}, 넓이 {math.pi / 4 * d * d:.2f}, 같은 지름 구의 부피 {math.pi / 6 * d ** 3:.1f}")
    print("단위는 넣은 길이 단위를 따릅니다(넓이는 제곱, 부피는 세제곱). " + REF)


def cmd_divide(길이="", 개수="", 끝포함="", *_):
    """divide 1000 7 — 길이를 N등분한 간격(끝 포함이면 점 개수 기준)."""
    L, n = _num(길이), _num(개수)
    if not L or not n or L <= 0 or n < 1:
        return print("쓰는 법: divide 길이 개수 [점]   예: divide 1000 7   (점을 붙이면 양 끝 포함해 n개 점 사이 간격)")
    n = int(n)
    if 끝포함 == "점":
        if n < 2:
            return print("점은 2개 이상이어야 합니다.")
        print(f"{L:g}에 점 {n}개(양 끝 포함): 간격 {L / (n - 1):.3f}")
    else:
        print(f"{L:g}을 {n}등분: 간격 {L / n:.3f}")
    print("구멍·못 위치를 잡을 때는 가장자리 여유를 따로 두세요. " + REF)


# ------------------------------------------------------------------ 열·조명·낙하
def cmd_heatloss(면적="", U값="", 온도차="", *_):
    """heatloss 10 1.0 20 — 벽·창 면적(㎡)·열관류율 U(W/㎡K)·온도차(K)로 열손실(W)."""
    A, U, dT = _num(면적), _num(U값), _num(온도차)
    if not A or not U or not dT or min(A, U, dT) <= 0:
        return print("쓰는 법: heatloss 면적㎡ U값(W/㎡K) 온도차K   예: heatloss 10 1.0 20")
    q = A * U * dT
    print(f"{A:g}㎡ × U {U:g} × ΔT {dT:g}K = 열손실 약 {q:.0f}W (하루 {q * 24 / 1000:.1f}kWh)")
    print("환기·열교·틈새 손실은 포함하지 않았습니다. 지역별 단열 기준·U값은 현행 기준과 제품 시험성적서 확인. " + REF)


def cmd_lux(광속lm="", 면적="", *_):
    """lux 3000 10 — 전체 광속(lm)과 면적(㎡)으로 평균 조도(lx)."""
    lm, A = _num(광속lm), _num(면적)
    if not lm or not A or lm <= 0 or A <= 0:
        return print("쓰는 법: lux 광속lm 면적㎡   예: lux 3000 10")
    print(f"{lm:g}lm ÷ {A:g}㎡ = 평균 약 {lm / A:.0f}lx (이용률 1.0 가정, 실제는 더 낮음)")
    print("작업 종류별 권장 조도는 현행 조도 기준 확인. " + REF)


def cmd_lights(면적="", 목표lux="", 램프lm="", 이용률="0.6", *_):
    """lights 20 300 800 0.6 — 목표 조도에 필요한 램프 개수."""
    A, E, lm, u = _num(면적), _num(목표lux), _num(램프lm), _num(이용률)
    if not A or not E or not lm or not u or min(A, E, lm, u) <= 0:
        return print("쓰는 법: lights 면적㎡ 목표lx 램프1개lm [이용률]   예: lights 20 300 800 0.6")
    n = A * E / (lm * u)
    print(f"{A:g}㎡ × {E:g}lx ÷ ({lm:g}lm × 이용률 {u:g}) = {n:.1f} → {math.ceil(n)}개")
    print("이용률은 방 모양·반사율·높이에 따라 달라지는 가정값(흔히 0.4~0.7)입니다. 배치는 균등하게 나누세요(divide). " + REF)


def cmd_heat(물L="", 온도차="", 전력W="", *_):
    """heat 10 40 2000 — 물 L를 온도차만큼 데우는 시간."""
    m, dT, P = _num(물L), _num(온도차), _num(전력W)
    if not m or not dT or not P or min(m, dT, P) <= 0:
        return print("쓰는 법: heat 물L 온도차℃ 전력W   예: heat 10 40 2000")
    Q = m * 4.186 * dT * 1000
    t = Q / P
    print(f"물 {m:g}L를 {dT:g}℃ 올리는 열 {Q / 1000:.0f}kJ, {P:g}W로 약 {t / 60:.1f}분 ({t:.0f}초)")
    print("열손실·용기 열용량을 빼고 이상값으로 계산했으니 실제는 더 걸립니다. " + REF)


def cmd_drop(높이m="", *_):
    """drop 1 — 높이에서 떨어질 때 바닥 도달 속도·시간(공기저항 무시)."""
    h = _num(높이m)
    if not h or h <= 0:
        return print("쓰는 법: drop 높이m   예: drop 1")
    v = math.sqrt(2 * 9.80665 * h)
    print(f"{h:g}m 낙하: 바닥 도달 속도 약 {v:.2f}m/s ({v * 3.6:.1f}km/h), 시간 약 {v / 9.80665:.2f}초")
    print("충격 하중은 멈추는 거리에 따라 크게 달라집니다(짧게 멈출수록 큼). 낙하 시험은 별도로 하세요. " + REF)


# ------------------------------------------------------------------ 메이커 전자·구동
def cmd_lead(리드mm="", rpm="", *_):
    """lead 8 300 — 리드스크류 리드(mm/회)와 회전수로 이동 속도."""
    L, n = _num(리드mm), _num(rpm)
    if not L or not n or L <= 0 or n <= 0:
        return print("쓰는 법: lead 리드mm rpm   예: lead 8 300")
    v = L * n
    print(f"리드 {L:g}mm × {n:g}rpm = {v:.0f} mm/분 ({v / 60:.1f} mm/초)")
    print("스텝모터는 고속에서 토크가 급감하니 사양서 토크 곡선을 확인하세요. 리드(=피치×줄 수)와 피치를 헷갈리지 마세요. " + REF)


def cmd_trace(전류A="", 구리oz="1", 온도상승="10", *_):
    """trace 1 1 10 — 외층 PCB 배선 폭(IPC-2221 식)."""
    I, oz, dT = _num(전류A), _num(구리oz), _num(온도상승)
    if not I or not oz or not dT or min(I, oz, dT) <= 0:
        return print("쓰는 법: trace 전류A [구리 oz] [온도상승℃]   예: trace 1 1 10")
    area = (I / (0.048 * dT ** 0.44)) ** (1 / 0.725)  # mil^2
    w = area / (1.378 * oz) * 0.0254
    print(f"{I:g}A, 구리 {oz:g}oz, 온도 상승 {dT:g}℃: 외층 배선 폭 약 {w:.2f}mm (내층은 약 2배 이상)")
    print("대략적 식이라 여유를 두고, 긴 배선·열이 모이는 곳은 더 넓게 하세요. 기판 제조사 규칙 확인. " + REF)


def cmd_charge(용량mAh="", 충전mA="", *_):
    """charge 2000 500 — 배터리 충전 시간 어림(손실 20% 가산)."""
    C, I = _num(용량mAh), _num(충전mA)
    if not C or not I or C <= 0 or I <= 0:
        return print("쓰는 법: charge 용량mAh 충전전류mA   예: charge 2000 500")
    print(f"{C:g}mAh ÷ {I:g}mA × 1.2 = 약 {C / I * 1.2:.1f}시간")
    print("리튬 셀은 충전기(CC/CV) 사양을 지키고 1C 이하로 충전하세요. 보호회로 없는 셀은 직접 충전하지 마세요. " + REF)


def cmd_awg(번호="", *_):
    """awg 18 — AWG 전선 번호의 지름·단면적."""
    n = _num(번호)
    if n is None or not (0 <= n <= 40):
        return print("쓰는 법: awg 번호(0~40)   예: awg 18")
    d = 0.127 * 92 ** ((36 - n) / 39)
    print(f"AWG {n:g}: 지름 약 {d:.3f}mm, 단면적 약 {math.pi / 4 * d * d:.3f}mm²")
    print("허용 전류는 피복·묶음·온도에 따라 달라 이 값으로 정하지 마세요. 국내 전선은 mm² 규격을 씁니다. " + REF)


# ------------------------------------------------------------------ 데크·마감·우수
def cmd_deck(면적="", 판폭mm="140", 틈mm="5", 길이mm="3600", *_):
    """deck 10 140 5 3600 — 데크 면적으로 데크판 수량(로스 5%)."""
    A, w, g, L = _num(면적), _num(판폭mm), _num(틈mm), _num(길이mm)
    if not A or not w or g is None or not L or min(A, w, L) <= 0:
        return print("쓰는 법: deck 면적㎡ [판폭mm] [틈mm] [판길이mm]   예: deck 10 140 5 3600")
    total = A / ((w + g) / 1000)
    n = total / (L / 1000)
    print(f"{A:g}㎡: 판 {w:g}mm + 틈 {g:g}mm, 총 길이 {total:.1f}m → 길이 {L:g}mm 판 약 {math.ceil(n)}장, 로스 5% 더하면 {math.ceil(n * 1.05)}장")
    print("판 길이로 딱 떨어지지 않으면 이음이 생깁니다. 장선(joist) 간격·방부 처리 등급은 제품 설명서 확인. " + REF)


def cmd_joist(폭m="", 간격mm="400", *_):
    """joist 4 400 — 장선(바닥 보강재) 개수."""
    W, s = _num(폭m), _num(간격mm)
    if not W or not s or W <= 0 or s <= 0:
        return print("쓰는 법: joist 폭m [간격mm]   예: joist 4 400   (장선이 놓이는 방향의 직각 폭)")
    print(f"폭 {W:g}m, 간격 {s:g}mm: 장선 약 {math.ceil(W * 1000 / s) + 1}개 (양 끝 포함)")
    print("스팬·단면은 하중에 따라 정해집니다. 구조 검토는 전문가 확인. " + REF)


def cmd_rain(지붕면적="", 강우mm시="", *_):
    """rain 100 100 — 지붕 면적(㎡)·시간당 강우량(mm)으로 빗물 유량."""
    A, r = _num(지붕면적), _num(강우mm시)
    if not A or not r or A <= 0 or r <= 0:
        return print("쓰는 법: rain 지붕면적㎡ 강우mm/시   예: rain 100 100")
    q = A * r
    print(f"{A:g}㎡ × {r:g}mm/h = 시간당 {q:.0f}L, 분당 약 {q / 60:.1f}L")
    print("경사 지붕은 수평 투영 면적을 쓰세요. 홈통·배수관 용량은 지역 설계 강우 기준 확인. " + REF)


def cmd_shadow(높이m="", 태양고도="", *_):
    """shadow 2 30 — 물체 높이와 태양 고도(도)로 그림자 길이."""
    h, a = _num(높이m), _num(태양고도)
    if not h or not a or h <= 0 or not (0 < a < 90):
        return print("쓰는 법: shadow 높이m 태양고도(도, 0~90)   예: shadow 2 30")
    print(f"높이 {h:g}m, 고도 {a:g}°: 그림자 길이 약 {h / math.tan(math.radians(a)):.2f}m")
    print("겨울 정오 고도는 낮아 그림자가 훨씬 깁니다. 지역·날짜별 고도는 천문 자료 확인. " + REF)


def cmd_wallpaper(둘레m="", 높이m="", 롤폭m="0.53", 롤길이m="12.5", *_):
    """wallpaper 20 2.4 — 벽 둘레·높이로 도배 롤 수(로스 10%)."""
    P, H, w, L = _num(둘레m), _num(높이m), _num(롤폭m), _num(롤길이m)
    if not P or not H or not w or not L or min(P, H, w, L) <= 0:
        return print("쓰는 법: wallpaper 방둘레m 벽높이m [롤폭m] [롤길이m]   예: wallpaper 20 2.4")
    A = P * H
    print(f"벽 면적 {A:.1f}㎡, 롤 1개 {w * L:.2f}㎡: 약 {math.ceil(A / (w * L))}롤, 로스 10% 더하면 {math.ceil(A * 1.1 / (w * L))}롤")
    print("문·창 면적은 빼고, 무늬 맞춤이 있으면 로스를 더 잡으세요. " + REF)


def cmd_flooring(면적="", 박스면적="2.4", *_):
    """flooring 20 2.4 — 마루·장판 박스 수(로스 5%)."""
    A, b = _num(면적), _num(박스면적)
    if not A or not b or A <= 0 or b <= 0:
        return print("쓰는 법: flooring 면적㎡ [박스당 ㎡]   예: flooring 20 2.4")
    print(f"{A:g}㎡: 로스 5% 포함 {A * 1.05:.1f}㎡ → {math.ceil(A * 1.05 / b)}박스 (박스당 {b:g}㎡)")
    print("대각선·복잡한 방은 로스를 10% 안팎으로 늘리세요. " + REF)


# ------------------------------------------------------------------ 전자 회로 기초
def _nums(args):
    out = []
    for a in args:
        v = _num(a)
        if v is None or v <= 0:
            return None
        out.append(v)
    return out


def cmd_rpar(*저항):
    """rpar 100 220 — 저항 병렬 합성."""
    r = _nums(저항)
    if not r or len(r) < 2:
        return print("쓰는 법: rpar 저항1 저항2 [저항3 …]   예: rpar 100 220")
    print(f"병렬 합성 약 {1 / sum(1 / x for x in r):.2f}Ω (더 작은 저항 {min(r):g}Ω보다 항상 작음)")
    print("저항 허용오차(흔히 ±1~5%)와 정격 전력은 따로 확인하세요. " + REF)


def cmd_rser(*저항):
    """rser 100 220 — 저항 직렬 합성."""
    r = _nums(저항)
    if not r or len(r) < 2:
        return print("쓰는 법: rser 저항1 저항2 [저항3 …]   예: rser 100 220")
    print(f"직렬 합성 {sum(r):.2f}Ω")
    print("직렬이면 같은 전류가 흐르니 각 저항의 전력(I²R)이 정격 이내인지 보세요. " + REF)


def cmd_vdiv(입력V="", R1="", R2="", *_):
    """vdiv 12 10000 4700 — 전압 분배 출력(무부하)."""
    v, r1, r2 = _num(입력V), _num(R1), _num(R2)
    if not v or not r1 or not r2 or min(v, r1, r2) <= 0:
        return print("쓰는 법: vdiv 입력V R1(위) R2(아래)   예: vdiv 12 10000 4700")
    print(f"출력 약 {v * r2 / (r1 + r2):.3f}V (무부하), 흐르는 전류 약 {v / (r1 + r2) * 1000:.3f}mA")
    print("뒤에 부하가 붙으면 출력이 내려갑니다. 부하 저항은 R2보다 10배 이상 크게 잡는 것이 흔합니다. " + REF)


def cmd_timer555(R1="", R2="", 용량uF="", *_):
    """timer555 1000 10000 1 — 555 무안정 발진 주파수·듀티."""
    r1, r2, c = _num(R1), _num(R2), _num(용량uF)
    if not r1 or not r2 or not c or min(r1, r2, c) <= 0:
        return print("쓰는 법: timer555 R1Ω R2Ω 용량uF   예: timer555 1000 10000 1")
    C = c * 1e-6
    f = 1.44 / ((r1 + 2 * r2) * C)
    d = (r1 + r2) / (r1 + 2 * r2) * 100
    print(f"주파수 약 {f:.1f}Hz (주기 {1000 / f:.2f}ms), 켜짐 비율 약 {d:.0f}%")
    print("흔한 식(f=1.44/((R1+2R2)C))이며 부품 오차로 ±10% 이상 달라질 수 있습니다. 칩 사양서 확인. " + REF)


def cmd_pwm(듀티="", 전압V="", *_):
    """pwm 50 12 — PWM 듀티(%)와 전원 전압으로 평균 전압."""
    d, v = _num(듀티), _num(전압V)
    if d is None or not v or not (0 <= d <= 100) or v <= 0:
        return print("쓰는 법: pwm 듀티% 전압V   예: pwm 50 12")
    print(f"듀티 {d:g}%, 전원 {v:g}V: 평균 전압 약 {v * d / 100:.2f}V")
    print("평균 전압은 DC 모터·LED 밝기 감각에만 대응됩니다. 유도성 부하에는 환류 다이오드가 필요합니다. " + REF)


# ------------------------------------------------------------------ 현장 계산 도우미
def cmd_mix(총량="", 비율="", *_):
    """mix 300 2:1 — 총량을 비율(A:B[:C])로 나눠 각 성분의 양."""
    T = _num(총량)
    parts = []
    for p in str(비율).replace("대", ":").split(":"):
        v = _num(p)
        if v is None or v < 0:
            parts = []
            break
        parts.append(v)
    if not T or T <= 0 or len(parts) < 2 or sum(parts) <= 0:
        return print("쓰는 법: mix 총량 비율   예: mix 300 2:1   (에폭시·희석·시멘트 배합 등)")
    s = sum(parts)
    out = ", ".join(f"{chr(65 + i)} {T * p / s:.1f}" for i, p in enumerate(parts))
    print(f"총 {T:g}을 {'  :  '.join(f'{p:g}' for p in parts)}로 나누면: {out}")
    print("제품마다 혼합 비율이 무게비/부피비 중 어느 쪽인지 설명서를 확인하세요. " + REF)


def cmd_ratio(a="", b="", c="", *_):
    """ratio 10 25 40 — a:b = c:? 비례 계산(축척·환산)."""
    A, B, C = _num(a), _num(b), _num(c)
    if not A or B is None or C is None:
        return print("쓰는 법: ratio a b c   예: ratio 10 25 40   (10:25 = 40:?)")
    print(f"{A:g} : {B:g} = {C:g} : {C * B / A:.3f}  (배율 {B / A:.4g}배)")
    print("도면 축척 환산이면 scale 명령도 있습니다. " + REF)


def cmd_percent(기준="", 비교="", *_):
    """percent 80 100 — 기준값에서 비교값으로 증감률(%)."""
    a, b = _num(기준), _num(비교)
    if not a or b is None:
        return print("쓰는 법: percent 기준 비교   예: percent 80 100")
    d = (b - a) / abs(a) * 100
    print(f"{a:g} → {b:g}: {'+' if d >= 0 else ''}{d:.2f}% ({'증가' if d > 0 else '감소' if d < 0 else '변화 없음'}), 차이 {b - a:g}")
    print("거꾸로 몇 % 늘리면 얼마인지는 기준×(1+비율)로 계산합니다. " + REF)


def cmd_avg(*값):
    """avg 50.1 50.3 49.9 — 측정값 평균·편차·범위."""
    v = [_num(x) for x in 값]
    if len(v) < 2 or any(x is None for x in v):
        return print("쓰는 법: avg 값1 값2 [값3 …]   예: avg 50.1 50.3 49.9 50.2")
    n = len(v)
    m = sum(v) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    print(f"{n}개: 평균 {m:.4f}, 표준편차 {sd:.4f}, 최소 {min(v):g}, 최대 {max(v):g}, 범위 {max(v) - min(v):.4g}")
    print("출력물 치수 보정은 여러 곳을 재서 평균으로 하세요(shrink 로 수축 보정). 측정기 오차도 고려하세요. " + REF)


def cmd_hours(*시간):
    """hours 1h30m 45m 2h — 시간 합산(출력 시간 더하기)."""
    import re as _re
    total = 0
    for t in 시간:
        mt = _re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?", str(t).lower())
        if not mt or not (mt.group(1) or mt.group(2)):
            return print("쓰는 법: hours 1h30m 45m 2h   (h=시간, m=분)")
        total += float(mt.group(1) or 0) * 60 + float(mt.group(2) or 0)
    if not 시간:
        return print("쓰는 법: hours 1h30m 45m 2h   (h=시간, m=분)")
    print(f"합계 {int(total // 60)}시간 {total % 60:.0f}분 (총 {total:.0f}분 = {total / 60:.2f}시간)")
    print("슬라이서 출력 시간은 가속·냉각에 따라 실제와 차이가 날 수 있습니다. " + REF)


# ------------------------------------------------------------------ 도형 계산 더
def cmd_polygon(변수="", 한변="", *_):
    """polygon 6 20 — 정n각형 한 변 길이로 넓이·외접원·내접원."""
    n, s = _num(변수), _num(한변)
    if not n or not s or n < 3 or s <= 0 or int(n) != n:
        return print("쓰는 법: polygon 변수 한변길이   예: polygon 6 20")
    n = int(n)
    R = s / (2 * math.sin(math.pi / n))
    r = s / (2 * math.tan(math.pi / n))
    A = n * s * r / 2
    print(f"정{n}각형 한 변 {s:g}: 외접원 지름 {2 * R:.3f}, 내접원 지름(대변 거리) {2 * r:.3f}, 넓이 {A:.2f}, 한 각 {(n - 2) * 180 / n:.1f}°")
    print("육각 볼트 머리의 대변·대각 치수는 spec 사전 값을 쓰세요. " + REF)


def cmd_sector(반지름="", 각도="", *_):
    """sector 50 90 — 부채꼴 호 길이·넓이·현 길이."""
    r, a = _num(반지름), _num(각도)
    if not r or not a or r <= 0 or not (0 < a <= 360):
        return print("쓰는 법: sector 반지름 각도(도)   예: sector 50 90")
    th = math.radians(a)
    print(f"반지름 {r:g}, {a:g}°: 호 길이 {r * th:.3f}, 부채꼴 넓이 {r * r * th / 2:.2f}, 현 길이 {2 * r * math.sin(th / 2):.3f}, 활꼴 높이 {r * (1 - math.cos(th / 2)):.3f}")
    print("원뿔 전개도(부채꼴) 반지름·각도 계산에도 쓸 수 있습니다. " + REF)


def cmd_ellipse(장축="", 단축="", *_):
    """ellipse 100 60 — 타원 넓이와 둘레(라마누잔 근사)."""
    a, b = _num(장축), _num(단축)
    if not a or not b or a <= 0 or b <= 0:
        return print("쓰는 법: ellipse 장축지름 단축지름   예: ellipse 100 60")
    a, b = a / 2, b / 2
    h = ((a - b) / (a + b)) ** 2
    C = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
    print(f"넓이 {math.pi * a * b:.2f}, 둘레 약 {C:.2f}")
    print("둘레는 근사식이라 오차가 아주 작지만 정확한 값은 아닙니다. " + REF)


def cmd_hexnut(대변="", *_):
    """hexnut 10 — 육각 대변 거리로 대각 거리와 넓이(정육각형)."""
    w = _num(대변)
    if not w or w <= 0:
        return print("쓰는 법: hexnut 대변mm   예: hexnut 10")
    d = w / math.cos(math.radians(30))
    A = math.sqrt(3) / 2 * w * w
    print(f"대변 {w:g}: 대각(꼭짓점 사이) 약 {d:.3f}, 한 변 {d / 2:.3f}, 넓이 {A:.2f}")
    print("실제 볼트·너트 머리는 모서리를 깎아 대각이 이보다 작습니다(spec 사전 확인). " + REF)


def cmd_cylwall(바깥지름="", 안지름="", 높이="", *_):
    """cylwall 50 40 30 — 속 빈 원통(파이프·링)의 부피·옆면 넓이."""
    D, d, h = _num(바깥지름), _num(안지름), _num(높이)
    if not D or d is None or not h or d < 0 or d >= D or h <= 0:
        return print("쓰는 법: cylwall 바깥지름 안지름 높이   예: cylwall 50 40 30")
    V = math.pi / 4 * (D * D - d * d) * h
    print(f"부피 {V:.1f} (살 두께 {(D - d) / 2:g}), 바깥 옆면 {math.pi * D * h:.1f}, 안 옆면 {math.pi * d * h:.1f}, 윗면 고리 넓이 {math.pi / 4 * (D * D - d * d):.1f}")
    print("무게는 부피에 재료 밀도를 곱합니다(props·stock 참고). " + REF)


# ------------------------------------------------------------------ 3D 프린트 실무 계산
def cmd_fitcount(판가로="", 판세로="", 가로="", 세로="", 간격="5", *_):
    """fitcount 220 220 50 40 5 — 출력판(또는 재료판)에 직사각형이 몇 개 들어가는지."""
    W, H, w, h, g = _num(판가로), _num(판세로), _num(가로), _num(세로), _num(간격)
    if not W or not H or not w or not h or g is None or min(W, H, w, h) <= 0 or g < 0:
        return print("쓰는 법: fitcount 판가로 판세로 가로 세로 [간격]   예: fitcount 220 220 50 40 5")

    def cnt(a, b):
        return int((a + g) // (b + g)) if a >= b else 0
    n1 = cnt(W, w) * cnt(H, h)
    n2 = cnt(W, h) * cnt(H, w)
    best = max(n1, n2)
    print(f"{W:g}×{H:g}에 {w:g}×{h:g} (간격 {g:g}): 그대로 {n1}개, 90° 돌려서 {n2}개 → 최대 {best}개 (채움 {best * w * h / (W * H) * 100:.0f}%)")
    print("단순 격자 배치 기준입니다. 한 판에 여러 개 뽑으면 한 개 실패가 전체에 영향 줄 수 있습니다. " + REF)


def cmd_nozzle(노즐mm="", *_):
    """nozzle 0.4 — 노즐 지름으로 흔한 선폭·층 높이 범위."""
    d = _num(노즐mm)
    if not d or d <= 0:
        return print("쓰는 법: nozzle 노즐지름mm   예: nozzle 0.4")
    print(f"노즐 {d:g}mm: 선폭 흔히 {d * 1.0:.2f}~{d * 1.2:.2f}mm, 층 높이 흔히 {d * 0.25:.2f}~{d * 0.75:.2f}mm, 표면 디테일 한계는 대략 노즐 지름 정도")
    print("흔한 가이드일 뿐이니 슬라이서·프린터 사양에 맞추세요. 벽 두께는 선폭의 정수배로 잡으면 깔끔합니다. " + REF)


def cmd_walls(선폭="", 벽수="", *_):
    """walls 0.45 3 — 선폭과 벽(둘레) 수로 벽 두께, 또는 원하는 두께에 필요한 벽 수."""
    w, n = _num(선폭), _num(벽수)
    if not w or w <= 0 or not n or n <= 0:
        return print("쓰는 법: walls 선폭 벽수   예: walls 0.45 3   (원하는 두께를 넣으면 벽 수가 나옵니다: walls 0.45 1.2mm)")
    if "mm" in str(벽수):
        print(f"두께 {n:g}mm에는 선폭 {w:g}로 벽 {math.ceil(n / w - 1e-9)}줄 필요 (정확히는 {n / w:.2f}줄)")
    else:
        print(f"벽 {int(n)}줄 × 선폭 {w:g} = 두께 약 {n * w:.2f}mm")
    print("설계지침 최소 벽 두께는 1.2mm입니다. " + REF)


def cmd_topbottom(층높이="", 층수="", *_):
    """topbottom 0.2 5 — 윗면·바닥 층 수와 층 높이로 두께."""
    h, n = _num(층높이), _num(층수)
    if not h or h <= 0 or not n or n <= 0:
        return print("쓰는 법: topbottom 층높이 층수   예: topbottom 0.2 5")
    print(f"{n:g}층 × {h:g}mm = 윗면·바닥 두께 {n * h:.2f}mm")
    print("윗면이 매끈하려면 보통 0.8mm 이상, 물이 닿는 용기는 더 두껍게 하세요. " + REF)


def cmd_overhang(각도="", *_):
    """overhang 45 — 오버행 각도로 서포트 필요 여부 판단 안내."""
    a = _num(각도)
    if a is None or not (0 <= a <= 90):
        return print("쓰는 법: overhang 각도(수직에서 벌어진 도, 0~90)   예: overhang 45")
    if a <= 45:
        msg = "대부분 서포트 없이 출력됩니다."
    elif a <= 60:
        msg = "표면이 거칠어질 수 있고 프린터·냉각에 따라 서포트가 필요할 수 있습니다."
    else:
        msg = "서포트가 필요하거나 방향을 바꾸는 편이 좋습니다. 수평 평면은 브릿지 거리를 확인하세요."
    print(f"수직에서 {a:g}° 벌어진 면: {msg}")
    print("흔히 45° 안팎을 기준으로 삼습니다. 프린터·냉각·재료마다 달라 시험 출력으로 확인하세요(check 명령). " + REF)


# ------------------------------------------------------------------ 통신·영상 설비 계산
def cmd_dbm(값="", *_):
    """dbm 0 / dbm 10mW — dBm ↔ mW 변환."""
    s = str(값).lower()
    if not s:
        return print("쓰는 법: dbm 20   (dBm→mW)  또는  dbm 100mw   (mW→dBm)")
    if s.endswith("mw"):
        mw = _num(s[:-2])
        if not mw or mw <= 0:
            return print("쓰는 법: dbm 100mw")
        print(f"{mw:g}mW = {10 * math.log10(mw):.2f}dBm")
    else:
        d = _num(s)
        if d is None:
            return print("쓰는 법: dbm 20")
        print(f"{d:g}dBm = {10 ** (d / 10):.4g}mW")
    print("광·무선 수신 감도·손실 계산에 씁니다(3dB 감소 = 절반). " + REF)


def cmd_bitrate(크기="", 속도="", *_):
    """bitrate 500MB 100Mbps — 파일 크기와 속도로 전송 시간."""
    import re as _re
    mt = _re.fullmatch(r"([\d.]+)\s*(kb|mb|gb|tb)", str(크기).lower())
    ms = _re.fullmatch(r"([\d.]+)\s*(kbps|mbps|gbps)", str(속도).lower())
    if not mt or not ms:
        return print("쓰는 법: bitrate 크기(KB|MB|GB|TB) 속도(Kbps|Mbps|Gbps)   예: bitrate 500MB 100Mbps")
    size_bits = float(mt.group(1)) * {"kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12}[mt.group(2)] * 8
    bps = float(ms.group(1)) * {"kbps": 1e3, "mbps": 1e6, "gbps": 1e9}[ms.group(2)]
    if bps <= 0:
        return print("속도는 0보다 커야 합니다.")
    t = size_bits / bps
    print(f"{크기} ÷ {속도} = 약 {t:.1f}초 ({t / 60:.1f}분), 실제는 오버헤드로 보통 10~30% 더 걸립니다")
    print("저장 용량은 8비트=1바이트로 계산했습니다(1MB=1,000,000바이트 기준). " + REF)


def cmd_cctv(대수="", 해상도Mbps="", 일수="", *_):
    """cctv 16 4 30 — CCTV 대수·카메라당 Mbps·보관 일수로 필요한 저장 용량."""
    n, b, d = _num(대수), _num(해상도Mbps), _num(일수)
    if not n or not b or not d or min(n, b, d) <= 0:
        return print("쓰는 법: cctv 대수 카메라당Mbps 보관일수   예: cctv 16 4 30   (상시 녹화 기준)")
    tb = n * b * 1e6 / 8 * 86400 * d / 1e12
    print(f"{n:g}대 × {b:g}Mbps × {d:g}일 상시 녹화 ≈ {tb:.2f}TB (여유 20% 더하면 {tb * 1.2:.2f}TB)")
    print("움직임 녹화·압축 방식(H.265 등)에 따라 크게 줄 수 있습니다. 법정 보관 기준은 현행 확인. " + REF)


def cmd_poe(*와트):
    """poe 6.5 12.95 15.4 — PoE 장비 소비 전력 합과 스위치 예산 판단."""
    w = []
    for a in 와트:
        v = _num(a)
        if v is None or v <= 0:
            return print("쓰는 법: poe 장비1W 장비2W …   예: poe 6.5 12.95 15.4")
        w.append(v)
    if not w:
        return print("쓰는 법: poe 장비1W 장비2W …   예: poe 6.5 12.95 15.4")
    s = sum(w)
    print(f"장비 {len(w)}대 합계 {s:.2f}W → 스위치 PoE 예산은 최소 {s * 1.2:.1f}W(여유 20%) 이상으로 고르세요")
    print("PoE 급전 등급(802.3af 15.4W / at 30W / bt 60·90W)과 케이블 길이(최대 100m)도 확인하세요. " + REF)


def cmd_wavelen(주파수GHz="", *_):
    """wavelen 2.4 — 주파수(GHz)로 파장·안테나 1/4 길이."""
    f = _num(주파수GHz)
    if not f or f <= 0:
        return print("쓰는 법: wavelen 주파수GHz   예: wavelen 2.4")
    lam = 299.792458 / f
    print(f"{f:g}GHz: 파장 {lam:.1f}mm, 1/4 파장 안테나 {lam / 4:.1f}mm, 1/2 파장 {lam / 2:.1f}mm")
    print("실제 안테나는 도체·유전체 영향으로 짧아집니다. 전파법 적합 인증이 필요한 제품은 별도 확인. " + REF)


# ------------------------------------------------------------------ 변환·에너지
def cmd_temp(값="", 단위="C", *_):
    """temp 100 C — 섭씨·화씨·켈빈 변환."""
    v = _num(값)
    u = str(단위).upper().replace("℃", "C").replace("℉", "F")
    if v is None or u not in ("C", "F", "K"):
        return print("쓰는 법: temp 값 C|F|K   예: temp 200 C")
    c = v if u == "C" else (v - 32) * 5 / 9 if u == "F" else v - 273.15
    print(f"{c:.1f}℃ = {c * 9 / 5 + 32:.1f}℉ = {c + 273.15:.1f}K")
    print("3D 프린트 노즐·베드 온도는 재료 사양서 기준을 따르세요. " + REF)


def cmd_press(값="", 단위="bar", *_):
    """press 6 bar — 압력 단위 변환(bar·MPa·kPa·psi·kgf/cm²)."""
    v = _num(값)
    f = {"bar": 1e5, "mpa": 1e6, "kpa": 1e3, "pa": 1.0, "psi": 6894.757, "kgf": 98066.5, "atm": 101325.0}
    u = str(단위).lower().replace("kgf/cm²", "kgf").replace("kgf/cm2", "kgf")
    if v is None or u not in f:
        return print("쓰는 법: press 값 bar|MPa|kPa|Pa|psi|kgf|atm   예: press 6 bar")
    pa = v * f[u]
    print(f"{v:g}{단위} = {pa / 1e5:.4g}bar = {pa / 1e6:.4g}MPa = {pa / 1e3:.4g}kPa = {pa / 6894.757:.4g}psi = {pa / 98066.5:.4g}kgf/cm²")
    print("게이지 압력과 절대 압력을 구분하세요. 압력 용기·배관은 법정 검사 기준을 확인. " + REF)


def cmd_kwh(전력W="", 시간="", *_):
    """kwh 1500 3.5 — 전력(W)과 사용 시간(h)으로 전력량(kWh)."""
    w, h = _num(전력W), _num(시간)
    if not w or not h or w <= 0 or h <= 0:
        return print("쓰는 법: kwh 전력W 시간h   예: kwh 1500 3.5")
    e = w * h / 1000
    print(f"{w:g}W × {h:g}시간 = {e:.3f}kWh ({e * 3.6:.2f}MJ), 한 달 30일 매일 쓰면 {e * 30:.1f}kWh")
    print("금액은 요금제·누진·시간대에 따라 달라 어림하지 않습니다. 정격 소비 전력 기준 계산입니다. " + REF)


def cmd_aircon(평수="", *_):
    """aircon 15 — 방 평수로 냉방 능력 어림(흔한 기준 약 평당 500~600W)."""
    p = _num(평수)
    if not p or p <= 0:
        return print("쓰는 법: aircon 평수   예: aircon 15")
    lo, hi = p * 450, p * 650
    print(f"{p:g}평: 냉방 능력 약 {lo:.0f}~{hi:.0f}W (약 {lo * 3.412:.0f}~{hi * 3.412:.0f}BTU/h) 이상 권장")
    print("단열·향·햇빛·사람 수·천장 높이에 따라 크게 달라지는 대략 값입니다. 설치 기준은 제조사·설비 전문가 확인. " + REF)


def cmd_kmh(값="", 단위="kmh", *_):
    """kmh 100 kmh — 속도 변환(km/h·m/s·mph·노트)."""
    v = _num(값)
    f = {"kmh": 1 / 3.6, "ms": 1.0, "mph": 0.44704, "knot": 0.514444, "kt": 0.514444}
    u = str(단위).lower().replace("km/h", "kmh").replace("m/s", "ms")
    if v is None or u not in f:
        return print("쓰는 법: kmh 값 kmh|ms|mph|knot   예: kmh 100 kmh")
    ms = v * f[u]
    print(f"{v:g}{단위} = {ms * 3.6:.2f}km/h = {ms:.3f}m/s = {ms / 0.44704:.2f}mph = {ms / 0.514444:.2f}노트")
    print("이송 속도는 mm/분, 컨베이어는 m/분이라 단위를 맞춰 보세요(m/분 = m/s × 60). " + REF)


# ------------------------------------------------------------------ 체결·구조 간이 계산
_WASH = {"M3": (3.2, 7, 0.5), "M4": (4.3, 9, 0.8), "M5": (5.3, 10, 1.0), "M6": (6.4, 12, 1.6),
         "M8": (8.4, 16, 1.6), "M10": (10.5, 20, 2.0), "M12": (13.0, 24, 2.5)}


def cmd_washer(나사="", *_):
    """washer M6 — 평와셔 안지름·바깥지름·두께(ISO 7089 계열 흔한 값)."""
    k = str(나사).upper()
    if k not in _WASH:
        return print("쓰는 법: washer M3|M4|M5|M6|M8|M10|M12   예: washer M6")
    d1, d2, h = _WASH[k]
    print(f"{k} 평와셔: 안지름 {d1:g}, 바깥지름 {d2:g}, 두께 {h:g} (mm)")
    print("규격·등급(소형·대형)에 따라 다릅니다. 현행 KS B ISO 7089 등 원문 확인. " + REF)


def cmd_shear(힘N="", 지름mm="", 개수="1", *_):
    """shear 2000 6 2 — 핀·볼트 전단 응력(MPa)."""
    F, d, n = _num(힘N), _num(지름mm), _num(개수)
    if not F or not d or not n or min(F, d, n) <= 0:
        return print("쓰는 법: shear 힘N 지름mm [개수]   예: shear 2000 6 2")
    A = n * math.pi / 4 * d * d
    print(f"{F:g}N ÷ (지름 {d:g}mm {n:g}개, 단면적 {A:.1f}mm²) = 전단 응력 약 {F / A:.1f}MPa")
    print("한 면 전단 기준입니다(이중 전단이면 면 수를 곱해 개수에 넣으세요). 허용 응력은 재료·안전율로 정합니다. " + REF)


def cmd_bearp(힘N="", 지름mm="", 두께mm="", *_):
    """bearp 2000 6 4 — 구멍·핀 접촉 압력(지압 응력, MPa)."""
    F, d, t = _num(힘N), _num(지름mm), _num(두께mm)
    if not F or not d or not t or min(F, d, t) <= 0:
        return print("쓰는 법: bearp 힘N 지름mm 두께mm   예: bearp 2000 6 4")
    print(f"{F:g}N ÷ ({d:g}×{t:g}mm) = 지압 응력 약 {F / (d * t):.1f}MPa")
    print("플라스틱 구멍은 지압에 약해 금속 와셔를 쓰거나 두께를 늘리세요. " + REF)


def cmd_sf(강도="", 응력="", *_):
    """sf 50 12 — 재료 강도와 걸리는 응력으로 안전율."""
    S, s = _num(강도), _num(응력)
    if not S or not s or S <= 0 or s <= 0:
        return print("쓰는 법: sf 강도 응력   예: sf 50 12   (같은 단위, MPa)")
    k = S / s
    print(f"안전율 {S:g} ÷ {s:g} = {k:.2f}배 → {'여유 부족 (2배 미만)' if k < 2 else '2배 이상'}")
    print("3D 프린트 부품은 적층 방향 약화·크리프로 이 값을 크게 낮춰 봐야 합니다. 안전과 관련되면 시험이 필요합니다. " + REF)


def cmd_weld(다리길이="", 용접길이="", *_):
    """weld 6 100 — 필릿 용접 목 두께·유효 단면적."""
    a, L = _num(다리길이), _num(용접길이)
    if not a or not L or a <= 0 or L <= 0:
        return print("쓰는 법: weld 다리길이mm 용접길이mm   예: weld 6 100")
    t = a / math.sqrt(2)
    print(f"다리 {a:g}mm 필릿: 목 두께 약 {t:.2f}mm, 길이 {L:g}mm 유효 면적 약 {t * L:.1f}mm²")
    print("끝부분(크레이터) 손실·허용 응력·검사는 용접 시방서와 전문가 확인. " + REF)


# ------------------------------------------------------------------ 탱크·펌프·환기·좌굴
def cmd_tank(지름cm="", 높이cm="", *_):
    """tank 50 100 — 원통 탱크 용량(L)."""
    d, h = _num(지름cm), _num(높이cm)
    if not d or not h or d <= 0 or h <= 0:
        return print("쓰는 법: tank 지름cm 높이cm   예: tank 50 100")
    V = math.pi / 4 * d * d * h / 1000
    print(f"지름 {d:g}cm × 높이 {h:g}cm 원통: 약 {V:.1f}L, 물 무게 약 {V:.0f}kg, 높이 1cm당 {math.pi / 4 * d * d / 1000:.2f}L")
    print("벽 두께·바닥 형상(접시형 등)·여유 높이는 뺐습니다. 식품·식수용은 재질 인증 확인. " + REF)


def cmd_fill(용량L="", 유량Lmin="", *_):
    """fill 200 12 — 용량을 채우는 시간."""
    V, q = _num(용량L), _num(유량Lmin)
    if not V or not q or V <= 0 or q <= 0:
        return print("쓰는 법: fill 용량L 유량L/분   예: fill 200 12")
    t = V / q
    print(f"{V:g}L ÷ {q:g}L/분 = 약 {t:.1f}분 ({t / 60:.2f}시간)")
    print("수압이 변하면 유량도 변합니다. 넘침 방지 장치를 두세요. " + REF)


def cmd_pump(유량Lmin="", 양정m="", 효율="0.5", *_):
    """pump 30 10 0.5 — 펌프 유량·양정으로 필요한 동력(수동력·축동력)."""
    q, H, e = _num(유량Lmin), _num(양정m), _num(효율)
    if not q or not H or not e or min(q, H, e) <= 0 or e > 1:
        return print("쓰는 법: pump 유량L/분 양정m [효율]   예: pump 30 10 0.5")
    Pw = 1000 * 9.80665 * (q / 60000) * H
    print(f"수동력 약 {Pw:.1f}W, 효율 {e:g}면 축동력 약 {Pw / e:.1f}W")
    print("양정에는 높이 차 + 배관 손실(flow 참고)을 더해야 합니다. 모터는 이보다 20~30% 큰 것을 고르는 편입니다. " + REF)


def cmd_vent(가로m="", 세로m="", 높이m="", 횟수h="6", *_):
    """vent 5 4 2.4 6 — 방 환기 풍량(시간당 N회 기준)."""
    a, b, h, n = _num(가로m), _num(세로m), _num(높이m), _num(횟수h)
    if not a or not b or not h or not n or min(a, b, h, n) <= 0:
        return print("쓰는 법: vent 가로m 세로m 높이m [시간당 횟수]   예: vent 5 4 2.4 6")
    V = a * b * h
    q = V * n
    print(f"방 부피 {V:.1f}㎥ × 시간당 {n:g}회 = {q:.0f}㎥/h ({q / 60:.1f}㎥/분)")
    print("필요 환기 횟수는 용도(주방·화장실·사무실)와 법규에 따라 다릅니다. 현행 설비 기준 확인. " + REF)


def cmd_buckle(길이mm="", 폭mm="", 두께mm="", 탄성MPa="2500", *_):
    """buckle 300 10 5 2500 — 눌리는 가는 기둥의 오일러 좌굴 하중(양끝 핀 지지)."""
    L, b, t, E = _num(길이mm), _num(폭mm), _num(두께mm), _num(탄성MPa)
    if not L or not b or not t or not E or min(L, b, t, E) <= 0:
        return print("쓰는 법: buckle 길이mm 폭mm 두께mm [탄성MPa]   예: buckle 300 10 5 2500   (PLA 약 2500~3500)")
    I = min(b, t) ** 3 * max(b, t) / 12
    P = math.pi ** 2 * E * I / (L * L)
    print(f"길이 {L:g}, 단면 {b:g}×{t:g}, E {E:g}MPa: 임계 좌굴 하중 약 {P:.0f}N (약 {P / 9.80665:.1f}kgf), 안전율 2 이상이면 {P / 2:.0f}N 이하만")
    print("양끝이 고정이면 더 크고, 한쪽 자유면 1/4 수준입니다. 3D 프린트는 적층 방향·결함으로 더 낮을 수 있어 시험이 필요합니다. " + REF)


# ------------------------------------------------------------------ 화면·카메라·영상
def cmd_ppi(가로px="", 세로px="", 인치="", *_):
    """ppi 1920 1080 24 — 해상도와 화면 대각선(인치)으로 화소 밀도·실제 가로세로."""
    w, h, d = _num(가로px), _num(세로px), _num(인치)
    if not w or not h or not d or min(w, h, d) <= 0:
        return print("쓰는 법: ppi 가로px 세로px 대각선인치   예: ppi 1920 1080 24")
    diag = math.hypot(w, h)
    p = diag / d
    W, H = w / diag * d * 25.4, h / diag * d * 25.4
    print(f"{w:g}×{h:g}px, {d:g}인치: {p:.1f}ppi, 화면 실제 크기 약 {W:.0f}×{H:.0f}mm (화소 한 칸 {25.4 / p:.3f}mm)")
    print("베젤(테두리)은 포함하지 않았습니다. " + REF)


def cmd_aspect(가로="", 세로="", 새가로="", *_):
    """aspect 1920 1080 1280 — 화면비와, 새 가로에 맞춘 세로."""
    w, h = _num(가로), _num(세로)
    if not w or not h or w <= 0 or h <= 0:
        return print("쓰는 법: aspect 가로 세로 [새 가로]   예: aspect 1920 1080 1280")
    g = math.gcd(int(round(w)), int(round(h)))
    print(f"화면비 {int(round(w)) // g}:{int(round(h)) // g} (가로÷세로 = {w / h:.3f})")
    nw = _num(새가로)
    if nw and nw > 0:
        print(f"가로 {nw:g}이면 세로 {nw * h / w:.1f} (비율 유지)")
    print("정수가 아닌 값은 가장 가까운 정수로 보고 계산했습니다. " + REF)


def cmd_fov(센서폭mm="", 초점거리mm="", *_):
    """fov 36 50 — 센서 폭과 초점거리로 화각."""
    s, f = _num(센서폭mm), _num(초점거리mm)
    if not s or not f or s <= 0 or f <= 0:
        return print("쓰는 법: fov 센서폭mm 초점거리mm   예: fov 36 50   (풀프레임 가로 36mm)")
    a = 2 * math.degrees(math.atan(s / (2 * f)))
    print(f"센서 {s:g}mm, 초점거리 {f:g}mm: 화각 약 {a:.1f}°")
    print("센서의 가로·세로·대각선에 따라 값이 다릅니다(가로폭을 넣으면 가로 화각). " + REF)


def cmd_throw(거리m="", 투사비="1.5", *_):
    """throw 3 1.5 — 프로젝터 거리와 투사비로 화면 폭, 또는 원하는 폭(w뒤에 숫자)에 필요한 거리."""
    s = str(거리m)
    r = _num(투사비)
    if not r or r <= 0:
        return print("쓰는 법: throw 거리m [투사비]   예: throw 3 1.5   (원하는 폭으로 거리 구하기: throw w2 1.5)")
    if s.lower().startswith("w"):
        w = _num(s[1:])
        if not w or w <= 0:
            return print("예: throw w2 1.5  (화면 폭 2m)")
        print(f"화면 폭 {w:g}m를 만들려면 투사 거리 약 {w * r:.2f}m (투사비 {r:g})")
    else:
        d = _num(s)
        if not d or d <= 0:
            return print("쓰는 법: throw 거리m [투사비]   예: throw 3 1.5")
        print(f"거리 {d:g}m, 투사비 {r:g}: 화면 폭 약 {d / r:.2f}m (16:9면 높이 {d / r * 9 / 16:.2f}m, 대각선 {d / r * math.hypot(16, 9) / 16 / 0.0254:.0f}인치)")
    print("투사비는 제품 사양서 값을 쓰세요. 줌 제품은 범위가 있습니다. " + REF)


def cmd_frames(초="", fps="30", *_):
    """frames 90 30 — 길이(초)와 fps로 프레임 수, 또는 프레임 수로 길이."""
    t, f = _num(초), _num(fps)
    if not t or not f or t <= 0 or f <= 0:
        return print("쓰는 법: frames 초 fps   예: frames 90 30")
    n = t * f
    print(f"{t:g}초 × {f:g}fps = {n:.0f}프레임, 프레임 간격 {1000 / f:.1f}ms")
    print("가변 프레임·드롭프레임(29.97) 영상은 실제와 조금 다를 수 있습니다. " + REF)


# ------------------------------------------------------------------ 건축 마감·기초 물량
def cmd_mortar(면적="", 두께mm="", *_):
    """mortar 20 20 — 미장·바닥 모르타르 물량(1:3 기준 어림)."""
    a, t = _num(면적), _num(두께mm)
    if not a or not t or a <= 0 or t <= 0:
        return print("쓰는 법: mortar 면적㎡ 두께mm   예: mortar 20 20")
    v = a * t / 1000
    vl = v * 1.1
    kg = vl * 500
    print(f"모르타르 약 {v:.2f}㎥ (손실 10% 포함 {vl:.2f}㎥): 시멘트 약 {kg:.0f}kg (40kg 포대 {math.ceil(kg / 40)}포), 모래 약 {vl * 1.1:.2f}㎥")
    print("1:3 배합 어림(시멘트 약 500kg/㎥)이라 배합·현장 조건에 따라 다릅니다. 품셈은 현행 기준 확인. " + REF)


def cmd_gravel(면적="", 두께mm="", 밀도="1.6", *_):
    """gravel 10 100 1.6 — 자갈·골재 깔기 부피와 무게(톤)."""
    a, t, d = _num(면적), _num(두께mm), _num(밀도)
    if not a or not t or not d or min(a, t, d) <= 0:
        return print("쓰는 법: gravel 면적㎡ 두께mm [밀도 t/㎥]   예: gravel 10 100 1.6")
    v = a * t / 1000
    print(f"부피 {v:.2f}㎥, 무게 약 {v * d:.2f}톤 (다짐·손실 20% 더하면 {v * 1.2:.2f}㎥ / {v * 1.2 * d:.2f}톤)")
    print("골재 종류에 따라 밀도가 1.4~1.8t/㎥로 다릅니다. " + REF)


def cmd_footing(길이m="", 폭m="", 높이m="", *_):
    """footing 20 0.6 0.4 — 줄기초 콘크리트 물량."""
    L, w, h = _num(길이m), _num(폭m), _num(높이m)
    if not L or not w or not h or min(L, w, h) <= 0:
        return print("쓰는 법: footing 길이m 폭m 높이m   예: footing 20 0.6 0.4")
    v = L * w * h
    print(f"콘크리트 {v:.2f}㎥ (할증 5% 포함 {v * 1.05:.2f}㎥), 레미콘 1대 6㎥ 기준 약 {v * 1.05 / 6:.1f}대")
    print("철근·거푸집은 별도입니다. 기초 크기·깊이는 구조 설계와 지반 조건에 따릅니다. " + REF)


def cmd_slab(두께mm="", *_):
    """slab 150 — 철근콘크리트 슬래브 자중(고정하중)."""
    t = _num(두께mm)
    if not t or t <= 0:
        return print("쓰는 법: slab 두께mm   예: slab 150")
    kn = 24 * t / 1000
    print(f"두께 {t:g}mm 철근콘크리트: 자중 약 {kn:.2f}kN/㎡ (약 {kn * 101.97:.0f}kgf/㎡)")
    print("철근콘크리트 단위 중량 24kN/㎥ 기준입니다. 마감·활하중·구조 검토는 구조기술사 영역입니다. " + REF)


def cmd_insul(두께mm="", 열전도율="0.035", *_):
    """insul 100 0.035 — 단열재 한 겹의 열저항 R과 U값."""
    t, k = _num(두께mm), _num(열전도율)
    if not t or not k or t <= 0 or k <= 0:
        return print("쓰는 법: insul 두께mm 열전도율W/mK   예: insul 100 0.035")
    R = t / 1000 / k
    print(f"두께 {t:g}mm, 열전도율 {k:g}: R {R:.2f}㎡K/W, 이 층만의 U {1 / R:.2f}W/㎡K")
    print("벽 전체 U값은 다른 층·표면 열저항을 합해야 합니다(heatloss 참고). 단열 기준은 현행 건축물 에너지 기준 확인. " + REF)


# ------------------------------------------------------------------ 가구·목공 현장
def cmd_jae(가로mm="", 세로mm="", 길이mm="", *_):
    """jae 100 100 3600 — 목재 부피를 ㎥와 재(才)로."""
    a, b, c = _num(가로mm), _num(세로mm), _num(길이mm)
    if not a or not b or not c or min(a, b, c) <= 0:
        return print("쓰는 법: jae 가로mm 세로mm 길이mm   예: jae 100 100 3600")
    v = a * b * c / 1e9
    jae = v / 0.003339
    print(f"{a:g}×{b:g}×{c:g}mm = {v:.4f}㎥ = 약 {jae:.1f}재 (1재 = 1치×1치×12자 ≈ 0.003339㎥)")
    print("가격은 어림하지 않습니다. 실제 거래 치수(대패 전·후)는 업체에 확인하세요. " + REF)


def cmd_shelf(전체높이mm="", 판개수="", 판두께mm="", *_):
    """shelf 1800 5 18 — 윗판·밑판 포함 판 개수로 칸 높이."""
    H, n, t = _num(전체높이mm), _num(판개수), _num(판두께mm)
    if not H or not n or not t or n < 2 or min(H, t) <= 0:
        return print("쓰는 법: shelf 전체높이mm 판개수(윗·밑판 포함, 2 이상) 판두께mm   예: shelf 1800 5 18")
    n = int(n)
    gap = (H - n * t) / (n - 1)
    if gap <= 0:
        return print("판이 너무 많거나 두꺼워 칸이 나오지 않습니다.")
    print(f"판 {n}장 × {t:g}mm, 전체 {H:g}mm: 칸 {n - 1}개, 칸 안 높이 {gap:.1f}mm씩")
    print("책 칸은 보통 250~350mm, 선반 가운데 처짐은 span과 재료를 확인하세요(beam). " + REF)


def cmd_screwn(길이mm="", 간격mm="", *_):
    """screwn 1200 200 — 한 줄에 박는 나사·못 개수(양끝 포함)."""
    L, s = _num(길이mm), _num(간격mm)
    if not L or not s or L <= 0 or s <= 0:
        return print("쓰는 법: screwn 길이mm 간격mm   예: screwn 1200 200")
    n = int(L // s) + 1
    rest = L - (n - 1) * s
    print(f"길이 {L:g}mm에 간격 {s:g}mm: 양끝 포함 {n}개 (남는 길이 {rest:g}mm)")
    print("남는 길이가 크면 간격을 조금 줄여 균등 배치하세요(균등이면 간격 " + f"{L / (n - 1) if n > 1 else 0:.1f}mm). " + REF)


def cmd_ergo(대상="", *_):
    """ergo 책상 — 가구·인체 흔한 치수 범위."""
    t = {
        "의자": "의자 좌면 높이 400~450mm, 좌면 깊이 380~450mm, 등받이 높이 300~500mm",
        "책상": "책상 높이 700~740mm, 깊이 600~750mm, 무릎 공간 높이 600mm 이상",
        "싱크": "싱크대 상판 높이 850~900mm(키에 따라), 깊이 600mm 안팎",
        "문": "문 통과 높이 2100mm 안팎, 폭 800~900mm(휠체어 유효 폭 800mm 이상)",
        "난간": "난간 높이 900~1200mm(장소·법규별), 살 간격 100mm 이하",
        "계단": "계단 챌판 150~180mm, 디딤판 260~300mm(법규별 현행 확인)",
    }
    if 대상 not in t:
        return print("쓰는 법: ergo 의자|책상|싱크|문|난간|계단")
    print(t[대상])
    print("흔한 값 범위입니다. 용도·사용자·법규에 맞춰 현행 기준을 확인하세요. " + REF)


def cmd_ladder(높이m="", *_):
    """ladder 4 — 사다리를 벽에 기댈 때 바닥 이격(4:1 안내)."""
    h = _num(높이m)
    if not h or h <= 0:
        return print("쓰는 법: ladder 기대는 높이m   예: ladder 4")
    d = h / 4
    ang = math.degrees(math.atan2(h, d))
    print(f"벽에 기대는 높이 {h:g}m: 바닥에서 벽까지 약 {d:.2f}m 띄우기 (각도 약 {ang:.1f}°, 사다리 길이 약 {math.hypot(h, d):.2f}m 이상 + 위로 약 1m 여유)")
    print("4:1 규칙은 일반 안내입니다. 현장 안전 기준·사다리 사양서를 우선하세요. " + REF)


# ------------------------------------------------------------------ 구동·기구
def cmd_chain(잇수1="", 잇수2="", 중심거리mm="", 피치mm="12.7", *_):
    """chain 17 34 400 12.7 — 체인 링크 수(롤러체인 근사식)."""
    n1, n2, c, p = _num(잇수1), _num(잇수2), _num(중심거리mm), _num(피치mm)
    if not n1 or not n2 or not c or not p or min(n1, n2, c, p) <= 0:
        return print("쓰는 법: chain 잇수1 잇수2 중심거리mm [피치mm]   예: chain 17 34 400 12.7")
    L = 2 * c / p + (n1 + n2) / 2 + ((n2 - n1) / (2 * math.pi)) ** 2 * p / c
    even = math.ceil(L / 2 - 1e-9) * 2
    print(f"체인 길이 약 {L:.1f}링크 → 짝수 {even}링크 (피치 {p:g}mm, 체인 전체 약 {even * p:.0f}mm), 속도비 {max(n1, n2) / min(n1, n2):.2f}:1")
    print("링크 수는 짝수로 쓰면 이음 링크가 편합니다. 실제 중심거리는 장력 조절 여유를 두세요. " + REF)


def cmd_wheel(지름mm="", rpm="", *_):
    """wheel 100 200 — 바퀴 지름과 회전수로 이동 속도."""
    d, n = _num(지름mm), _num(rpm)
    if not d or not n or d <= 0 or n <= 0:
        return print("쓰는 법: wheel 지름mm rpm   예: wheel 100 200")
    v = math.pi * d / 1000 * n / 60
    print(f"지름 {d:g}mm, {n:g}rpm: {v:.3f}m/s = {v * 3.6:.2f}km/h")
    print("미끄러짐·바퀴 변형은 반영하지 않았습니다. " + REF)


def cmd_geartrain(*쌍):
    """geartrain 20:60 15:45 — 기어열 총 감속비(구동:피동 잇수 쌍들)."""
    r = 1.0
    if not 쌍:
        return print("쓰는 법: geartrain 구동:피동 구동:피동 …   예: geartrain 20:60 15:45")
    for s in 쌍:
        try:
            a, b = (float(x) for x in str(s).split(":"))
        except ValueError:
            return print("쓰는 법: geartrain 20:60 15:45   (구동 잇수:피동 잇수)")
        if a <= 0 or b <= 0:
            return print("잇수는 0보다 커야 합니다.")
        r *= b / a
    print(f"총 감속비 {r:.2f}:1 (입력 {r:.2f}회전에 출력 1회전, 입력 1회전당 출력 {1 / r:.3f}회전)")
    print("효율 손실·백래시는 반영하지 않았습니다. 3D 프린트 기어는 마모에 약합니다. " + REF)


def cmd_crank(반지름mm="", rpm="", *_):
    """crank 25 3000 — 크랭크 반지름으로 행정과 평균 피스톤 속도."""
    r, n = _num(반지름mm), _num(rpm)
    if not r or not n or r <= 0 or n <= 0:
        return print("쓰는 법: crank 반지름mm rpm   예: crank 25 3000")
    s = 2 * r
    v = 2 * s / 1000 * n / 60
    print(f"크랭크 반지름 {r:g}mm → 행정 {s:g}mm, {n:g}rpm에서 평균 속도 {v:.2f}m/s")
    print("연결봉 각도에 따른 순간 속도는 평균과 다릅니다. " + REF)


def cmd_motorsel(토크Nm="", rpm="", 안전율="1.5", *_):
    """motorsel 2 1500 1.5 — 필요 토크·회전수로 모터 출력 어림."""
    T, n, k = _num(토크Nm), _num(rpm), _num(안전율)
    if not T or not n or not k or min(T, n, k) <= 0:
        return print("쓰는 법: motorsel 토크N·m rpm [안전율]   예: motorsel 2 1500 1.5")
    P = T * n * 2 * math.pi / 60
    print(f"축 출력 {P:.0f}W, 안전율 {k:g}이면 약 {P * k:.0f}W 이상 모터를 보세요")
    print("기동 토크·감속기 효율·듀티(연속/단속)는 별도 확인. " + REF)


# ------------------------------------------------------------------ 메이커 전자 2
def cmd_ldo(입력V="", 출력V="", 전류A="", *_):
    """ldo 12 5 0.5 — 선형 레귤레이터 발열(W)과 효율."""
    vi, vo, i = _num(입력V), _num(출력V), _num(전류A)
    if not vi or not vo or not i or min(vi, vo, i) <= 0 or vo >= vi:
        return print("쓰는 법: ldo 입력V 출력V 전류A   예: ldo 12 5 0.5   (입력이 출력보다 커야 함)")
    p = (vi - vo) * i
    print(f"발열 {p:.2f}W, 효율 약 {vo / vi * 100:.0f}% → 열이 {'많아 방열판 또는 스위칭 레귤레이터 권장' if p > 1 else '크지 않음'}")
    print("작은 TO-220 칩은 방열판 없이 약 1W 안팎까지가 흔한 한계입니다. 데이터시트의 열저항을 확인하세요. " + REF)


def cmd_fuse(전류A="", *_):
    """fuse 5 — 정상 전류로 퓨즈 정격 고르기(1.25배 이상 다음 표준값)."""
    a = _num(전류A)
    if not a or a <= 0:
        return print("쓰는 법: fuse 정상전류A   예: fuse 5")
    std = [0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 40, 50, 60]
    need = a * 1.25
    pick = next((x for x in std if x >= need - 1e-9), None)
    if pick is None:
        return print(f"{need:.1f}A 이상 필요: 표준 목록(60A)을 넘습니다. 별도 선정이 필요합니다.")
    print(f"정상 {a:g}A × 1.25 = {need:.2f}A 이상 → 흔한 표준 정격 {pick:g}A")
    print("배선 허용 전류보다 작아야 합니다(amps·wire 참고). 전압·차단 용량·지연형 여부는 전문가 확인. " + REF)


def cmd_cap(용량uF="", 전압V="", *_):
    """cap 1000 12 — 커패시터에 저장된 에너지."""
    c, v = _num(용량uF), _num(전압V)
    if not c or not v or c <= 0 or v <= 0:
        return print("쓰는 법: cap 용량uF 전압V   예: cap 1000 12")
    e = 0.5 * c * 1e-6 * v * v
    print(f"{c:g}uF, {v:g}V: 저장 에너지 {e:.3f}J, 전하 {c * v / 1000:.2f}mC")
    print("큰 용량·고전압 커패시터는 감전·단락 위험이 있습니다. 내압은 사용 전압의 1.5~2배 이상으로 고르세요. " + REF)


def cmd_ledrow(전원V="", LEDV="", *_):
    """ledrow 12 3.2 — 한 줄에 직렬로 달 수 있는 LED 수와 남는 전압."""
    v, f = _num(전원V), _num(LEDV)
    if not v or not f or v <= 0 or f <= 0:
        return print("쓰는 법: ledrow 전원V LED전압V   예: ledrow 12 3.2")
    n = int(v // f)
    if n < 1:
        return print("전원 전압이 LED 한 개의 순방향 전압보다 낮습니다.")
    print(f"{n}개 직렬 (LED 합계 {n * f:.1f}V, 남는 전압 {v - n * f:.1f}V → 이 전압을 저항이 감당: resistor 참고)")
    print("전원 전압이 변하면(배터리 방전·충전 상태) 여유를 두세요. " + REF)


def cmd_uart(보레이트="", 바이트="", *_):
    """uart 115200 1000 — 시리얼 전송 속도와 걸리는 시간(8N1)."""
    b, n = _num(보레이트), _num(바이트)
    if not b or b <= 0:
        return print("쓰는 법: uart 보레이트 [바이트수]   예: uart 115200 1000")
    bps = b / 10
    s = f"8N1(1바이트 = 10비트): {bps:.0f}바이트/초"
    if n and n > 0:
        s += f", {n:g}바이트는 약 {n / bps:.3f}초"
    print(s)
    print("프로토콜 오버헤드·대기시간은 반영하지 않았습니다. " + REF)


# ------------------------------------------------------------------ 기본 물리·도형 2
_DENS = {"철": 7.85, "강": 7.85, "스텐": 7.93, "알루미늄": 2.70, "구리": 8.96, "황동": 8.5, "납": 11.34,
         "ABS": 1.04, "PLA": 1.24, "PETG": 1.27, "아크릴": 1.18, "나무": 0.5, "콘크리트": 2.4, "물": 1.0}


def cmd_mass(재료="", 부피cm3="", *_):
    """mass 철 100 — 재료와 부피(㎤)로 무게."""
    d = _DENS.get(str(재료).upper() if str(재료).isascii() else 재료)
    v = _num(부피cm3)
    if d is None or not v or v <= 0:
        return print("쓰는 법: mass 재료 부피cm3   예: mass 철 100   재료: " + " ".join(_DENS))
    g = d * v
    print(f"{재료} {v:g}cm³ (밀도 {d:g}g/cm³) = {g:.1f}g ({g / 1000:.3f}kg)")
    print("밀도는 흔한 값이고 합금·채움률에 따라 다릅니다(3D 프린트는 채움%를 곱해 보세요). " + REF)


def _pts(args):
    pts = []
    for a in args:
        try:
            x, y = (float(t) for t in str(a).split(","))
        except ValueError:
            return None
        pts.append((x, y))
    return pts if len(pts) >= 3 else None


def cmd_centroid(*꼭짓점):
    """centroid 0,0 4,0 4,3 0,3 — 다각형 무게중심(도심)과 넓이."""
    p = _pts(꼭짓점)
    if p is None:
        return print("쓰는 법: centroid x,y x,y x,y …   예: centroid 0,0 4,0 4,3 0,3  (3점 이상, 순서대로)")
    a = cx = cy = 0.0
    for i in range(len(p)):
        x0, y0 = p[i]
        x1, y1 = p[(i + 1) % len(p)]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    a /= 2
    if abs(a) < 1e-12:
        return print("넓이가 0이라 도심을 구할 수 없습니다(점이 한 줄에 있음).")
    cx /= 6 * a
    cy /= 6 * a
    print(f"도심 ({cx:.2f}, {cy:.2f}), 넓이 {abs(a):.2f}")
    print("모양이 스스로 꼬이지(교차하지) 않게 순서대로 넣으세요. " + REF)


def cmd_perim(*꼭짓점):
    """perim 0,0 4,0 4,3 0,3 — 다각형 둘레."""
    p = _pts(꼭짓점)
    if p is None:
        return print("쓰는 법: perim x,y x,y x,y …   예: perim 0,0 4,0 4,3 0,3")
    L = sum(math.hypot(p[i][0] - p[(i + 1) % len(p)][0], p[i][1] - p[(i + 1) % len(p)][1]) for i in range(len(p)))
    print(f"둘레 {L:.2f} (점 {len(p)}개, 닫힌 도형 기준)")
    print("마지막 점에서 첫 점으로 이어 계산했습니다. " + REF)


def cmd_tilt(각도="", 마찰계수="", *_):
    """tilt 30 0.5 — 경사면에서 물건이 미끄러지는지."""
    a, mu = _num(각도), _num(마찰계수)
    if a is None or not mu or not (0 <= a < 90) or mu <= 0:
        return print("쓰는 법: tilt 경사각도 마찰계수   예: tilt 30 0.5")
    lim = math.degrees(math.atan(mu))
    if a > lim:
        msg = "미끄러집니다"
    else:
        msg = "미끄러지지 않습니다(정지 마찰 기준)"
    print(f"경사 {a:g}°, 마찰계수 {mu:g}: 한계 각도 {lim:.1f}° → {msg}")
    print("진동·젖음·표면 상태로 마찰계수는 크게 변합니다. 안전과 관련되면 시험이 필요합니다. " + REF)


def cmd_friction(질량kg="", 마찰계수="", *_):
    """friction 20 0.4 — 평면 위 물건을 밀 때 필요한 힘(마찰력)."""
    m, mu = _num(질량kg), _num(마찰계수)
    if not m or not mu or m <= 0 or mu <= 0:
        return print("쓰는 법: friction 질량kg 마찰계수   예: friction 20 0.4")
    N = m * 9.80665
    print(f"수직 하중 {N:.1f}N, 마찰력 약 {mu * N:.1f}N (약 {mu * m:.1f}kgf) — 움직이기 시작하는 힘은 이보다 큽니다")
    print("정지 마찰이 운동 마찰보다 큽니다. 마찰계수는 재질·표면에 따라 달라 시험값 확인. " + REF)


# ------------------------------------------------------------------ 현장 잡계산
def cmd_pallet(박스가로="", 박스세로="", 박스높이="", 팔레트가로="1100", 팔레트세로="1100", 쌓기높이="1500", *_):
    """pallet 300 200 150 — 팔레트 한 장에 쌓을 수 있는 박스 수(mm)."""
    a, b, h, pw, pd, H = (_num(x) for x in (박스가로, 박스세로, 박스높이, 팔레트가로, 팔레트세로, 쌓기높이))
    if not a or not b or not h or not pw or not pd or not H or min(a, b, h, pw, pd, H) <= 0:
        return print("쓰는 법: pallet 박스가로 박스세로 박스높이 [팔레트가로 세로 쌓기높이] (mm)   예: pallet 300 200 150")
    one = int(pw // a) * int(pd // b)
    two = int(pw // b) * int(pd // a)
    per = max(one, two)
    layers = int(H // h)
    print(f"팔레트 {pw:g}×{pd:g}mm에 층당 {per}개 × {layers}층 = {per * layers}개 (쌓기 높이 {H:g}mm 기준)")
    print("단순 격자 배치 기준(엇갈려 쌓기 미반영). 팔레트 자체 높이·허용 하중은 별도 확인. " + REF)


def cmd_rope(하중kg="", 안전율="5", *_):
    """rope 100 5 — 로프·슬링 필요 파단 하중(안전율 포함)."""
    m, k = _num(하중kg), _num(안전율)
    if not m or not k or m <= 0 or k <= 0:
        return print("쓰는 법: rope 하중kg [안전율]   예: rope 100 5")
    N = m * 9.80665 * k
    print(f"{m:g}kg에 안전율 {k:g}: 파단 하중 약 {N:.0f}N (약 {N / 9.80665:.0f}kgf) 이상 로프·고리·매듭 부위를 고르세요")
    print("매듭·꺾임·마모로 강도가 크게 떨어집니다. 사람이 매달리거나 들어 올리는 용도는 전문가 확인. " + REF)


def cmd_helix(지름mm="", 높이mm="", 회전수="", *_):
    """helix 100 300 3 — 나선(스프링·나선계단 핸드레일)의 펼친 길이."""
    d, h, n = _num(지름mm), _num(높이mm), _num(회전수)
    if not d or not h or not n or min(d, h, n) <= 0:
        return print("쓰는 법: helix 지름mm 높이mm 회전수   예: helix 100 300 3")
    L = math.hypot(math.pi * d * n, h)
    print(f"지름 {d:g}mm, 높이 {h:g}mm, {n:g}바퀴: 길이 {L:.1f}mm (기울기 약 {math.degrees(math.atan2(h / n, math.pi * d)):.1f}°)")
    print("지름은 길이를 재는 중심선 기준입니다. " + REF)


def cmd_note(반음="", *_):
    """note 12 — 기준음(라 440Hz)에서 반음 수만큼 떨어진 음의 주파수."""
    n = _num(반음)
    if n is None:
        return print("쓰는 법: note 반음수(기준 라4=440Hz에서 위는 +, 아래는 -)   예: note 12")
    f = 440 * 2 ** (n / 12)
    print(f"반음 {n:g}개 차이: {f:.1f}Hz (파장 약 {343 / f * 100:.1f}cm, 공기 중 343m/s 기준)")
    print("평균율 기준입니다. 악기 튜닝 기준(A=440/442)은 쓰는 곳에 맞추세요. " + REF)


def cmd_moment(힘N="", 거리mm="", *_):
    """moment 200 500 — 힘×거리 = 모멘트(N·m)."""
    F, d = _num(힘N), _num(거리mm)
    if not F or not d or F <= 0 or d <= 0:
        return print("쓰는 법: moment 힘N 거리mm   예: moment 200 500")
    M = F * d / 1000
    print(f"{F:g}N × {d:g}mm = {M:.1f}N·m (약 {M / 9.80665:.2f}kgf·m)")
    print("힘 방향이 팔과 수직일 때의 값입니다. 볼트 조임 토크는 torque 참고. " + REF)


# ------------------------------------------------------------------ 도면 수량·견적(공사비 어림)
_견적양식 = {
    "_안내": "빈칸(0)은 직접 채웁니다. 노임·품(인)·요율은 해당 연도 공표본(표준품셈·시중노임단가·원가계산 요율)을 보고 넣으세요. 이 파일의 숫자는 시험용 예시가 아닙니다. 찾기: '블록:이름'은 개수, '레이어:이름'은 길이(m)이며 *를 쓸 수 있습니다. 수량을 직접 적으면 도면 대신 그 값을 씁니다.",
    "노임": {"통신설비공": 0, "통신케이블공": 0, "특별인부": 0},
    "요율": {"간접노무비": 0, "경비": 0, "일반관리비": 0, "이윤": 0, "부가세": 0.1},
    "항목": [
        {"찾기": "블록:AP", "이름": "무선 AP 설치", "단위": "개", "자재단가": 0, "품": {"통신설비공": 0}, "할증": 1.0},
        {"찾기": "레이어:케이블", "이름": "UTP 케이블 포설", "단위": "m", "자재단가": 0, "품": {"통신케이블공": 0}, "할증": 1.1},
        {"이름": "현장 잡자재(수량 직접)", "단위": "식", "수량": 1, "자재단가": 0, "품": {}, "할증": 1.0},
    ],
}
_길이종류 = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "SPLINE")
_도면단위 = {1: ("인치", 0.0254), 2: ("피트", 0.3048), 4: ("mm", 0.001), 5: ("cm", 0.01), 6: ("m", 1.0), 3: ("마일", 1609.344), 7: ("km", 1000.0)}


def _oda경로찾기():
    """ODA File Converter 위치를 찾아 ezdxf에 알린다(환경 변수 KCAD_ODA, projects/oda경로.txt, 흔한 설치 위치)."""
    import os
    import ezdxf
    후보 = [os.environ.get("KCAD_ODA", "")]
    try:  # 깃에서 빠지는 설정 파일(projects/oda경로.txt)에 변환기 경로를 한 줄로 적어 둘 수 있다
        후보.append((_k().ROOT / "projects" / "oda경로.txt").read_text(encoding="utf-8-sig").strip())
    except OSError:
        pass
    for 뿌리 in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "")):
        if 뿌리:
            후보 += [str(x) for x in Path(뿌리).glob("ODA/*/ODAFileConverter.exe")] + [str(Path(뿌리) / "ODAFileConverter.exe")]
    for c in 후보:
        if c and Path(c).exists():
            ezdxf.options.set("odafc-addon", "win_exec_path", c)
            return c
    return ""


_낱말최대 = 30  # PDF 글자 개수 표·그림 범례에 올리는 낱말 수 상한


def _pdf글자윤곽(조각들, 쪽크기):
    """글자가 윤곽선(짧은 선들의 닫힌 묶음)으로 그려진 PDF에서 글자 쪽 조각의 번호 집합을 돌려준다.
    이어진 선 묶음 중 크기가 쪽의 5% 이하이고 선이 8개 이상인 것이 서로 가까이 4개 이상 모여 있으면 글자로 본다.
    글자 안·곁에 붙은 작은 묶음(ㅇ 속 동그라미·점·획)도 따라간다. 본 도면의 벽·가구처럼 크거나 홀로 있는 묶음은 건드리지 않는다."""
    n = len(조각들)
    부모 = list(range(n))

    def 찾기(i):
        while 부모[i] != i:
            부모[i] = 부모[부모[i]]
            i = 부모[i]
        return i
    끝점 = {}
    for i, pts in enumerate(조각들):
        for q in (pts[0], pts[-1]):
            k = (round(q[0] * 2), round(q[1] * 2))
            if k in 끝점:
                부모[찾기(i)] = 찾기(끝점[k])
            else:
                끝점[k] = i
    묶음 = {}
    for i in range(n):
        묶음.setdefault(찾기(i), []).append(i)
    한계 = 0.05 * 쪽크기
    정보 = []
    for ids in 묶음.values():
        xs = [q[0] for i in ids for q in 조각들[i]]
        ys = [q[1] for i in ids for q in 조각들[i]]
        정보.append((ids, min(xs), min(ys), max(xs), max(ys)))

    def 거리(a, b):
        return math.hypot(max(a[1] - b[3], b[1] - a[3], 0), max(a[2] - b[4], b[2] - a[4], 0))
    후보 = [t for t in 정보 if len(t[0]) >= 8 and max(t[3] - t[1], t[4] - t[2]) <= 한계]
    글자 = []
    for t in 후보:
        크기 = max(t[3] - t[1], t[4] - t[2])
        이웃 = sum(1 for u in 후보 if u is not t and 거리(t, u) <= 크기 * 2)
        if 이웃 >= 3:
            글자.append(t)
    나온 = set()
    for t in 글자:
        나온.update(t[0])
    if 글자:
        작은 = [t for t in 정보 if max(t[3] - t[1], t[4] - t[2]) <= 한계 and t not in 글자]
        for t in 작은:
            크기 = max(t[3] - t[1], t[4] - t[2])
            if any(거리(t, g) <= max(크기, 3) for g in 글자):
                나온.update(t[0])
    return 나온, len(글자)


def _pdf읽기(p, 축척, 쪽, 자료=None):
    """벡터 PDF에서 색·굵기별 선 길이(m)와 반복되는 글자(기호 이름) 개수를 센다. 축척 필요(예: 100 → 1:100)."""
    try:
        import pymupdf as fz
    except ImportError:
        try:
            import fitz as fz
        except ImportError:
            raise ValueError("PDF를 읽는 PyMuPDF가 없습니다(선택 설치: .venv\\Scripts\\python -m pip install pymupdf. 라이선스는 AGPL 또는 유료)")
    try:
        doc = fz.open(str(p))
    except Exception:
        raise ValueError("PDF를 열 수 없습니다(손상됐거나 암호가 걸림). 스캔·사진 PDF는 `qty`로 AI가 눈으로 센 수량표를 쓰세요.")
    if not doc.page_count or not doc[0].get_drawings():
        그림수 = len(doc[0].get_images()) if doc.page_count else 0
        raise ValueError(f"이 PDF에는 선(벡터)이 없어 스캔·사진 PDF로 보입니다(첫 쪽에 그림 {그림수}장, 전체 {doc.page_count}쪽). 프로그램은 못 세니 AI가 쪽마다 눈으로 보고 세어서 `qty 이름 AP=5 케이블=17m …` 수량표로 견적을 냅니다. 도면에 축척(예: 1:100)이 적혀 있으면 길이도 환산합니다.")
    if not 1 <= 쪽 <= len(doc):
        raise ValueError(f"쪽은 1~{len(doc)} 사이로 말해 주세요")
    page = doc[쪽 - 1]
    if not 축척:
        raise ValueError(f"PDF는 축척을 알아야 길이를 잽니다. 도면 표제란의 축척(예: 1:100)을 `축척 100`으로 말해 주세요 (이 PDF는 {len(doc)}쪽, 용지 {page.rect.width / 72 * 25.4:.0f}×{page.rect.height / 72 * 25.4:.0f}mm)")
    배 = 축척 / 72 * 0.0254  # PDF 1pt → 실제 m
    길이, 가닥 = {}, 0
    선들 = []  # (열쇠, 점들, 길이pt) — 조각 하나씩
    for d in page.get_drawings():
        c = d.get("color")
        if c is None:
            if 자료 is not None:
                for it in d["items"]:
                    if it[0] == "l":
                        자료.setdefault("회색", []).append([(it[1].x, it[1].y), (it[2].x, it[2].y)])
                    elif it[0] == "re":
                        r = it[1]
                        자료.setdefault("회색", []).append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)])
            continue
        열쇠 = "색#%02x%02x%02x 굵기%.2f" % (*(int(round(v * 255)) for v in c[:3]), d.get("width") or 0)
        for it in d["items"]:
            if it[0] == "l":
                선들.append((열쇠, [(it[1].x, it[1].y), (it[2].x, it[2].y)], math.dist((it[1].x, it[1].y), (it[2].x, it[2].y))))
            elif it[0] == "re":
                r = it[1]
                선들.append((열쇠, [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)], 2 * (r.width + r.height)))
            elif it[0] == "c":
                pts = [it[1], it[2], it[3], it[4]]
                선들.append((열쇠, [(a.x, a.y) for a in pts], sum(math.dist((a.x, a.y), (b.x, b.y)) for a, b in zip(pts, pts[1:]))))
            elif it[0] == "qu":
                q = it[1]
                선들.append((열쇠, [(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)],
                             math.dist((q.ul.x, q.ul.y), (q.ur.x, q.ur.y)) * 2 + math.dist((q.ul.x, q.ul.y), (q.ll.x, q.ll.y)) * 2))
    글자쪽, 글자수 = _pdf글자윤곽([t[1] for t in 선들], max(page.rect.width, page.rect.height))
    글자길이 = 0.0
    for i, (열쇠, 점들, L) in enumerate(선들):
        if i in 글자쪽:
            글자길이 += L * 배
            if 자료 is not None:
                자료.setdefault("회색", []).append(점들)
            continue
        if L:
            길이[열쇠] = 길이.get(열쇠, 0) + L * 배
            가닥 += 1
            if 자료 is not None:
                자료.setdefault("선", []).append((열쇠, 점들))
                st = 자료.setdefault("선통계", {}).setdefault(열쇠, [0, 0.0])
                st[0] += 1
                if L * 배 >= 1.0:
                    st[1] += L * 배
    글자, 낱말 = {}, []
    for w in page.get_text("words"):
        t = w[4].strip()
        if 1 <= len(t) <= 12 and any(ch.isalpha() for ch in t):
            글자[t] = 글자.get(t, 0) + 1
            낱말.append((t, (w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w[3] - w[1]))
    개수 = {k_: v for k_, v in 글자.items() if v >= 2}
    낱말종 = len(개수)
    if 낱말종 > _낱말최대:
        개수 = dict(sorted(개수.items(), key=lambda a: (-a[1], a[0]))[:_낱말최대])
    if 자료 is not None:
        자료["y아래"] = True
        자료["견본반경"] = 25.0
        자료["점"] = [(t, x, y) for t, x, y, _h in 낱말 if t in 개수]
    안내 = f"PDF {쪽}/{len(doc)}쪽, 축척 1:{축척:g}(말씀하신 값, 선 굵기·색별 길이이고 글자는 도면 안 글자 개수)"
    if 낱말종 > _낱말최대:
        안내 += f"; 되풀이되는 낱말 {낱말종}종 중 많이 나온 {_낱말최대}종만 표에 올림(숫자·기호만 있는 말은 뺌)"
    if 글자수:
        안내 += f"; 윤곽선으로 그려진 글자 {글자수}덩어리({글자길이:,.0f}m)는 길이에서 뺐고 그림에는 회색으로 남김"
    return 개수, 길이, 안내, 0


def _도면읽기(path, 단위="", 축척=None, 쪽=1, 자료=None):
    """DXF에서 블록 개수·레이어별 길이(m)를 센다. (개수dict, 길이dict, 단위말, 겹친선수)"""
    try:
        import ezdxf
        from ezdxf import path as ezpath
    except ImportError:
        raise ValueError("ezdxf가 없어 도면을 못 읽습니다")
    p = Path(path)
    if not p.exists():
        raise ValueError(f"파일이 없습니다: {path}")
    ext = p.suffix.lower()
    if ext == ".json":  # 사진·PDF를 AI가 눈으로 세어 적은 수량표(qty 명령)
        try:
            q = json.loads(p.read_text(encoding="utf-8-sig"))
            return ({k_: float(v) for k_, v in q.get("블록", {}).items()},
                    {k_: float(v) for k_, v in q.get("레이어", {}).items()},
                    "수량표(눈으로 세어 적은 값, 길이는 m)", 0)
        except (OSError, ValueError, AttributeError) as e:
            raise ValueError(f"수량표를 읽지 못했습니다: {e}")
    if ext == ".pdf":
        return _pdf읽기(p, 축척, 쪽, 자료)
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".gif"):
        raise ValueError("그림·사진·PDF는 프로그램이 자동으로 못 셉니다. AI가 그림을 눈으로 보고 세어서 `qty 이름 AP=5 케이블=17m …`로 수량표를 만든 뒤 그 수량표로 견적을 냅니다(길이는 도면의 축척·치수선으로 환산하고, 센 결과를 사용자에게 보여 확인받습니다).")
    if ext == ".dwg":
        try:
            from ezdxf.addons import odafc
            _oda경로찾기()
            if not odafc.is_installed():
                raise ImportError
            doc = odafc.readfile(str(p))
        except ImportError:
            raise ValueError("DWG는 변환 프로그램(ODA File Converter 등)이 있어야 읽습니다. 지금 이 PC에는 없어서, 캐드에서 DXF로 저장해 주시거나 변환 프로그램 설치 승인을 받아야 합니다.")
        except Exception as e:
            raise ValueError(f"DWG를 변환하지 못했습니다: {e}")
        ext = ".dxf"
    if ext != ".dxf":
        raise ValueError("DXF·DWG·수량표(json)만 읽습니다")
    try:
        doc = doc if "doc" in locals() else ezdxf.readfile(str(p))
    except Exception:
        try:
            from ezdxf import recover
            doc, _ = recover.readfile(str(p))
        except Exception as e:
            raise ValueError(f"DXF를 읽지 못했습니다: {e}")
    쓴 = {"mm": 0.001, "cm": 0.01, "m": 1.0, "인치": 0.0254, "피트": 0.3048}
    if 단위:
        if 단위 not in 쓴:
            raise ValueError("단위는 mm·cm·m·인치·피트 중에서 말해 주세요")
        배, 말 = 쓴[단위], f"{단위}(말씀하신 값)"
    else:
        코드 = doc.header.get("$INSUNITS", 0)
        if 코드 in _도면단위:
            이름, 배 = _도면단위[코드]
            말 = f"{이름}(도면에 적힌 값)"
        else:
            배, 말 = 0.001, "mm(도면에 단위가 없어 가정)"
    개수, 길이, 본 = {}, {}, set()
    겹침 = 0

    from ezdxf.math import Matrix44, Vec3

    def 센다(layout, M, 깊이):
        for e in layout:
            if e.dxftype() != "INSERT":
                continue
            이름 = e.dxf.name
            if 이름.startswith("*"):
                continue
            행 = max(1, getattr(e.dxf, "row_count", 1))
            열 = max(1, getattr(e.dxf, "column_count", 1))
            칸들 = [e]
            if 행 * 열 > 1:
                try:
                    칸들 = list(e.multi_insert())
                except Exception:
                    칸들 = [e] * (행 * 열)
            for ie in 칸들:
                try:
                    m = Matrix44.chain(ie.matrix44(), M)
                except Exception:
                    m = M
                개수[이름] = 개수.get(이름, 0) + 1
                if 자료 is not None:
                    q = m.transform(Vec3(0, 0, 0))
                    자료.setdefault("점", []).append((이름, q.x, q.y))
                if 깊이 < 5 and 이름 in doc.blocks:
                    센다(doc.blocks[이름], m, 깊이 + 1)

    센다(doc.modelspace(), Matrix44(), 0)
    for e in doc.modelspace():
        if e.dxftype() not in _길이종류:
            continue
        try:
            점 = list(ezpath.make_path(e).flattening(0.01))
        except Exception:
            continue
        if len(점) < 2:
            continue
        열쇠 = (e.dxftype(), e.dxf.layer, tuple(round(v, 3) for q in (점[0], 점[-1], 점[len(점) // 2]) for v in (q.x, q.y)))
        if 열쇠 in 본:
            겹침 += 1
            continue
        본.add(열쇠)
        L = sum(math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) for a, b in zip(점, 점[1:])) * 배
        길이[e.dxf.layer] = 길이.get(e.dxf.layer, 0) + L
        if 자료 is not None:
            자료.setdefault("선", []).append((e.dxf.layer, [(a.x, a.y) for a in 점]))
    if 자료 is not None:
        자료["y아래"] = False
        _dxf회색(doc, 자료, 배)
        _dxf견본(doc, 자료, sorted(개수, key=lambda k_: -개수[k_])[:40])
    return 개수, 길이, 말, 겹침


def _읽기옵션(옵션):
    """['mm', '축척', '100', '쪽', '2', '이름', 'x'] → 단위, 축척, 쪽, 이름"""
    옵션 = list(옵션)
    out = {"축척": None, "쪽": 1, "이름": ""}
    for key in ("축척", "쪽", "이름"):
        if key in 옵션:
            i = 옵션.index(key)
            v = 옵션[i + 1] if i + 1 < len(옵션) else ""
            옵션 = 옵션[:i] + 옵션[i + 2:]
            out[key] = (_num(v) if key != "이름" else v)
            if key == "쪽":
                out[key] = int(out[key] or 1)
    return (옵션[0] if 옵션 else ""), out["축척"], out["쪽"], out["이름"]

# ---- 센 자리를 도면에 색·번호로 표시 + 이름 묶기(매핑) ----
_점색 = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#008080", "#9a6324", "#800000",
         "#808000", "#000075", "#d2308f", "#1b9e77"]
_선색 = ["#2b8cbe", "#d95f02", "#1b7837", "#7570b3", "#c51b7d", "#8c6d31", "#00868b", "#b8860b",
         "#6a3d9a", "#e31a1c", "#4d9221", "#35978f"]


def _dxf회색(doc, 자료, 배):
    """그림 바탕: 모델 공간의 모든 그림(블록 안 그림 포함)을 회색 선으로 모은다. 시간·점 수를 제한한다."""
    import time
    from ezdxf import path as ezpath
    from ezdxf.disassemble import recursive_decompose
    종류 = _길이종류 + ("CIRCLE", "ELLIPSE")
    끝 = time.time() + 20
    점수 = 0
    회색 = 자료.setdefault("회색", [])
    try:
        for e in recursive_decompose(doc.modelspace()):
            if e.dxftype() not in 종류:
                continue
            try:
                pts = [(a.x, a.y) for a in ezpath.make_path(e).flattening(0.05 / max(배, 1e-9) if 배 else 1)]
            except Exception:
                continue
            if len(pts) >= 2:
                회색.append(pts)
                점수 += len(pts)
            if 점수 > 400000 or time.time() > 끝:
                자료["회색잘림"] = True
                break
    except Exception:
        자료["회색잘림"] = True


_매핑기본 = "수량_매핑.json"


def _매핑경로(경로=""):
    return Path(경로) if 경로 else _k().ROOT / "projects" / _매핑기본


def _매핑읽기(경로=""):
    f = _매핑경로(경로)
    if not f.exists():
        return {"블록": {}, "선": {}, "벽만": ""}
    d = json.loads(f.read_text(encoding="utf-8-sig"))
    return {"블록": dict(d.get("블록", {})), "선": dict(d.get("선", {})), "벽만": str(d.get("벽만", "") or "")}


def _이름바꿈(이름, 규칙):
    import fnmatch
    for 패턴, 품목 in 규칙.items():
        if fnmatch.fnmatchcase(str(이름).lower(), str(패턴).lower()):
            return 품목
    return 이름


def _매핑적용(개수, 길이, 매핑):
    """매핑 파일의 규칙으로 이름을 합치고 '제외'는 따로 뺀다. → 개수, 길이, 제외개수, 제외길이"""
    새개수, 새길이, 뺀개수, 뺀길이 = {}, {}, {}, {}
    for n, v in 개수.items():
        t = _이름바꿈(n, 매핑["블록"])
        if t == "제외":
            뺀개수[n] = 뺀개수.get(n, 0) + v
        else:
            새개수[t] = 새개수.get(t, 0) + v
    for n, v in 길이.items():
        t = _이름바꿈(n, 매핑["선"])
        if t == "제외":
            뺀길이[n] = 뺀길이.get(n, 0) + v
        else:
            새길이[t] = 새길이.get(t, 0) + v
    return 새개수, 새길이, 뺀개수, 뺀길이


def _묶음제안(개수, 매핑):
    """같은 끝 이름(…$0$변기 → 변기)을 가진 서로 다른 블록 이름을 찾아 제안만 한다(저장하지 않는다). → {끝이름: (패턴, [이름들])}"""
    그룹 = {}
    for n in 개수:
        if _이름바꿈(n, 매핑["블록"]) != n:
            continue
        m = re.search(r"[$|]", n)
        끝 = re.split(r"[$|]", n)[-1].strip()
        if m and 끝:
            sep = n[len(n) - len(re.split(r"[$|]", n)[-1]) - 1]
            그룹.setdefault((끝, sep), []).append(n)
    return {k_[0]: ("*" + k_[1] + k_[0], v) for k_, v in 그룹.items() if len(v) >= 2}


def _xml(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _덩어리나누기(점들, 폴리):
    """도면 위에서 서로 멀리 떨어진 그림 덩어리로 나눈다. 점들=[(이름,x,y)], 폴리=[(종류,이름,pts)].
    → [{"점":[번호], "폴":[번호], "수":꼭짓점 수, "마크":센 것 수, "상자":(x0,y0,x1,y1)}], 맨 앞이 본 도면(센 것이 가장 많은 덩어리)."""
    import math
    xs0, ys0 = [], []
    for _t, x, y in 점들:
        xs0.append(x)
        ys0.append(y)
    for _k, _t, pts in 폴리:
        for q in pts:
            xs0.append(q[0])
            ys0.append(q[1])
    if not xs0:
        return []
    xs, ys = sorted(xs0), sorted(ys0)
    n = len(xs)
    a = int(n * 0.02)
    b = max(n - 1 - a, a)
    ext = max(xs[b] - xs[a], ys[b] - ys[a])
    if ext <= 0:
        ext = max(xs[-1] - xs[0], ys[-1] - ys[0]) or 1.0
    셀 = ext / 100.0
    칸 = {}

    def 칸번호(x, y):
        return (int(math.floor(x / 셀)), int(math.floor(y / 셀)))

    def 넣기(c):
        if c not in 칸:
            칸[c] = c

    def 찾(c):
        r = c
        while 칸[r] != r:
            r = 칸[r]
        while 칸[c] != r:
            칸[c], c = r, 칸[c]
        return r

    def 합(c1, c2):
        r1, r2 = 찾(c1), 찾(c2)
        if r1 != r2:
            칸[r1] = r2

    for _t, x, y in 점들:
        넣기(칸번호(x, y))
    폴박스 = []
    for _k, _t, pts in 폴리:
        p0 = None
        첫 = None
        bx0 = by0 = 1e300
        bx1 = by1 = -1e300
        for q in pts:
            x, y = q[0], q[1]
            bx0, bx1, by0, by1 = min(bx0, x), max(bx1, x), min(by0, y), max(by1, y)
            c = 칸번호(x, y)
            넣기(c)
            if 첫 is None:
                첫 = c
            else:
                합(첫, c)
            if p0 is not None:
                k = min(int(max(abs(x - p0[0]), abs(y - p0[1])) / 셀), 200)
                for i in range(1, k):
                    c2 = 칸번호(p0[0] + (x - p0[0]) * i / k, p0[1] + (y - p0[1]) * i / k)
                    넣기(c2)
                    합(첫, c2)
            p0 = (x, y)
        폴박스.append((bx0, by0, bx1, by1))
    for c in list(칸):
        for i in range(-3, 4):
            for j in range(-3, 4):
                nb = (c[0] + i, c[1] + j)
                if (i or j) and nb in 칸:
                    합(c, nb)
    조 = {}

    def 방(r):
        if r not in 조:
            조[r] = {"점": [], "폴": [], "수": 0, "상자": [1e300, 1e300, -1e300, -1e300]}
        return 조[r]

    def 넓힘(g, x0, y0, x1, y1):
        s = g["상자"]
        s[0], s[1], s[2], s[3] = min(s[0], x0), min(s[1], y0), max(s[2], x1), max(s[3], y1)

    for i, (_t, x, y) in enumerate(점들):
        g = 방(찾(칸번호(x, y)))
        g["점"].append(i)
        g["수"] += 1
        넓힘(g, x, y, x, y)
    for j, (_k, _t, pts) in enumerate(폴리):
        if not pts:
            continue
        g = 방(찾(칸번호(pts[0][0], pts[0][1])))
        g["폴"].append(j)
        g["수"] += len(pts)
        넓힘(g, *폴박스[j])
    나머지 = sorted(조.values(), key=lambda g: -g["수"])
    # 조각 사이가 본 그림 크기(양끝 2% 뺀 범위)의 25%, 또는 큰 쪽 크기의 10% 안이면 같은 덩어리로 본다(드문드문 놓인 기호가 여러 덩어리로 보이지 않게)
    큰 = 나머지[:800]
    잔 = 나머지[800:]
    묶음 = []
    while 큰:
        g = 큰.pop(0)
        바뀜 = True
        while 바뀜:
            바뀜 = False
            s = g["상자"]
            한계 = max(0.1 * max(s[2] - s[0], s[3] - s[1]), 0.25 * ext)
            for c in list(큰):
                t = c["상자"]
                gx = max(s[0] - t[2], t[0] - s[2], 0)
                gy = max(s[1] - t[3], t[1] - s[3], 0)
                if math.hypot(gx, gy) <= 한계:
                    g["점"] += c["점"]
                    g["폴"] += c["폴"]
                    g["수"] += c["수"]
                    넓힘(g, *c["상자"])
                    큰.remove(c)
                    바뀜 = True
        묶음.append(g)
    for c in 잔:
        t = c["상자"]
        best, bd = None, 1e300
        for g in 묶음:
            s = g["상자"]
            d = math.hypot(max(s[0] - t[2], t[0] - s[2], 0), max(s[1] - t[3], t[1] - s[3], 0))
            if d < bd:
                best, bd = g, d
        best["점"] += c["점"]
        best["폴"] += c["폴"]
        best["수"] += c["수"]
        넓힘(best, *c["상자"])
    for g in 묶음:
        g["마크"] = sum(1 for i in g["점"] if 점들[i][0] != "제외")
        g["상자"] = tuple(g["상자"])
    묶음.sort(key=lambda g: (-g["마크"], -g["수"]))
    return 묶음


def _번호자리(좌표, r, 너비, 높이):
    """번호 동그라미가 겹치지 않게 자리를 잡는다(읽는 순서대로). 좌표=[(x,y)] → [(x,y,옮겼나)]. 겹치면 둘레로 밀어낸다."""
    import math
    간격 = 2 * r + 1
    해시 = {}
    결과 = []

    def 바로(x, y):
        return min(max(x, r + 2), 너비 - r - 2), min(max(y, r + 2), 높이 - r - 2)

    def 충돌(x, y):
        c0, c1 = int(x // 간격), int(y // 간격)
        n = 0
        for i in (c0 - 1, c0, c0 + 1):
            for j in (c1 - 1, c1, c1 + 1):
                for px, py in 해시.get((i, j), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < 간격 * 간격:
                        n += 1
        return n

    for idx, (x0, y0) in enumerate(좌표):
        후보 = [바로(x0, y0)]
        for k in (2.3, 3.8, 5.4, 7.2, 9.2):
            for s in range(16):
                ang = 2 * math.pi * s / 16 + 0.7 * (idx % 5)
                후보.append(바로(x0 + r * k * math.cos(ang), y0 + r * k * math.sin(ang)))
        고름, 최소 = None, 10 ** 9
        for cx, cy in 후보:
            n = 충돌(cx, cy)
            if n < 최소:
                고름, 최소 = (cx, cy), n
            if n == 0:
                break
        cx, cy = 고름
        해시.setdefault((int(cx // 간격), int(cy // 간격)), []).append((cx, cy))
        bx, by = 바로(x0, y0)
        결과.append((cx, cy, math.hypot(cx - bx, cy - by) > 1.5))
    return 결과


_보조선말 = [
    ("중심선·기준선 이름", ("cen", "center", "centre", "centerline", "centreline", "cl", "axis", "axes", "grid", "gridline", "gridlines"),
     ("중심", "센터", "기준", "축선", "그리드", "통")),
    ("치수선 이름", ("dim", "dims", "dimen", "dimension", "dimensions"), ("치수",)),
    ("Defpoints(도면 보조점)", ("defpoints",), ()),
    ("도면 테두리·표제란 이름", ("frame", "border", "title", "titleblock", "tblock", "sheet", "tb"), ("도곽", "도면틀", "테두리", "표제")),
    ("해치(채움) 이름", ("hatch", "hat"), ("해치", "채움")),
    ("가상선·숨은선 이름", ("hidden", "hid", "phantom", "dashed"), ("은선", "가상", "점선")),
]


def _보조선이름(이름):
    """레이어 이름만 보고 보조선 같은지 말한다. → 까닭 또는 ''"""
    s = str(이름).lower()
    부분 = [p for p in re.split(r"[^0-9a-z가-힣]+", s) if p]
    부분 += [p.rstrip("0123456789") for p in 부분 if p.rstrip("0123456789") and p.rstrip("0123456789") != p]
    for 까닭, 말들, 한글 in _보조선말:
        for p in 부분:
            for t in 말들:
                if p == t or (len(t) >= 5 and p.startswith(t)):
                    return 까닭
        for h in 한글:
            if h in s:
                return 까닭
    return ""


def _보조선제안(길이, 선들):
    """센 선 중 보조선처럼 보이는 레이어를 까닭과 함께 제안한다(제안만 한다. 저장·제외는 사용자가 확인한 뒤 map으로).
    → [{"이름", "길이", "비율", "까닭"}]"""
    총 = sum(길이.values()) or 1.0
    상자 = {}
    for t, pts in 선들:
        if t not in 길이 or not pts:
            continue
        s = 상자.setdefault(t, [1e300, 1e300, -1e300, -1e300, 0, 0.0])
        s[4] += 1
        for q in pts:
            s[0], s[1], s[2], s[3] = min(s[0], q[0]), min(s[1], q[1]), max(s[2], q[0]), max(s[3], q[1])
        s[5] += sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    전체 = None
    if len(상자) >= 2:
        전체 = (min(s[0] for s in 상자.values()), min(s[1] for s in 상자.values()),
              max(s[2] for s in 상자.values()), max(s[3] for s in 상자.values()))
    out = []
    for t in 길이:
        까닭 = _보조선이름(t)
        if not 까닭 and 전체 and t in 상자:
            s = 상자[t]
            W_, H_ = 전체[2] - 전체[0], 전체[3] - 전체[1]
            둘레 = 2 * ((s[2] - s[0]) + (s[3] - s[1]))
            if (W_ > 0 and H_ > 0 and s[4] <= 12 and (s[2] - s[0]) >= 0.9 * W_ and (s[3] - s[1]) >= 0.9 * H_
                    and 둘레 > 0 and s[5] <= 2.5 * 둘레):
                까닭 = "그림 전체를 두르는 테두리처럼 보임"
        if 까닭:
            out.append({"이름": t, "길이": 길이[t], "비율": 100.0 * 길이[t] / 총, "까닭": 까닭})
    out.sort(key=lambda d: -d["길이"])
    return out[:8]


def _dxf견본(doc, 자료, 이름들):
    """센 블록의 모양을 작게 모아 둔다(범례의 기호 견본). 시간·크기를 제한한다."""
    import time
    from ezdxf import path as ezpath, bbox as ezbbox
    from ezdxf.disassemble import recursive_decompose
    종류 = _길이종류 + ("CIRCLE", "ELLIPSE")
    끝 = time.time() + 10
    견본 = 자료.setdefault("견본", {})
    for 이름 in 이름들:
        if time.time() > 끝:
            break
        try:
            if 이름 not in doc.blocks:
                continue
            ents = [e for e in recursive_decompose(doc.blocks[이름]) if e.dxftype() in 종류][:300]
            if not ents:
                continue
            bb = ezbbox.extents(ents)
            if not bb.has_data:
                continue
            크기 = max(bb.size.x, bb.size.y)
            if 크기 <= 0:
                continue
            폴 = []
            for e in ents:
                pts = [(a.x, a.y) for a in ezpath.make_path(e).flattening(크기 / 60)]
                if len(pts) > 40:
                    걸음 = len(pts) / 40.0
                    pts = [pts[int(i * 걸음)] for i in range(40)] + [pts[-1]]
                if len(pts) >= 2:
                    폴.append(pts)
                if len(폴) >= 60:
                    break
            if 폴:
                견본[이름] = 폴
        except Exception:
            continue


def _견본문(폴, 색, x, y, y아래, 중심=None, 반경=None, S=36):
    """기호 견본 그림(작은 SVG 조각). 폴=[pts]. 중심·반경이 없으면 모양에 맞춰 키운다."""
    if not 폴:
        return ""
    if 중심 is None:
        xs = [q[0] for p in 폴 for q in p]
        ys = [q[1] for p in 폴 for q in p]
        중심 = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        반경 = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 or 1.0
    k = (S / 2 - 3) / max(반경, 1e-12)

    def P(q):
        X = S / 2 + (q[0] - 중심[0]) * k
        Y = S / 2 + ((q[1] - 중심[1]) * k if y아래 else -(q[1] - 중심[1]) * k)
        return "%.1f,%.1f" % (X, Y)

    몸 = "".join('<polyline fill="none" stroke="%s" stroke-width="1" points="%s"/>' % (색, " ".join(P(q) for q in p)) for p in 폴)
    return ('<g class="견본" transform="translate(%d,%d)"><rect width="%d" height="%d" fill="#fff" stroke="#ccc"/>%s</g>'
            % (x, y, S, S, 몸))


def _수량그림(path, 개수, 길이, 제외개수, 제외길이, 자료, 매핑, 제목=""):
    """센 블록마다 종류별 색·번호를 찍고(표의 개수 = 찍힌 번호 수), 센 선은 색, 못 센 것은 회색으로 SVG를 쓴다.
    멀리 떨어진 덩어리는 따로 그린다. → (파일 경로, 찍힌 번호 수, 정보)"""
    점들 = [(_이름바꿈(raw, 매핑["블록"]), x, y) for raw, x, y in 자료.get("점", [])]
    선들 = [(_이름바꿈(n, 매핑["선"]), pts) for n, pts in 자료.get("선", [])]
    y아래 = bool(자료.get("y아래"))
    폴리 = [("g", None, pts) for pts in 자료.get("회색", [])] + [("s", t, pts) for t, pts in 선들]
    if not 점들 and not 폴리:
        raise ValueError("그릴 위치 정보가 없습니다")
    W, H, 옆 = 1400, 1000, 460
    점이름 = sorted(개수, key=lambda n: -개수[n])
    점색 = {n: _점색[i % len(_점색)] for i, n in enumerate(점이름)}
    선이름 = sorted(길이, key=lambda n: -길이[n])
    선색 = {n: (_선색[i] if i < len(_선색) else "#555555") for i, n in enumerate(선이름)}
    덩 = _덩어리나누기(점들, 폴리)
    보조 = _보조선제안(길이, 선들)

    def 뷰(c):
        xs, ys = [], []
        for i in c["점"]:
            xs.append(점들[i][1])
            ys.append(점들[i][2])
        for j in c["폴"]:
            for q in 폴리[j][2]:
                xs.append(q[0])
                ys.append(q[1])
        xs.sort()
        ys.sort()
        n = len(xs)
        # 덩어리를 이미 나눴으니 보통은 전체 범위를 쓴다. 한쪽으로 3배 넘게 길게 뻗은 낙서가 있을 때만 양끝 1%를 뺀다
        x0, x1, y0, y1 = xs[0], xs[-1], ys[0], ys[-1]
        if n >= 100:
            a, b = int(n * 0.01), int(n * 0.99) - 1
            if (xs[b] - xs[a]) * 3 < (xs[-1] - xs[0]) or (ys[b] - ys[a]) * 3 < (ys[-1] - ys[0]):
                x0, x1, y0, y1 = xs[a], xs[b], ys[a], ys[b]
        dx, dy = x1 - x0, y1 - y0
        if dx <= 0 and dy <= 0:
            dx = dy = 1.0
        sc = min((W - 60) / dx if dx > 0 else 1e18, (H - 60) / dy if dy > 0 else 1e18)
        ox = 30 + ((W - 60) - dx * sc) / 2
        oy = 30 + ((H - 60) - dy * sc) / 2

        def T(x, y):
            X = ox + (x - x0) * sc
            Y = (oy + (y - y0) * sc) if y아래 else (H - oy - (y - y0) * sc)
            return X, Y
        return T

    # 그릴 덩어리: 본 도면 + 센 것이 있는 덩어리(최대 40). 그림만 있는 덩어리는 개수만 알린다
    그릴 = []
    for ci, c in enumerate(덩):
        c["idx"] = ci + 1
        c["마크수"] = sum(1 for i in c["점"] if 점들[i][0] in 점색)
        if (ci == 0 or c["마크수"]) and len(그릴) < 40:
            그릴.append(c)
    # 번호: 본 도면부터, 덩어리 안에서는 읽는 순서(위→아래, 왼→오)로 종류별 1..N
    번호끝 = {}
    for c in 그릴:
        T = 뷰(c)
        c["T"] = T
        순서 = []
        for i in c["점"]:
            t, x, y = 점들[i]
            if t in 점색:
                X, Y = T(x, y)
                순서.append((Y // 25, X, i))
        순서.sort()
        c["번호"] = []
        c["센것"] = {}
        for _r, _c, i in 순서:
            t = 점들[i][0]
            번호끝[t] = 번호끝.get(t, 0) + 1
            c["번호"].append((i, t, 번호끝[t]))
            c["센것"].setdefault(t, []).append(번호끝[t])
    # 기호 견본 재료: 센 블록 이름마다 모양(DXF는 블록 안 그림, PDF는 첫 글자 둘레 그림)
    첫점, 센수 = {}, {}
    for raw, x, y in 자료.get("점", []):
        첫점.setdefault(raw, (x, y))
        센수[raw] = 센수.get(raw, 0) + 1
    견본재료 = {}
    for raw in sorted(센수, key=lambda r: -센수[r]):
        t = _이름바꿈(raw, 매핑["블록"])
        if t not in 점색 or t in 견본재료 or len(견본재료) >= 40:
            continue
        if raw in 자료.get("견본", {}):
            견본재료[t] = (자료["견본"][raw], None, None)
        elif 자료.get("견본반경"):
            R = 자료["견본반경"]
            cx, cy = 첫점[raw]
            근처 = [pts for _k, _t, pts in 폴리 if pts and abs(pts[0][0] - cx) <= 2 * R and abs(pts[0][1] - cy) <= 2 * R][:80]
            if 근처:
                견본재료[t] = (근처, (cx, cy), R)

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    def 파일이름(di, c):
        return out if di == 0 else out.with_name("%s_덩어리%d%s" % (out.stem, c["idx"], out.suffix))

    못그린마크 = sum(c["마크수"] for c in 덩 if c not in 그릴)
    정보 = {"전체덩어리": len(덩), "덩어리": [], "보조선": 보조, "옮김": 0,
          "그림만": sum(1 for c in 덩 if c not in 그릴 and not c["마크수"]), "못그린마크": 못그린마크}
    for di, c in enumerate(그릴):
        c["합"] = sum(len(v) for v in c["센것"].values())
        정보["덩어리"].append({"번호": c["idx"], "마크": c["합"], "센것": {t: len(v) for t, v in c["센것"].items()},
                           "파일": str(파일이름(di, c)), "크기": c["수"]})

    for di, c in enumerate(그릴):
        ci = c["idx"] - 1
        T = c["T"]
        밖 = [0]
        g = ['<clipPath id="영역"><rect x="0" y="0" width="%d" height="%d"/></clipPath><g clip-path="url(#영역)">' % (W, H)]
        g.append('<g id="회색" opacity="0.9">' + "".join(
            '<polyline fill="none" stroke="#c4c4c4" stroke-width="0.6" stroke-opacity="1.0" points="%s"/>' % " ".join("%.1f,%.1f" % T(*q) for q in 폴리[j][2])
            for j in c["폴"] if 폴리[j][0] == "g" or 폴리[j][1] not in 선색) + "</g>")
        g.append('<g id="센선">' + "".join(
            '<polyline fill="none" stroke="%s" stroke-width="1.6" stroke-opacity="1.0" points="%s"/>' % (선색[폴리[j][1]], " ".join("%.1f,%.1f" % T(*q) for q in 폴리[j][2]))
            for j in c["폴"] if 폴리[j][0] == "s" and 폴리[j][1] in 선색) + "</g>")
        # 번호 자리: 겹치면 옆으로 빼고 가는 선으로 제자리와 잇는다
        앵커 = []
        for i, t, n in c["번호"]:
            X, Y = T(점들[i][1], 점들[i][2])
            cx, cy = min(max(X, 14), W - 14), min(max(Y, 14), H - 14)
            if (cx, cy) != (X, Y):
                밖[0] += 1
            앵커.append((cx, cy))
        자리 = _번호자리(앵커, 8, W, H)
        마크, 줄 = [], []
        옮김 = 0
        for (i, t, n), (ax, ay), (X, Y, 옮) in zip(c["번호"], 앵커, 자리):
            r = 7 if n < 100 else 9
            if 옮:
                옮김 += 1
                줄.append('<line class="leader" x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.8"/>'
                        '<circle class="anchor" cx="%.1f" cy="%.1f" r="2.2" fill="%s"/>' % (ax, ay, X, Y, 점색[t], ax, ay, 점색[t]))
            마크.append('<g class="mark" data-item="%s" data-n="%d" data-cluster="%d"><circle cx="%.1f" cy="%.1f" r="%d" fill="%s" stroke="#fff" stroke-width="1"/>'
                      '<text x="%.1f" y="%.1f" font-size="%d" fill="#fff" text-anchor="middle" font-family="sans-serif" font-weight="bold">%d</text></g>'
                      % (_xml(t), n, ci + 1, X, Y, r, 점색[t], X, Y + 3, 8 if n < 100 else 7, n))
        정보["옮김"] += 옮김
        제외점 = []
        for i in c["점"]:
            if 점들[i][0] == "제외":
                X, Y = T(점들[i][1], 점들[i][2])
                제외점.append('<circle class="excluded" cx="%.1f" cy="%.1f" r="5" fill="none" stroke="#999" stroke-width="1"/>' % (X, Y))
        g.append('</g>')
        g.append('<g id="리더">' + "".join(줄) + "</g>")
        g.append('<g id="번호">' + "".join(마크) + "</g>")
        g.append('<g id="제외">' + "".join(제외점) + "</g>")
        # 범례
        L = []
        px = W + 15
        yy = 36
        L.append('<text x="%d" y="%d" font-size="16" font-weight="bold" font-family="sans-serif">%s</text>' % (px, yy, _xml(제목 or "센 자리 표시")))
        yy += 24
        if len(덩) > 1:
            L.append('<text x="%d" y="%d" font-size="13" fill="#a33" font-family="sans-serif">덩어리 %d / %d%s</text>'
                     % (px, yy, ci + 1, len(덩), " (본 도면)" if di == 0 else ""))
            yy += 20
        L.append('<text x="%d" y="%d" font-size="12" fill="#555" font-family="sans-serif">색·이름·개수 (번호는 그림 속 번호와 같음)</text>' % (px, yy))
        yy += 22
        for n in 점이름:
            v = c["센것"].get(n, [])
            if di > 0 and not v:
                continue
            견 = 견본재료.get(n)
            높이 = 42 if 견 else 24
            if 견:
                L.append(_견본문(견[0], 점색[n], px + 16, yy - 14, y아래, 견[1], 견[2]))
            L.append('<circle cx="%d" cy="%d" r="6" fill="%s"/>' % (px + 6, yy + (4 if 견 else -4), 점색[n]))
            tx = px + (60 if 견 else 20)
            if v:
                뜻 = "총 %d개 · 이 그림 %d개 (%d~%d)" % (개수[n], len(v), v[0], v[-1]) if len(덩) > 1 else "%d개 (1~%d)" % (개수[n], 개수[n])
            else:
                뜻 = "총 %d개 · 이 그림엔 없음(다른 덩어리)" % 개수[n]
            L.append('<text x="%d" y="%d" font-size="13" font-family="sans-serif">%s</text>' % (tx, yy + (6 if 견 else 0), _xml(n)[:30]))
            if 견:
                L.append('<text x="%d" y="%d" font-size="11" fill="#555" font-family="sans-serif">%s</text>' % (tx, yy + 22, _xml(뜻)))
            else:
                L.append('<text x="%d" y="%d" font-size="11" fill="#555" font-family="sans-serif" dx="%d">%s</text>' % (tx, yy, 8 * min(len(n), 30) + 6, _xml(뜻)))
            yy += 높이
        if not 점이름:
            L.append('<text x="%d" y="%d" font-size="13" fill="#888" font-family="sans-serif">센 블록이 없습니다</text>' % (px, yy))
            yy += 22
        yy += 8
        L.append('<text x="%d" y="%d" font-size="12" fill="#555" font-family="sans-serif">센 선 길이(m, 색 = 레이어·굵기)</text>' % (px, yy))
        yy += 20
        for n in 선이름[:24]:
            L.append('<rect x="%d" y="%d" width="16" height="4" fill="%s"/><text x="%d" y="%d" font-size="12" font-family="sans-serif">%s  %s m</text>'
                     % (px, yy - 8, 선색[n], px + 24, yy, _xml(n)[:34], format(길이[n], ",.2f")))
            yy += 19
        if len(선이름) > 24:
            기타 = sum(길이[n] for n in 선이름[24:])
            L.append('<rect x="%d" y="%d" width="16" height="4" fill="#555555"/><text x="%d" y="%d" font-size="12" font-family="sans-serif">기타 %d개  %s m</text>'
                     % (px, yy - 8, px + 24, yy, len(선이름) - 24, format(기타, ",.2f")))
            yy += 19
        if 보조:
            yy += 6
            L.append('<text x="%d" y="%d" font-size="12" fill="#a05000" font-family="sans-serif">보조선 후보 (빼도 될까요? 아직 세고 있음)</text>' % (px, yy))
            yy += 17
            for b_ in 보조[:4]:
                L.append('<text x="%d" y="%d" font-size="11" fill="#a05000" font-family="sans-serif">%s  %s m (%d%%) · %s</text>'
                         % (px + 8, yy, _xml(b_["이름"])[:22], format(b_["길이"], ",.1f"), round(b_["비율"]), _xml(b_["까닭"])[:20]))
                yy += 16
        yy += 8
        L.append('<rect x="%d" y="%d" width="16" height="4" fill="#c4c4c4"/><text x="%d" y="%d" font-size="12" fill="#666" font-family="sans-serif">회색 = 세지 않은 그림</text>'
                 % (px, yy - 8, px + 24, yy))
        yy += 19
        if 옮김:
            L.append('<text x="%d" y="%d" font-size="11" fill="#555" font-family="sans-serif">겹쳐서 옆으로 뺀 번호 %d개(가는 선이 제자리)</text>' % (px, yy, 옮김))
            yy += 17
        if 밖[0]:
            L.append('<text x="%d" y="%d" font-size="12" fill="#a33" font-family="sans-serif">그림 범위 밖 번호 %d개는 가장자리에 찍었습니다</text>' % (px, yy, 밖[0]))
            yy += 19
        if di == 0 and len(덩) > 1:
            다른 = [d for d in 정보["덩어리"] if d["번호"] != c["idx"]]
            L.append('<text x="%d" y="%d" font-size="12" fill="#a33" font-family="sans-serif">다른 덩어리 %d개(센 것 %d개)는 따로 그렸습니다</text>'
                     % (px, yy, len(덩) - 1, sum(d["마크"] for d in 다른) + 못그린마크))
            yy += 17
            for d in 다른[:8]:
                if d["파일"]:
                    L.append('<text x="%d" y="%d" font-size="11" fill="#555" font-family="sans-serif">덩어리 %d: 센 것 %d개 · %s</text>'
                             % (px + 8, yy, d["번호"], d["마크"], _xml(Path(d["파일"]).name)[:36]))
                    yy += 15
        if 제외개수 or 제외길이:
            L.append('<text x="%d" y="%d" font-size="12" fill="#666" font-family="sans-serif">내가 제외한 것(회색):</text>' % (px, yy))
            yy += 18
            for n, v in 제외개수.items():
                L.append('<text x="%d" y="%d" font-size="12" fill="#888" font-family="sans-serif">블록 %d개 (번호 없는 회색 동그라미)</text>' % (px + 10, yy, v))
                yy += 17
            for n, v in sorted(제외길이.items(), key=lambda a: -a[1])[:12]:
                L.append('<text x="%d" y="%d" font-size="12" fill="#888" font-family="sans-serif">선 %s  %s m</text>' % (px + 10, yy, _xml(n)[:34], format(v, ",.2f")))
                yy += 17
        if 자료.get("회색잘림"):
            L.append('<text x="%d" y="%d" font-size="11" fill="#a00" font-family="sans-serif">그림이 너무 커서 회색 바탕 일부를 줄였습니다</text>' % (px, yy + 4))
            yy += 18
        L.append('<text x="%d" y="%d" font-size="11" fill="#888" font-family="sans-serif">참고용, 안전을 보증하지 않습니다. 표의 개수 = 찍힌 번호 수.</text>' % (px, max(yy + 20, 60)))
        h = max(H, yy + 50)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
               '<rect width="100%%" height="100%%" fill="#fff"/>%s'
               '<rect x="%d" y="0" width="%d" height="%d" fill="#f6f6f6"/><rect x="0" y="%d" width="%d" height="%d" fill="#fff"/>%s</svg>'
               % (W + 옆, h, W + 옆, h, "".join(g), W, 옆, h, H, W, max(h - H, 0), "".join(L)))
        파일이름(di, c).write_text(svg, encoding="utf-8")
    합 = sum(번호끝.values())
    assert 합 + 못그린마크 == sum(개수.values()), "표의 개수와 찍힌 번호 수가 다릅니다"
    return str(out), 합, 정보


def _읽기옵션표(옵션):
    """옵션 말들 → dict(단위·축척·쪽·이름·매핑·그림·그림없음)"""
    옵션 = list(옵션)
    out = {"축척": None, "쪽": 1, "이름": "", "매핑": "", "그림": "", "그림없음": False, "벽만": "", "표": ""}
    if "그림없음" in 옵션:
        옵션.remove("그림없음")
        out["그림없음"] = True
    for key in ("축척", "쪽", "이름", "매핑", "그림", "벽만", "표"):
        if key in 옵션:
            i = 옵션.index(key)
            v = 옵션[i + 1] if i + 1 < len(옵션) else ""
            옵션 = 옵션[:i] + 옵션[i + 2:]
            out[key] = (_num(v) if key in ("축척", "쪽") else v)
            if key == "쪽":
                out[key] = int(out[key] or 1)
    out["단위"] = 옵션[0] if 옵션 else ""
    return out


def cmd_map(*a):
    """map 블록 *$변기 변기 | map 선 CEN 제외 | map 굵기 0.36 제외 | map 보기 | map 지우기 블록 패턴 — 이름 묶기·제외 결정을 파일에 저장."""
    a = list(a)
    경로 = ""
    if a and a[0].lower().endswith(".json"):
        경로 = a.pop(0)
    f = _매핑경로(경로)
    if not a or a[0] == "보기":
        m = _매핑읽기(경로)
        print(f"매핑 파일: {f}" + ("" if f.exists() else " (아직 없음)"))
        for 종류 in ("블록", "선"):
            if m[종류]:
                print(f"{종류}:")
                for p_, t in m[종류].items():
                    print(f"  {p_} → {t}")
        if m["벽만"]:
            print(f"벽만 기본값(PDF takeoff에 자동 적용): {m['벽만']}")
        if not (m["블록"] or m["선"] or m["벽만"]):
            print("저장된 결정이 없습니다. 예: map 블록 *$변기 변기 / map 선 CEN 제외 / map 굵기 0.36 제외")
        return
    if a[0] == "벽만":
        m = _매핑읽기(경로)
        if len(a) < 2:
            return print("쓰는 법: map 벽만 색#000000굵기4.91 (PDF takeoff 때 이 선만 벽으로 셈, 쉼표로 여러 개) / map 벽만 지우기")
        m["벽만"] = "" if a[1] == "지우기" else " ".join(a[1:])
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return print("벽만 기본값을 지웠습니다" if not m["벽만"] else f"저장했습니다: 벽만 기본값 {m['벽만']} (이후 PDF takeoff·estimate에 자동 적용, 안 맞는 PDF는 전체를 셈, 끄려면 `벽만 전체` 또는 map 벽만 지우기)")
    if a[0] == "지우기":
        if len(a) < 3:
            return print("쓰는 법: map 지우기 블록|선 패턴")
        m = _매핑읽기(경로)
        종류 = "선" if a[1] in ("선", "굵기") else "블록"
        if a[2] in m[종류]:
            del m[종류][a[2]]
            f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
            return print(f"지웠습니다: {종류} {a[2]}")
        return print("그런 결정이 없습니다. map 보기로 확인하세요")
    if a[0] in ("블록", "선", "굵기") and len(a) >= 3:
        종류 = "블록" if a[0] == "블록" else "선"
        패턴 = a[1] if a[0] != "굵기" else "*굵기%.2f" % _num(a[1])
        품목 = " ".join(a[2:])
        m = _매핑읽기(경로)
        m[종류][패턴] = 품목
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return print(f"저장했습니다: {종류} {패턴} → {품목}   (다음 takeoff·estimate부터 적용, 파일: {f})")
    print("쓰는 법: map 블록 패턴 품목|제외 / map 선 패턴 품목|제외 / map 굵기 0.36 제외 / map 보기 / map 지우기 블록|선 패턴   (패턴에 * 사용 가능)")



def _그림소식(정보):
    """_수량그림이 알려 준 덩어리·보조선 정보를 말로 풀어 쓴다."""
    덩 = 정보["덩어리"]
    if 정보["전체덩어리"] > 1 and 덩:
        본 = 덩[0]
        print(f"그림이 서로 멀리 떨어진 덩어리 {정보['전체덩어리']}개로 나뉘어, 본 도면(덩어리 {본['번호']}, 센 것 {본['마크']}개)을 크게 그렸습니다.")
        다른 = 덩[1:]
        if 다른 or 정보["못그린마크"]:
            print(f"다른 덩어리 {정보['전체덩어리'] - 1}개, 그 안에 센 것 {sum(d['마크'] for d in 다른) + 정보['못그린마크']}개:")
        for d in 다른:
            종류 = ", ".join(f"{n} {v}" for n, v in sorted(d["센것"].items(), key=lambda a: -a[1]))
            print(f"  덩어리 {d['번호']}: 센 것 {d['마크']}개 ({종류}) → {d['파일']}")
        if 정보["그림만"]:
            print(f"  그림만 있고 센 것은 없는 덩어리 {정보['그림만']}개는 따로 그리지 않았습니다.")
        if 정보["못그린마크"]:
            print(f"  그림 수를 줄이느라 못 그린 덩어리에 센 것 {정보['못그린마크']}개가 더 있습니다(표의 개수에는 들어 있음).")
        센덩 = [d for d in 덩 if d["센것"]]
        if len(센덩) > 1:
            이름들 = sorted({n for d in 센덩 for n in d["센것"]})
            print("덩어리별 개수:")
            for n in 이름들:
                print(f"  {n}: " + " · ".join(f"덩어리{d['번호']} {d['센것'].get(n, 0)}" for d in 센덩))
    if 정보["옮김"]:
        print(f"번호가 겹쳐 옆으로 뺀 것 {정보['옮김']}개는 가는 선으로 제자리와 이어 놓았습니다.")
    if 정보["보조선"]:
        print("보조선처럼 보이는 레이어(빼도 될까요? 아직 센 선 길이에 들어 있습니다. 빼기로 하시면 알려 주세요):")
        for b in 정보["보조선"]:
            print(f"  {b['이름']}  {b['길이']:,.1f}m (센 선 전체의 {b['비율']:.0f}%) — {b['까닭']} → 빼려면 말씀하세요: map 선 {b['이름']} 제외")


def _수량읽고매핑(file, 옵션):
    """도면을 읽고 매핑 파일을 적용한다. → (옵션dict, 개수, 길이, 말, 겹침, 자료, 매핑, 제외개수, 제외길이, 원래개수)"""
    o = _읽기옵션표(옵션)
    자료 = {}
    개수0, 길이0, 말, 겹침 = _도면읽기(file, o["단위"], o["축척"], o["쪽"], 자료)
    매핑 = _매핑읽기(o["매핑"])
    저장쓴 = False
    if o["벽만"] == "전체":
        o["벽만"] = ""
    elif not o["벽만"] and 매핑.get("벽만") and str(file).lower().endswith(".pdf"):
        o["벽만"], 저장쓴 = 매핑["벽만"], True
    if o["벽만"]:
        import fnmatch
        import glob
        조각 = [t.strip().lower().replace(" ", "") for t in str(o["벽만"]).split(",") if t.strip()]
        남길 = [k_ for k_ in 길이0 if any(fnmatch.fnmatchcase(_이름바꿈(k_, 매핑["선"]).lower().replace(" ", ""), "*" + t + "*") for t in 조각)]
        if not 남길 and 저장쓴:
            자료["벽만없음"] = o["벽만"]
            o["벽만"] = ""
        elif not 남길:
            raise ValueError("'%s'에 맞는 선이 없습니다. 있는 선: %s" % (o["벽만"], ", ".join(sorted(길이0, key=lambda k_: -길이0[k_])[:8])))
    if o["벽만"]:
        매핑 = {"블록": dict(매핑["블록"]), "선": dict(매핑["선"])}  # 저장하지 않는 한 번짜리 제외
        for k_ in 길이0:
            if k_ not in 남길 and _이름바꿈(k_, 매핑["선"]) == k_:
                매핑["선"][glob.escape(k_)] = "제외"
        자료["벽만"] = (", ".join(조각), len(남길), len(길이0) - len(남길), 저장쓴)
    개수, 길이, 뺀개수, 뺀길이 = _매핑적용(개수0, 길이0, 매핑)
    return o, 개수, 길이, 말, 겹침, 자료, 매핑, 뺀개수, 뺀길이, 개수0


def cmd_takeoff(file="", *옵션):
    """takeoff 도면.dxf [단위] [그림 파일.svg|그림없음] [매핑 파일.json] [표 파일.csv] [벽만 굵기값|전체] — 블록 개수·레이어별 길이를 세고, 센 자리를 색·번호로 그린 그림(SVG)을 만든다."""
    if not file:
        return print("쓰는 법: takeoff 도면.dxf [단위]   (DXF·DWG·벡터 PDF. 센 자리를 색·번호로 그린 수량표시.svg도 만듭니다)")
    try:
        o, 개수, 길이, 말, 겹침, 자료, 매핑, 뺀개수, 뺀길이, 개수0 = _수량읽고매핑(file, 옵션)
    except ValueError as e:
        return print(e)
    print(f"도면 단위: {말}")
    규칙수 = len(매핑["블록"]) + len(매핑["선"])
    if 규칙수:
        print(f"저장된 결정 {규칙수}개를 적용했습니다(map 보기로 확인)")
    print("블록(기호) 개수:" if 개수 else "블록(기호)이 없습니다")
    for k_, v in sorted(개수.items(), key=lambda x: -x[1]):
        print(f"  {k_}: {v}개")
    print("레이어별 선 길이:" if 길이 else "선이 없습니다")
    for k_, v in sorted(길이.items(), key=lambda x: -x[1]):
        print(f"  {k_}: {v:,.2f}m")
    if 자료.get("벽만"):
        조, 남, 뺌, 저장쓴 = 자료["벽만"]
        print(f"벽만 보기{'(저장해 둔 기본값, 전체를 보려면 `벽만 전체`)' if 저장쓴 else ''}: '{조}'가 들어간 선 {남}종만 세고 나머지 선 {뺌}종은 이번에만 뺐습니다(파일에 저장 안 됨, 그림에는 회색). 정말 벽인지 그림으로 확인해 주세요. 벽을 두 줄로 그린 도면이면 길이가 두 배로 잡힙니다.")
    else:
        if 자료.get("벽만없음"):
            print(f"저장해 둔 벽만 기본값 '{자료['벽만없음']}'에 맞는 선이 이 PDF에 없어 전체 선을 셌습니다(바꾸려면 `map 벽만 이름`, 끄려면 `map 벽만 지우기`).")
    if 자료.get("벽만"):
        pass
    elif 자료.get("선통계") and 길이:
        후보 = sorted(((k_, 자료["선통계"][k_]) for k_ in 길이 if k_ in 자료["선통계"]), key=lambda a: -a[1][1])
        후보 = [(k_, st) for k_, st in 후보 if st[1] > 0][:4]
        if 후보:
            print("벽·외곽선만 세고 싶으면 아래 중 하나를 골라 같은 명령 끝에 `벽만 ○○`(○○는 아래 선 이름, 굵기만 써도 됨)을 붙이세요(1m 넘는 긴 선이 많은 순. 빗금·치수선·가구가 섞여 있을 수 있음):")
            for k_, st in 후보:
                print(f"  {k_}: 가닥 {st[0]:,}개, 1m 넘는 선 합 {st[1]:,.0f}m → 벽만 {k_.replace(' ', '')}")
    if 뺀개수 or 뺀길이:
        print("제외하기로 한 것(세지 않음): " + ", ".join([f"블록 {n} {v}개" for n, v in 뺀개수.items()] + [f"선 {n} {v:,.1f}m" for n, v in 뺀길이.items()]))
    if 겹침:
        print(f"같은 자리에 겹쳐 그린 선 {겹침}개는 한 번만 셌습니다")
    제안 = _묶음제안(개수0, 매핑)
    if 제안:
        print("이름이 비슷한 블록이 있습니다(제안일 뿐, 자동으로 합치지 않았습니다. 같은 것이 맞으면 알려 주세요):")
        for 끝, (패턴, 이름들) in 제안.items():
            print(f"  '{끝}'으로 끝나는 {len(이름들)}종({sum(개수0[n] for n in 이름들)}개) → 합치려면: map 블록 {패턴} {끝}")
    if o["그림없음"]:
        pass
    elif not 자료.get("점") and not 자료.get("선") and not 자료.get("회색"):
        print("이 파일에는 도면 위치 정보가 없어 그림은 만들지 않았습니다(수량표 .json 등).")
    else:
        그림 = o["그림"] or str(_k().ROOT / "projects" / (o["이름"] or "수량_표시") / "수량표시.svg")
        try:
            f, 합, 정보 = _수량그림(그림, 개수, 길이, 뺀개수, 뺀길이, 자료, 매핑, "수량 표시: " + Path(file).stem)
            print(f"센 자리 그림: {f}  (색·번호 {합}개, 표와 같은 수. 회색은 세지 않은 그림)")
            _그림소식(정보)
        except (ValueError, OSError) as e:
            print(f"그림은 만들지 못했습니다: {e}")
    if o["표"]:
        try:
            print(f"표 파일: {_수량표쓰기(o['표'], 개수, 길이)}  (엑셀로 열림)")
        except OSError as e:
            print(f"표 파일은 만들지 못했습니다: {e}")
    print("도면에 그려진 만큼만 셉니다(여유 길이·수직 구간·그리지 않은 부분은 빠짐). 레이어·블록 이름이 제각각이면 어떤 것이 무엇인지 알려 주세요(map으로 저장). " + REF)


def _견적계산(개수, 길이, 표):
    """수량 × 단가표 → 줄별 금액과 합계."""
    import fnmatch
    노임 = 표.get("노임", {})
    요율 = {**{"간접노무비": 0, "경비": 0, "일반관리비": 0, "이윤": 0, "부가세": 0.1}, **표.get("요율", {})}
    줄, 쓴블록, 쓴레이어, 빈칸 = [], set(), set(), []
    for it in 표.get("항목", []):
        찾기 = str(it.get("찾기", ""))
        수량 = None
        if "수량" in it:
            수량 = float(it["수량"])
        elif 찾기.lower().startswith("블록:"):
            패턴 = 찾기[3:].lower()
            hit = [n for n in 개수 if fnmatch.fnmatchcase(n.lower(), 패턴)]
            쓴블록.update(hit)
            수량 = float(sum(개수[n] for n in hit))
        elif 찾기.lower().startswith("레이어:"):
            패턴 = 찾기[4:].lower()
            hit = [n for n in 길이 if fnmatch.fnmatchcase(n.lower(), 패턴)]
            쓴레이어.update(hit)
            수량 = sum(길이[n] for n in hit)
        else:
            raise ValueError(f"항목 '{it.get('이름', '?')}'에 찾기(블록:이름 또는 레이어:이름)나 수량이 필요합니다")
        할증 = float(it.get("할증", 1.0))
        단가 = float(it.get("자재단가", 0))
        품 = it.get("품", {})
        노무단가 = 0.0
        for 직종, 인 in 품.items():
            if 직종 not in 노임:
                raise ValueError(f"'{직종}' 노임이 노임 칸에 없습니다")
            노무단가 += float(인) * float(노임[직종])
        if 단가 == 0 and 노무단가 == 0:
            빈칸.append(it.get("이름", 찾기))
        줄.append({"이름": it.get("이름", 찾기), "단위": it.get("단위", ""), "수량": 수량, "할증": 할증,
                   "재료": round(수량 * 할증 * 단가), "노무": round(수량 * 노무단가), "단가": 단가, "노무단가": 노무단가})
    재료 = sum(r["재료"] for r in 줄)
    직노 = sum(r["노무"] for r in 줄)
    간노 = round(직노 * float(요율["간접노무비"]))
    경비 = round((재료 + 직노) * float(요율["경비"]))
    순공사 = 재료 + 직노 + 간노 + 경비
    일관 = round(순공사 * float(요율["일반관리비"]))
    이윤 = round((직노 + 간노 + 경비 + 일관) * float(요율["이윤"]))
    공급 = 순공사 + 일관 + 이윤
    부가 = round(공급 * float(요율["부가세"]))
    합 = {"재료비": 재료, "직접노무비": 직노, "간접노무비": 간노, "경비": 경비, "순공사원가": 순공사,
          "일반관리비": 일관, "이윤": 이윤, "공급가액": 공급, "부가세": 부가, "합계": 공급 + 부가}
    빠진블록 = {n: v for n, v in 개수.items() if n not in 쓴블록}
    빠진레이어 = {n: v for n, v in 길이.items() if n not in 쓴레이어}
    return 줄, 합, 빠진블록, 빠진레이어, 빈칸


def cmd_estimate(file="", 표파일="", *옵션):
    """estimate 도면.dxf 단가표.json [단위] [이름 저장이름] — 도면 수량 × 내 단가표로 공사비 어림. estimate 양식 → 빈 단가표 만들기."""
    if file == "양식":
        k = _k()
        out = Path(표파일) if 표파일 else k.ROOT / "projects" / "견적단가표_양식.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(_견적양식, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"빈 단가표를 만들었습니다: {out}")
        print("노임·품(인)·자재단가·요율은 비어 있습니다. 해당 연도 공표본(표준품셈·시중노임단가)과 거래처 단가를 보고 채워 주세요. 값을 지어내지 않습니다.")
        return
    if not file or not 표파일:
        return print("쓰는 법: estimate 도면.dxf 단가표.json [단위] [이름 저장이름]   처음이면 먼저 estimate 양식 (빈 단가표 만들기)")
    try:
        o, 개수, 길이, 말, 겹침, 자료, 매핑, 뺀개수, 뺀길이, _개수0 = _수량읽고매핑(file, 옵션)
        이름 = o["이름"]
        표 = json.loads(Path(표파일).read_text(encoding="utf-8-sig"))
        줄, 합, 빠진블록, 빠진레이어, 빈칸 = _견적계산(개수, 길이, 표)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        return print(f"견적을 못 냈습니다: {e}")
    print(f"도면 단위: {말}")
    print("공사비 어림 (원)")
    for r in 줄:
        q = f"{r['수량']:,.2f}" if r["단위"] == "m" else f"{r['수량']:,.0f}"
        print(f"  {r['이름']}  {q}{r['단위']}  재료 {r['재료']:,}  노무 {r['노무']:,}")
    for k_, v in 합.items():
        print(f"  {k_}: {v:,}")
    if 빠진블록 or 빠진레이어:
        print("단가표에 없음(견적에서 빠짐): " + ", ".join([f"블록 {n} {v}개" for n, v in 빠진블록.items()] + [f"레이어 {n} {v:,.1f}m" for n, v in 빠진레이어.items()]))
    if 빈칸:
        print("단가·품이 0이라 금액이 안 잡힌 항목: " + ", ".join(빈칸))
    if 뺀개수 or 뺀길이:
        print("제외하기로 한 것(견적에서 뺌): " + ", ".join([f"블록 {n} {v}개" for n, v in 뺀개수.items()] + [f"선 {n} {v:,.1f}m" for n, v in 뺀길이.items()]))
    if 겹침:
        print(f"겹쳐 그린 선 {겹침}개는 한 번만 셌습니다")
    if o["그림"] and (자료.get("점") or 자료.get("선")):
        try:
            f, 합, 정보 = _수량그림(o["그림"], 개수, 길이, 뺀개수, 뺀길이, 자료, 매핑, "수량 표시: " + Path(file).stem)
            print(f"센 자리 그림: {f}")
            _그림소식(정보)
        except (ValueError, OSError) as e:
            print(f"그림은 만들지 못했습니다: {e}")
    if 이름:
        import csv
        out = _k().ROOT / "projects" / 이름
        out.mkdir(parents=True, exist_ok=True)
        f = out / "견적내역서.csv"
        with open(f, "w", encoding="utf-8-sig", newline="") as fp:
            w = csv.writer(fp)
            w.writerow(["항목", "단위", "수량", "할증", "재료비", "노무비"])
            for r in 줄:
                w.writerow([r["이름"], r["단위"], round(r["수량"], 2), r["할증"], r["재료"], r["노무"]])
            for k_, v in 합.items():
                w.writerow([k_, "", "", "", "", v])
        print(f"내역서: {f}")
    print("도면에 그려진 수량만 센 어림입니다(여유·수직 구간·그리지 않은 것 제외). 품·노임·요율은 내 단가표 값이고 공식 공표본과 맞는지는 확인해야 합니다. 제출·입찰용 금액은 전문가 확인. " + REF)


def cmd_qty(이름="", *값들):
    """qty 이름 AP=5 ODF=2 케이블=17m — 사진·PDF를 눈으로 세어 적은 수량표(estimate에 도면 대신 쓴다)."""
    if not 이름 or not 값들:
        return print("쓰는 법: qty 이름 AP=5 ODF=2 케이블=17m   (개수는 숫자, 길이는 m를 붙임. 이름 대신 경로.json도 됨)")
    블록, 레이어 = {}, {}
    for 값 in 값들:
        if "=" not in 값:
            return print(f"'{값}'은(는) 이름=값 모양이 아닙니다")
        k_, v = 값.split("=", 1)
        if v.lower().endswith("m"):
            n = _num(v[:-1])
            대상 = 레이어
        else:
            n = _num(v)
            대상 = 블록
        if n is None or n < 0:
            return print(f"'{값}'의 수량을 읽지 못했습니다")
        대상[k_] = 대상.get(k_, 0) + n
    f = Path(이름) if 이름.lower().endswith(".json") else _k().ROOT / "projects" / 이름 / "수량표.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"블록": 블록, "레이어": 레이어, "_안내": "그림을 눈으로 세어 적은 값입니다. 세다가 놓쳤을 수 있으니 확인하세요."}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"수량표: {f}")
    for k_, v in 블록.items():
        print(f"  {k_}: {v:g}개")
    for k_, v in 레이어.items():
        print(f"  {k_}: {v:g}m")
    print("이 수량표를 `estimate 수량표.json 단가표.json`에 도면 대신 넣으면 견적이 나옵니다(단가표 찾기는 블록:이름·레이어:이름 그대로). 눈으로 센 값이라 사람이 한 번 확인해야 합니다. " + REF)


def _견적시험():
    """시험용 도면(AP 5개·케이블 17m)과 가짜 단가표. 시험용 숫자일 뿐 실제 단가가 아니다."""
    import ezdxf
    import tempfile
    d = Path(tempfile.mkdtemp())
    doc = ezdxf.new("R2010")
    doc.units = 4
    b = doc.blocks.new("AP")
    b.add_circle((0, 0), 100)
    r = doc.blocks.new("RACK")
    r.add_blockref("AP", (0, 0))
    r.add_blockref("AP", (500, 0))
    msp = doc.modelspace()
    for x in range(3):
        msp.add_blockref("AP", (x * 1000, 0))
    msp.add_blockref("RACK", (0, 5000))
    msp.add_blockref("ODF", (0, 0)) if "ODF" in doc.blocks else None
    od = doc.blocks.new("ODF")
    od.add_circle((0, 0), 50)
    msp.add_blockref("ODF", (9000, 0))
    msp.add_blockref("ODF", (9500, 0))
    doc.layers.add("케이블")
    msp.add_line((0, 0), (10000, 0), dxfattribs={"layer": "케이블"})
    msp.add_line((0, 0), (10000, 0), dxfattribs={"layer": "케이블"})
    msp.add_lwpolyline([(0, 100), (3000, 100), (3000, 4100)], dxfattribs={"layer": "케이블"})
    dxf = d / "시험.dxf"
    doc.saveas(str(dxf))
    표 = {"노임": {"통신설비공": 100000},
          "요율": {"간접노무비": 0, "경비": 0, "일반관리비": 0.1, "이윤": 0.1, "부가세": 0.1},
          "항목": [{"찾기": "블록:ap", "이름": "AP", "단위": "개", "자재단가": 50000, "품": {"통신설비공": 0.5}, "할증": 1.0},
                   {"찾기": "레이어:케이*", "이름": "케이블", "단위": "m", "자재단가": 1000, "품": {"통신설비공": 0.02}, "할증": 1.1}]}
    js = d / "단가.json"
    js.write_text(json.dumps(표, ensure_ascii=False), encoding="utf-8")
    return str(dxf), str(js)


def _수량표시험():
    import tempfile
    d = tempfile.mkdtemp()
    f = str(Path(d) / "수량표.json")
    cmd_qty(f, "AP=5", "케이블=17m")
    cmd_estimate(f, _견적시험()[1])
    (Path(d) / "x.png").write_bytes(b"png")
    cmd_takeoff(str(Path(d) / "x.png"))


# ------------------------------------------------------------------ 자체시험
def _표시시험():
    """가짜 도면으로 색·번호 그림과 매핑을 시험한다(실제 가게·도면 이름은 쓰지 않는다)."""
    import ezdxf
    import tempfile
    d = Path(tempfile.mkdtemp())
    doc = ezdxf.new("R2010")
    doc.units = 4
    for 이름 in ("AP", "XREF1$0$변기", "XREF2$0$변기", "ODF"):
        doc.blocks.new(이름).add_circle((0, 0), 100)
    msp = doc.modelspace()
    for x in range(3):
        msp.add_blockref("AP", (x * 1000, 0))
    msp.add_blockref("XREF1$0$변기", (0, 2000))
    msp.add_blockref("XREF2$0$변기", (1000, 2000))
    msp.add_blockref("ODF", (5000, 0))
    ar = msp.add_blockref("AP", (0, 4000))
    ar.dxf.row_count = 2
    ar.dxf.column_count = 3
    ar.dxf.row_spacing = 500
    ar.dxf.column_spacing = 500
    for lay in ("케이블", "CEN"):
        doc.layers.add(lay)
    msp.add_line((0, 0), (6000, 0), dxfattribs={"layer": "케이블"})
    msp.add_line((0, 1000), (6000, 1000), dxfattribs={"layer": "CEN"})
    msp.add_circle((3000, 3000), 400)
    dxf = d / "가짜.dxf"
    doc.saveas(str(dxf))
    svg = d / "x.svg"
    m = d / "m.json"

    def 센다(그림):
        t = Path(그림).read_text(encoding="utf-8")
        표 = {}
        for it in re.findall(r'class="mark" data-item="([^"]+)"', t):
            표[it] = 표.get(it, 0) + 1
        return t, 표

    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_takeoff(str(dxf), "그림", str(svg), "매핑", str(m))
    text = buf.getvalue()
    assert "AP: 9개" in text, "배열·중첩 포함 개수"
    assert "합치려면: map 블록 *$변기 변기" in text, "끝 이름 묶음은 제안만"
    assert "\n  변기: " not in text, "확정 전에는 합치지 않는다"
    t, 표 = 센다(svg)
    assert 표.get("AP") == 9 and 표.get("ODF") == 1, "그림의 번호 수가 표와 같아야 함"
    assert 표.get("XREF1$0$변기") == 1 and 표.get("XREF2$0$변기") == 1
    assert "#c4c4c4" in t, "세지 않은 그림은 회색"
    assert "서로" not in t
    # 매핑 저장 → 합치기·제외
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_map(str(m), "블록", "*$변기", "변기")
        cmd_map(str(m), "선", "CEN", "제외")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_takeoff(str(dxf), "그림", str(svg), "매핑", str(m))
    text = buf.getvalue()
    assert "\n  변기: 2개" in text, "확정한 뒤에만 합침"
    assert "CEN" in text and "제외하기로 한 것" in text and "합치려면" not in text
    t, 표 = 센다(svg)
    assert 표.get("변기") == 2 and "XREF1$0$변기" not in 표, "합친 이름으로 번호"
    assert "케이블" in t
    # estimate에도 같은 결정이 적용되고 그림은 옵션일 때만
    dan = d / "단가.json"
    dan.write_text(json.dumps({"항목": [{"찾기": "블록:변기", "이름": "변기", "단위": "개", "자재단가": 1000}]}, ensure_ascii=False), encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_estimate(str(dxf), str(dan), "매핑", str(m))
    assert "변기  2개" in buf.getvalue(), "estimate도 매핑 적용"
    # 그림 없음 옵션
    s2 = d / "y.svg"
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_takeoff(str(dxf), "그림없음", "그림", str(s2))
    assert not s2.exists()
    # PDF(PyMuPDF가 있을 때만): 가짜 벡터 PDF
    try:
        import pymupdf as fz
    except ImportError:
        try:
            import fitz as fz
        except ImportError:
            fz = None
    if fz is not None:
        pdf = d / "가짜.pdf"
        doc2 = fz.open()
        pg = doc2.new_page(width=600, height=400)
        pg.draw_line((50, 50), (550, 50), color=(0, 0, 0), width=0.5)
        pg.draw_line((50, 100), (550, 100), color=(1, 0, 0), width=2.0)
        for i in range(3):
            pg.insert_text((100 + i * 100, 200), "MM")
        pg.insert_text((100, 300), "TT")
        pg.insert_text((300, 300), "TT")
        doc2.save(str(pdf))
        doc2.close()
        sp = d / "p.svg"
        mp = d / "mp.json"
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_map(str(mp), "굵기", "2.0", "제외")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_takeoff(str(pdf), "축척", "100", "그림", str(sp), "매핑", str(mp))
        tp, 표p = 센다(sp)
        assert 표p.get("MM") == 3 and 표p.get("TT") == 2, "PDF 글자 번호 수"
        assert "굵기0.50" in buf.getvalue() and "굵기2.00" not in buf.getvalue().split("제외하기로")[0], "PDF 굵기 제외"


def _덩어리시험():
    """멀리 떨어진 덩어리·보조선 제안·번호 겹침·기호 견본을 가짜 도면으로 시험한다."""
    import ezdxf
    import tempfile
    import io
    import contextlib
    d = Path(tempfile.mkdtemp())
    doc = ezdxf.new("R2010")
    doc.units = 4
    for 이름 in ("AP", "ODF"):
        b = doc.blocks.new(이름)
        b.add_circle((0, 0), 150)
        b.add_line((-150, 0), (150, 0))
    for lay in ("벽", "CEN", "케이블", "도곽"):
        doc.layers.add(lay)
    msp = doc.modelspace()
    사각 = [(0, 0), (20000, 0), (20000, 14000), (0, 14000), (0, 0)]
    for a, b in zip(사각, 사각[1:]):
        msp.add_line(a, b, dxfattribs={"layer": "도곽"})
    for n in range(120):
        x = 500 + (n % 30) * 600
        y = 500 + (n // 30) * 3000
        msp.add_line((x, y), (x + 400, y), dxfattribs={"layer": "벽"})
        msp.add_line((x, y), (x, y + 900), dxfattribs={"layer": "벽"})
    msp.add_line((0, 7000), (20000, 7000), dxfattribs={"layer": "CEN"})
    msp.add_line((1000, 1000), (19000, 1000), dxfattribs={"layer": "케이블"})
    for x in range(6):
        msp.add_blockref("AP", (2000 + x * 3000, 3000))
    for n in range(8):
        msp.add_blockref("ODF", (10000 + n * 30, 5000))
    # 멀리 떨어진 작은 그림(본 도면과 따로)
    for a, b in zip([(0, 0), (3000, 0), (3000, 3000), (0, 3000), (0, 0)], [(3000, 0), (3000, 3000), (0, 3000), (0, 0), (3000, 0)]):
        msp.add_line((a[0] + 200000, a[1] + 150000), (b[0] + 200000, b[1] + 150000), dxfattribs={"layer": "벽"})
    for p in ((200500, 150500), (202000, 151500)):
        msp.add_blockref("AP", p)
    msp.add_blockref("ODF", (201000, 152500))
    dxf = d / "가짜덩어리.dxf"
    doc.saveas(str(dxf))
    svg = d / "x.svg"
    m = d / "m.json"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_takeoff(str(dxf), "그림", str(svg), "매핑", str(m))
    text = buf.getvalue()
    assert "다른 덩어리 1개, 그 안에 센 것 3개" in text, "멀리 떨어진 덩어리를 따로 알려야 함\n" + text
    assert "map 선 CEN 제외" in text and "map 선 도곽 제외" in text, "보조선 제안\n" + text
    assert "map 선 케이블" not in text and "map 선 벽 " not in text, "케이블·벽은 보조선으로 제안하지 않는다"
    assert not m.exists(), "제안만 하고 저장하지 않는다"
    assert "CEN" in text and "\n  AP: 8개" in text and "\n  ODF: 9개" in text, text
    far = d / "x_덩어리2.svg"
    assert svg.exists() and far.exists(), "덩어리마다 따로 그림"
    t1 = svg.read_text(encoding="utf-8")
    t2 = far.read_text(encoding="utf-8")
    표 = {}
    for t in (t1, t2):
        for it in re.findall(r'class="mark" data-item="([^"]+)"', t):
            표[it] = 표.get(it, 0) + 1
    assert 표 == {"AP": 8, "ODF": 9}, 표
    assert len(re.findall(r'class="mark" data-item', t2)) == 3, "먼 덩어리 그림에는 센 것 3개"
    assert 'class="leader"' in t1, "겹친 번호는 가는 선으로 이어야 함"
    assert 'class="견본"' in t1, "기호 견본"
    assert "보조선 후보" in t1
    # 번호 자리: 한 점에 몰린 10개도 서로 겹치지 않아야 함
    자리 = _번호자리([(100.0, 100.0)] * 10, 8, 1400, 1000)
    for a in range(10):
        for b in range(a + 1, 10):
            assert math.dist(자리[a][:2], 자리[b][:2]) >= 16, "번호가 겹침"
    assert any(x[2] for x in 자리), "옮긴 번호 표시"
    # 이름 규칙
    assert _보조선이름("A-CEN") and _보조선이름("DIM_01") and _보조선이름("Defpoints") and _보조선이름("A-치수")
    assert not _보조선이름("케이블") and not _보조선이름("CENTRAL_AP") and not _보조선이름("벽")
    # 센 것이 하나도 없어도 본 도면 하나로 그려진다
    doc2 = ezdxf.new("R2010")
    doc2.modelspace().add_line((0, 0), (1000, 0))
    x2 = d / "빈.dxf"
    doc2.saveas(str(x2))
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_takeoff(str(x2), "그림", str(d / "y.svg"))


def _pdf글자시험():
    """글자가 윤곽선으로 그려진 PDF: 글자는 길이에서 빼고, 벽·곡선·작은 기호는 그대로 센다(가짜 도면)."""
    def 원(cx, cy, r, n=16):
        pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
        return list(zip(pts, pts[1:] + pts[:1]))
    벽 = [((50, 50), (550, 50)), ((550, 50), (550, 350)), ((550, 350), (50, 350)), ((50, 350), (50, 50))]
    곡선점 = [(100 + 200 * math.cos(math.pi * k / 40), 350 - 200 * math.sin(math.pi * k / 40)) for k in range(41)]
    곡선 = list(zip(곡선점, 곡선점[1:]))
    기호 = [((300, 200), (310, 200)), ((310, 200), (310, 210)), ((310, 210), (300, 210)), ((300, 210), (300, 200))]
    홀로원 = 원(400, 250, 6, 12)
    글자 = []
    for k in range(6):
        글자 += 원(120 + k * 22, 330, 8) + 원(120 + k * 22, 330, 4, 10)
    굵은 = 벽 + 곡선 + 기호 + 홀로원
    조각 = [list(t) for t in 굵은 + 글자]
    나온, 수 = _pdf글자윤곽(조각, 600)
    assert 나온 == set(range(len(굵은), len(조각))), "글자 윤곽만 골라야 함"
    assert 수 >= 6, "글자 덩어리 수"
    try:
        import pymupdf as fz
    except ImportError:
        try:
            import fitz as fz
        except ImportError:
            return
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        결과 = []
        for 이름, 선들 in (("a.pdf", 굵은 + 글자), ("b.pdf", 굵은)):
            doc = fz.open()
            pg = doc.new_page(width=600, height=400)
            for a, b in 선들:
                pg.draw_line(a, b, color=(0, 0, 0), width=1.0)
            f = Path(td) / 이름
            doc.save(str(f))
            doc.close()
            자료 = {}
            _, 길이, 안내, _ = _pdf읽기(f, 100, 1, 자료)
            결과.append((sum(길이.values()), 안내, len(자료.get("회색", []))))
    assert abs(결과[0][0] - 결과[1][0]) < 0.01, "글자를 뺀 길이가 글자 없는 도면과 같아야 함"
    assert "윤곽선으로 그려진 글자" in 결과[0][1] and "윤곽선으로 그려진 글자" not in 결과[1][1], "글자를 뺐다고 알려야 함"
    assert 결과[0][2] == len(글자), "뺀 글자는 회색 그림으로 남아야 함"


def _pdf벽시험():
    """PDF에서 벽 굵기만 고르기와 긴 낱말 표 줄이기(가짜 도면)."""
    try:
        import pymupdf as fz
    except ImportError:
        try:
            import fitz as fz
        except ImportError:
            return
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "w.pdf"
        doc = fz.open()
        pg = doc.new_page(width=1000, height=800)
        for a, b in (((50, 50), (950, 50)), ((950, 50), (950, 750)), ((950, 750), (50, 750)), ((50, 750), (50, 50))):
            pg.draw_line(a, b, color=(0, 0, 0), width=3.0)
        for k in range(8):
            pg.draw_line((100 + k * 100, 100), (100 + k * 100, 700), color=(0, 0, 1), width=0.3)
        for k in range(40):  # 두 번씩 나오는 서로 다른 낱말 40종
            pg.insert_text((60 + (k % 10) * 80, 120 + (k // 10) * 40), "WRD%02d" % k, fontsize=8)
            pg.insert_text((60 + (k % 10) * 80, 420 + (k // 10) * 40), "WRD%02d" % k, fontsize=8)
        for _ in range(3):
            pg.insert_text((60, 600), "52/85", fontsize=8)
            pg.insert_text((200, 600), "-", fontsize=8)
        doc.save(str(f))
        doc.close()
        sv = Path(td) / "w.svg"
        b0 = io.StringIO()
        with contextlib.redirect_stdout(b0):
            cmd_takeoff(str(f), "축척", "100", "그림", str(sv))
        t0 = b0.getvalue()
        assert "벽만 색#000000굵기3.00" in t0, "벽 후보 안내"
        assert "52/85" not in t0 and "  -:" not in t0, "숫자·기호 낱말은 빼야 함"
        assert t0.count("WRD") == _낱말최대 and "중 많이 나온" in t0, "낱말 표는 상한까지만"
        sv1 = Path(td) / "w1.svg"
        b1 = io.StringIO()
        with contextlib.redirect_stdout(b1):
            cmd_takeoff(str(f), "축척", "100", "벽만", "굵기3.00", "그림", str(sv1))
        t1 = b1.getvalue()
        assert "벽만 보기" in t1 and "굵기0.30" in t1.split("제외하기로")[1], "나머지 선은 제외로 표시"
        assert "굵기0.30" not in t1.split("제외하기로")[0].split("레이어별")[1], "벽 굵기만 센다"
        assert "m" in t1 and sv1.exists()
        b2 = io.StringIO()
        with contextlib.redirect_stdout(b2):
            cmd_takeoff(str(f), "축척", "100", "벽만", "굵기9.99", "그림없음")
        assert "맞는 선이 없습니다" in b2.getvalue(), "없는 굵기 안내"


# ───────── 캐드 고수도 하기 싫은 노가다 줄이기 (모두 참고용) ─────────

def _키값(a, 키들):
    """말 목록에서 `키 값…`을 뽑는다. 키들 = {키: 값 개수} → (남은 말, {키: [값…]})"""
    a, 값 = list(a), {}
    for k_, n in 키들.items():
        if k_ in a:
            i = a.index(k_)
            값[k_] = a[i + 1:i + 1 + n]
            a = a[:i] + a[i + 1 + n:]
    return a, 값


def _dxf열기(path, 단위=""):
    """DXF·DWG를 열어 (doc, 도면 1칸=몇 m, 단위말)을 돌려준다."""
    try:
        import ezdxf
    except ImportError:
        raise ValueError("ezdxf가 없어 도면을 못 읽습니다")
    p = Path(path)
    if not p.exists():
        raise ValueError(f"파일이 없습니다: {path}")
    ext, doc = p.suffix.lower(), None
    if ext == ".dwg":
        try:
            from ezdxf.addons import odafc
            _oda경로찾기()
            if not odafc.is_installed():
                raise ImportError
            doc = odafc.readfile(str(p))
        except ImportError:
            raise ValueError("DWG는 변환 프로그램(ODA File Converter 등)이 있어야 읽습니다. 캐드에서 DXF로 저장해 주시거나 변환 프로그램 설치 승인을 받아야 합니다.")
        except Exception as e:
            raise ValueError(f"DWG를 변환하지 못했습니다: {e}")
    elif ext == ".dxf":
        try:
            doc = ezdxf.readfile(str(p))
        except Exception:
            try:
                from ezdxf import recover
                doc, _ = recover.readfile(str(p))
            except Exception as e:
                raise ValueError(f"DXF를 읽지 못했습니다: {e}")
    else:
        raise ValueError("이 명령은 DXF·DWG만 읽습니다(PDF·사진은 takeoff·qty)")
    쓴 = {"mm": 0.001, "cm": 0.01, "m": 1.0, "인치": 0.0254, "피트": 0.3048}
    if 단위:
        if 단위 not in 쓴:
            raise ValueError("단위는 mm·cm·m·인치·피트 중에서 말해 주세요")
        return doc, 쓴[단위], f"{단위}(말씀하신 값)"
    코드 = doc.header.get("$INSUNITS", 0)
    if 코드 in _도면단위:
        이름, 배 = _도면단위[코드]
        return doc, 배, f"{이름}(도면에 적힌 값)"
    return doc, 0.001, "mm(도면에 단위가 없어 가정, 아니면 단위를 말해 주세요)"


def _모든도형(doc):
    """(도형, 있는 곳) — 모형·배치 도면·블록 안을 모두."""
    for lay in doc.layouts:
        for e in lay:
            yield e, ("모형" if lay.name == "Model" else lay.name)
    for b in doc.blocks:
        if b.name.startswith("*"):
            continue
        for e in b:
            yield e, "블록 " + b.name


def _선점(e):
    """선·폴리선·호·스플라인 → 점 목록(도면 단위)"""
    from ezdxf import path as ezpath
    try:
        return [(q.x, q.y) for q in ezpath.make_path(e).flattening(0.01)]
    except Exception:
        return []


def _면적계산(pts):
    s = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _표쓰기(경로, 머리, 줄들):
    import csv
    f = Path(경로)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(머리)
        w.writerows(줄들)
    return str(f)


def _수량표쓰기(경로, 개수, 길이):
    줄 = [("블록(기호)", k_, v, "개") for k_, v in sorted(개수.items(), key=lambda x: -x[1])]
    줄 += [("선 길이", k_, round(v, 2), "m") for k_, v in sorted(길이.items(), key=lambda x: -x[1])]
    return _표쓰기(경로, ("종류", "이름", "수량", "단위"), 줄)


def _산출폴더(이름):
    return _k().ROOT / "projects" / 이름


def cmd_area(file="", *opt):
    """area 도면.dxf [단위] [레이어 이름] [표 파일.csv] — 닫힌 선·원의 넓이를 레이어별로 ㎡·평으로 모은다."""
    if not file:
        return print("쓰는 법: area 도면.dxf [단위] [레이어 이름] [표 파일.csv]   (닫힌 폴리선·원의 넓이. 방·구역을 레이어별로 모읍니다)")
    a, kv = _키값(opt, {"레이어": 1, "표": 1})
    try:
        doc, 배, 말 = _dxf열기(file, a[0] if a else "")
    except ValueError as e:
        return print(e)
    층 = kv.get("레이어", [""])[0] if kv.get("레이어") else ""
    합, 수, 본 = {}, {}, set()
    for e in doc.modelspace():
        t = e.dxftype()
        if 층 and e.dxf.layer != 층:
            continue
        if t == "CIRCLE":
            S = math.pi * e.dxf.radius ** 2 * 배 * 배
            열쇠 = ("C", e.dxf.layer, round(e.dxf.center.x, 3), round(e.dxf.center.y, 3), round(e.dxf.radius, 3))
        elif t in ("LWPOLYLINE", "POLYLINE") and (e.closed if t == "LWPOLYLINE" else e.is_closed):
            pts = _선점(e)
            if len(pts) < 3:
                continue
            S = _면적계산(pts) * 배 * 배
            열쇠 = ("P", e.dxf.layer, round(S, 4), round(pts[0][0], 3), round(pts[0][1], 3))
        else:
            continue
        if 열쇠 in 본:
            continue
        본.add(열쇠)
        합[e.dxf.layer] = 합.get(e.dxf.layer, 0) + S
        수[e.dxf.layer] = 수.get(e.dxf.layer, 0) + 1
    print(f"도면 단위: {말}")
    if not 합:
        return print("닫힌 폴리선·원이 없습니다(선(LINE)으로만 둘러싼 방은 못 셉니다. 캐드에서 닫힌 폴리선으로 바꾸거나 알려 주세요)." + (f" 레이어 '{층}' 확인." if 층 else ""))
    print("레이어별 넓이(닫힌 선·원):")
    줄 = []
    for k_, v in sorted(합.items(), key=lambda x: -x[1]):
        print(f"  {k_}: {수[k_]}개, {v:,.2f}㎡ ({v / 3.3058:,.1f}평)")
        줄.append((k_, 수[k_], round(v, 2), round(v / 3.3058, 1)))
    T = sum(합.values())
    print(f"합계: {sum(수.values())}개, {T:,.2f}㎡ ({T / 3.3058:,.1f}평)")
    if "표" in kv and kv["표"]:
        print("표 파일:", _표쓰기(kv["표"][0], ("레이어", "개수", "넓이㎡", "평"), 줄))
    print("안쪽에 또 닫힌 선(기둥·구멍)이 있으면 겹쳐 더해집니다(빼려면 알려 주세요). 해치·선으로만 그린 방은 안 셉니다. 1평=3.3058㎡. " + REF)


def cmd_lenlist(file="", *opt):
    """lenlist 도면.dxf [단위] [레이어 이름] [표 파일.csv] — 선·폴리선·호의 길이를 하나씩 적은 표와 합계(m)."""
    if not file:
        return print("쓰는 법: lenlist 도면.dxf [단위] [레이어 이름] [표 파일.csv]   (선마다 길이를 적은 목록)")
    a, kv = _키값(opt, {"레이어": 1, "표": 1})
    try:
        doc, 배, 말 = _dxf열기(file, a[0] if a else "")
    except ValueError as e:
        return print(e)
    층 = kv.get("레이어", [""])[0] if kv.get("레이어") else ""
    줄, 본 = [], set()
    for e in doc.modelspace():
        if e.dxftype() not in _길이종류 or (층 and e.dxf.layer != 층):
            continue
        pts = _선점(e)
        if len(pts) < 2:
            continue
        열쇠 = (e.dxftype(), e.dxf.layer, tuple(round(v, 3) for q in (pts[0], pts[-1], pts[len(pts) // 2]) for v in q))
        if 열쇠 in 본:
            continue
        본.add(열쇠)
        L = sum(math.dist(p, q) for p, q in zip(pts, pts[1:])) * 배
        줄.append((e.dxftype(), e.dxf.layer, round(pts[0][0], 2), round(pts[0][1], 2), round(L, 3)))
    print(f"도면 단위: {말}")
    if not 줄:
        return print("길이를 잴 선이 없습니다" + (f"(레이어 '{층}' 확인)" if 층 else ""))
    줄.sort(key=lambda r: -r[4])
    print(f"선 {len(줄)}개 (긴 순, 위 30개만 화면에):")
    for r in 줄[:30]:
        print(f"  {r[4]:,.3f}m  {r[0]}  {r[1]}  시작({r[2]:g}, {r[3]:g})")
    print(f"합계: {sum(r[4] for r in 줄):,.2f}m (겹친 선은 한 번만)")
    if "표" in kv and kv["표"]:
        print("표 파일:", _표쓰기(kv["표"][0], ("종류", "레이어", "시작x", "시작y", "길이m"), 줄))
    print("선 하나하나의 도면상 길이입니다(여유 길이·수직 구간은 빠짐). " + REF)


def cmd_audit(file="", *opt):
    """audit 도면.dxf [단위] [정리본 파일.dxf] — 겹친 선·길이 0 선·쓰지 않는 레이어와 블록·멀리 떨어진 낙서를 찾는다(원본은 그대로)."""
    if not file:
        return print("쓰는 법: audit 도면.dxf [단위] [정리본 파일.dxf]   (도면 청소 점검: 먼저 찾기만 하고, 정리본을 말해야 겹친 선만 지운 사본을 만듭니다)")
    a, kv = _키값(opt, {"정리본": 1})
    try:
        doc, 배, 말 = _dxf열기(file, a[0] if a else "")
    except ValueError as e:
        return print(e)
    msp = doc.modelspace()
    보, 중복, 영, 작은, 점들 = set(), [], [], [], []
    for e in msp:
        t, 층 = e.dxftype(), e.dxf.layer
        L = None
        if t == "LINE":
            s, d = e.dxf.start, e.dxf.end
            L = math.dist((s.x, s.y, s.z), (d.x, d.y, d.z)) * 배
            열쇠 = ("L", 층, tuple(sorted([(round(s.x, 3), round(s.y, 3)), (round(d.x, 3), round(d.y, 3))])))
            점들.append((s.x, s.y))
        elif t == "CIRCLE":
            c = e.dxf.center
            열쇠 = ("C", 층, round(c.x, 3), round(c.y, 3), round(e.dxf.radius, 3))
            점들.append((c.x, c.y))
        elif t == "INSERT":
            q = e.dxf.insert
            열쇠 = ("I", 층, e.dxf.name, round(q.x, 3), round(q.y, 3), round(e.dxf.get("rotation", 0), 2))
            점들.append((q.x, q.y))
        elif t == "TEXT":
            q = e.dxf.insert
            열쇠 = ("T", 층, e.dxf.text, round(q.x, 3), round(q.y, 3))
            점들.append((q.x, q.y))
        else:
            continue
        if L is not None and L < 0.0001:
            영.append(e)
            continue
        if L is not None and L < 0.002:
            작은.append(e)
        if 열쇠 in 보:
            중복.append(e)
        else:
            보.add(열쇠)
    쓴층 = {e.dxf.layer for e, _ in _모든도형(doc) if e.dxf.hasattr("layer")}
    빈층 = sorted(l.dxf.name for l in doc.layers if l.dxf.name not in 쓴층 and l.dxf.name not in ("0", "Defpoints"))
    부름 = {e.dxf.name for e, _ in _모든도형(doc) if e.dxftype() == "INSERT"}
    안쓴블록 = sorted(b.name for b in doc.blocks if not b.name.startswith("*") and b.name not in 부름)
    먼 = []
    if len(점들) >= 8:
        xs, ys = sorted(p[0] for p in 점들), sorted(p[1] for p in 점들)
        mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
        거리 = sorted(math.hypot(p[0] - mx, p[1] - my) for p in 점들)
        r = 거리[int(len(거리) * 0.9)]
        if r > 0:
            먼 = [p for p in 점들 if math.hypot(p[0] - mx, p[1] - my) > 20 * r]
        본점 = [p for p in 점들 if p not in 먼] or 점들
        가로 = (max(p[0] for p in 본점) - min(p[0] for p in 본점)) * 배
        세로 = (max(p[1] for p in 본점) - min(p[1] for p in 본점)) * 배
    else:
        가로 = 세로 = 0
    print(f"도면 단위: {말}")
    print(f"점검 결과(모형 공간 {len(msp)}개 도형):")
    print(f"  같은 자리에 겹친 선·원·블록·글자: {len(중복)}개")
    print(f"  길이 0인 선: {len(영)}개 / 2mm보다 짧은 선: {len(작은)}개")
    print(f"  아무것도 안 그려진 레이어: {len(빈층)}개" + (" → " + ", ".join(빈층[:8]) + (" …" if len(빈층) > 8 else "") if 빈층 else ""))
    print(f"  어디서도 안 불러온 블록: {len(안쓴블록)}개" + (" → " + ", ".join(안쓴블록[:8]) + (" …" if len(안쓴블록) > 8 else "") if 안쓴블록 else ""))
    print(f"  본 도면에서 아주 멀리 떨어진 점(낙서·잘못 둔 물건 후보): {len(먼)}개" + (f", 가장 먼 것은 중심에서 약 {max(math.hypot(p[0] - mx, p[1] - my) for p in 먼) * 배:,.0f}m" if 먼 else ""))
    if 가로 and 세로:
        print(f"  본 도면 크기 약 {가로:,.1f}m × {세로:,.1f}m — 실제 건물·부품 크기와 맞는지 보세요" + (" (단위가 틀렸을 수 있습니다)" if max(가로, 세로) < 0.5 or max(가로, 세로) > 5000 else ""))
    if "정리본" in kv and kv["정리본"]:
        대상 = Path(kv["정리본"][0])
        if 대상.resolve() == Path(file).resolve():
            return print("원본과 같은 이름은 쓰지 않습니다. 다른 이름을 말해 주세요.")
        n = 0
        for e in 중복 + 영:
            try:
                msp.delete_entity(e)
                n += 1
            except Exception:
                pass
        대상.parent.mkdir(parents=True, exist_ok=True)
        doc.saveas(str(대상))
        print(f"정리본: {대상} (겹친 것·길이 0인 선 {n}개만 지웠고, 레이어·블록·멀리 있는 것은 그대로 둠. 원본은 안 고침)")
    elif 중복 or 영:
        print("겹친 선·길이 0 선만 지운 사본을 원하면 `audit 파일 정리본 새이름.dxf`라고 말씀하세요.")
    print("찾아 주기만 하는 점검입니다. 쓰지 않는 레이어·블록과 멀리 있는 것은 지울지 사람이 정합니다. " + REF)


def _글자들(doc):
    """(도형, 글자, 있는 곳) — TEXT·MTEXT·블록 속성(ATTRIB)·속성 정의"""
    for e, 곳 in _모든도형(doc):
        t = e.dxftype()
        if t in ("TEXT", "ATTDEF"):
            yield e, e.dxf.text, 곳
        elif t == "MTEXT":
            yield e, e.text, 곳
        elif t == "INSERT":
            for at in e.attribs:
                yield at, at.dxf.text, 곳


def cmd_textfind(file="", 찾기="", *opt):
    """textfind 도면.dxf 찾을글자 [단위] — 글자·MTEXT·블록 속성에서 찾아 위치와 함께 나열한다."""
    if not file or not 찾기:
        return print("쓰는 법: textfind 도면.dxf 찾을글자   (도면 전체의 글자에서 찾아 레이어·좌표를 나열)")
    try:
        doc, 배, 말 = _dxf열기(file, opt[0] if opt else "")
    except ValueError as e:
        return print(e)
    찾음 = [(e, t, 곳) for e, t, 곳 in _글자들(doc) if 찾기 in (t or "")]
    if not 찾음:
        return print(f"'{찾기}'가 들어간 글자가 없습니다(글자가 선으로 그려진 도면은 못 찾습니다).")
    print(f"'{찾기}'가 들어간 글자 {len(찾음)}개 (위 40개만 화면에):")
    for e, t, 곳 in 찾음[:40]:
        try:
            q = e.dxf.insert
            자리 = f"({q.x:g}, {q.y:g})"
        except Exception:
            자리 = "(위치 모름)"
        print(f"  [{e.dxftype()}] {e.dxf.layer} {자리} {곳}: {(t or '').strip()[:60]}")
    print("블록 안 글자는 그 블록 기준 좌표입니다. " + REF)


def cmd_textfix(file="", 찾기="", 바꾸기=None, *opt):
    """textfix 도면.dxf 찾을글자 새글자 [저장 파일.dxf] — 도면 전체 글자(글자·MTEXT·블록 속성)를 한 번에 바꾼 사본을 만든다(원본은 그대로)."""
    if not file or not 찾기 or 바꾸기 is None:
        return print("쓰는 법: textfix 도면.dxf 찾을글자 새글자 [저장 파일.dxf]   (예: 도면 이름·날짜·개정 글자 일괄 교체, 원본은 안 고침)")
    a, kv = _키값(opt, {"저장": 1})
    try:
        doc, 배, 말 = _dxf열기(file, "")
    except ValueError as e:
        return print(e)
    바뀜, 곳수 = [], 0
    for e, t, 곳 in _글자들(doc):
        if t and 찾기 in t:
            새 = t.replace(찾기, 바꾸기)
            곳수 += t.count(찾기)
            if e.dxftype() == "MTEXT":
                e.text = 새
            else:
                e.dxf.text = 새
            바뀜.append((t, 새))
    if not 바뀜:
        return print(f"'{찾기}'가 들어간 글자가 없어 아무것도 바꾸지 않았습니다(MTEXT 서식 코드 사이에 글자가 끼어 있으면 못 찾을 수 있습니다).")
    기본 = _산출폴더("글자바꾸기") / (Path(file).stem + "_수정.dxf")
    대상 = Path(kv["저장"][0]) if kv.get("저장") else (Path(a[0]) if a and a[0].lower().endswith(".dxf") else 기본)
    if 대상.exists() and 대상.resolve() == Path(file).resolve():
        return print("원본과 같은 이름은 쓰지 않습니다. 다른 이름을 말해 주세요.")
    대상.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(대상))
    print(f"'{찾기}' → '{바꾸기}': 글자 {len(바뀜)}개({곳수}곳)를 바꿨습니다.")
    for 전, 후 in 바뀜[:8]:
        print(f"  {전.strip()[:40]}  →  {후.strip()[:40]}")
    print(f"저장: {대상}  (원본은 그대로. 캐드에서 열어 확인하세요) " + REF)


def cmd_attrib(file="", *opt):
    """attrib 도면.dxf [단위] [표 파일.csv] — 블록 속성(장비명·번호·규격 등)을 엑셀 표로 뽑는다."""
    if not file:
        return print("쓰는 법: attrib 도면.dxf [표 파일.csv]   (블록에 붙은 속성 글자를 한 장 표로)")
    a, kv = _키값(opt, {"표": 1})
    try:
        doc, 배, 말 = _dxf열기(file, a[0] if a else "")
    except ValueError as e:
        return print(e)
    행, 태그 = [], []
    for e in doc.modelspace():
        if e.dxftype() != "INSERT" or not e.attribs:
            continue
        v = {at.dxf.tag: at.dxf.text for at in e.attribs}
        for t in v:
            if t not in 태그:
                태그.append(t)
        q = e.dxf.insert
        행.append((e.dxf.name, e.dxf.layer, round(q.x, 2), round(q.y, 2), v))
    if not 행:
        return print("속성이 붙은 블록이 없습니다.")
    머리 = ["블록", "레이어", "x", "y"] + 태그
    줄 = [[n, l, x, y] + [v.get(t, "") for t in 태그] for n, l, x, y, v in 행]
    기본 = _산출폴더("속성표") / (Path(file).stem + ".csv")
    f = _표쓰기(kv["표"][0] if kv.get("표") else 기본, 머리, 줄)
    print(f"속성 있는 블록 {len(행)}개, 속성 {len(태그)}종({', '.join(태그[:8])}):")
    for r in 줄[:12]:
        print("  " + " | ".join(str(c) for c in r))
    print(f"표 파일: {f}  (엑셀로 열림) " + REF)


def cmd_dimcheck(file="", *opt):
    """dimcheck 도면.dxf [단위] — 치수선의 손으로 고친 글자가 실제 잰 값과 다른 곳을 찾는다."""
    if not file:
        return print("쓰는 법: dimcheck 도면.dxf   (치수 글자를 손으로 바꿔 둔 곳이 실제 길이와 맞는지)")
    try:
        doc, 배, 말 = _dxf열기(file, opt[0] if opt else "")
    except ValueError as e:
        return print(e)
    총 = 0
    덮음, 어긋남, 글자만 = 0, [], 0
    for e in doc.modelspace():
        if e.dxftype() != "DIMENSION":
            continue
        총 += 1
        글 = (e.dxf.get("text", "") or "").strip()
        if 글 in ("", "<>", " "):
            continue
        덮음 += 1
        if (e.dxf.dimtype & 7) in (2, 5):  # 각도
            continue
        m = re.search(r"\d[\d,]*\.?\d*", 글)
        if not m:
            글자만 += 1
            continue
        try:
            적힌 = float(m.group().replace(",", ""))
            잼 = float(e.get_measurement())
        except Exception:
            continue
        차 = abs(적힌 - 잼)
        if 차 > max(0.5, 잼 * 0.005):
            비 = 적힌 / 잼 if 잼 else 0
            단위탓 = any(abs(비 / (10 ** k) - 1) < 0.02 for k in (-3, -2, -1, 1, 2, 3)) if 비 else False
            어긋남.append((글, 잼, e.dxf.layer, 단위탓))
    print(f"도면 단위: {말}")
    print(f"치수선 {총}개, 그중 글자를 손으로 바꿔 둔 것 {덮음}개" + (f"(숫자 없는 글자 {글자만}개)" if 글자만 else ""))
    if not 어긋남:
        print("손으로 바꾼 숫자가 실제 잰 값과 다른 곳은 없습니다." if 덮음 else "손으로 바꾼 치수는 없습니다.")
    else:
        print(f"적힌 숫자와 실제 잰 값이 다른 치수 {len(어긋남)}개:")
        for 글, 잼, 층, 탓 in 어긋남[:30]:
            print(f"  [{층}] 적힘 '{글}' ≠ 실제 {잼:,.2f}" + ("  (10배·100배·1000배 차이: 단위만 다르게 적었을 수 있음)" if 탓 else ""))
    print("각도 치수는 안 봅니다. 일부러 바꾼 치수일 수도 있으니 사람이 확인하세요. " + REF)


def cmd_wallline(file="", *opt):
    """wallline 도면.dxf [단위] [레이어 이름] [두께 최소mm 최대mm] — 두 줄로 그린 벽(평행선 쌍)을 한 줄 중심선 길이로 센다."""
    if not file:
        return print("쓰는 법: wallline 도면.dxf [단위] [레이어 이름] [두께 80 450]   (평행한 두 선을 벽 한 줄로 묶어 중심선 길이를 셈)")
    a, kv = _키값(opt, {"레이어": 1, "두께": 2})
    try:
        doc, 배, 말 = _dxf열기(file, a[0] if a else "")
    except ValueError as e:
        return print(e)
    층 = kv.get("레이어", [""])[0] if kv.get("레이어") else ""
    tmin, tmax = 0.08, 0.45
    if len(kv.get("두께", [])) == 2:
        tmin, tmax = _num(kv["두께"][0]) / 1000, _num(kv["두께"][1]) / 1000
    seg = []
    for e in doc.modelspace():
        t = e.dxftype()
        if 층 and e.dxf.layer != 층:
            continue
        if t == "LINE":
            열 = [((e.dxf.start.x * 배, e.dxf.start.y * 배), (e.dxf.end.x * 배, e.dxf.end.y * 배))]
        elif t in ("LWPOLYLINE", "POLYLINE"):
            pts = [(x * 배, y * 배) for x, y in _선점(e)]
            열 = list(zip(pts, pts[1:]))
        else:
            continue
        for p, q in 열:
            L = math.dist(p, q)
            if L >= 0.3:
                seg.append((L, p, q, e.dxf.layer))
    if not seg:
        return print("길이 0.3m 이상인 직선이 없습니다" + (f"(레이어 '{층}' 확인)" if 층 else ""))
    seg.sort(key=lambda s: -s[0])
    잘림 = len(seg) > 30000
    seg = seg[:30000]
    칸 = {}
    for L, p, q, 레 in seg:
        th = math.atan2(q[1] - p[1], q[0] - p[0]) % math.pi
        칸.setdefault(int(round(th * 1800 / math.pi)) % 1800, []).append((L, p, q, 레))
    쌍, 중심, 두께들, 쌍층, 짝지은 = 0, 0.0, {}, {}, 0.0
    for 키, 목록 in 칸.items():
        th = 키 * math.pi / 1800
        ux, uy = math.cos(th), math.sin(th)
        S = []
        for L, p, q, 레 in 목록:
            off = -uy * p[0] + ux * p[1]
            t1, t2 = sorted((ux * p[0] + uy * p[1], ux * q[0] + uy * q[1]))
            S.append((off, t1, t2, L, 레))
        S.sort()
        쓴 = [False] * len(S)
        for i in range(len(S)):
            if 쓴[i]:
                continue
            for j in range(i + 1, len(S)):
                d = S[j][0] - S[i][0]
                if d > tmax:
                    break
                if 쓴[j] or d < tmin:
                    continue
                ov = min(S[i][2], S[j][2]) - max(S[i][1], S[j][1])
                if ov >= 0.3 and ov >= 0.5 * min(S[i][3], S[j][3]):
                    쓴[i] = 쓴[j] = True
                    쌍 += 1
                    중심 += ov
                    짝지은 += S[i][3] + S[j][3]
                    두께들[round(d * 100) * 10] = 두께들.get(round(d * 100) * 10, 0) + 1
                    쌍층[S[i][4]] = 쌍층.get(S[i][4], 0) + ov
                    break
    전체 = sum(s[0] for s in seg)
    print(f"도면 단위: {말}")
    if not 쌍:
        return print(f"두께 {tmin * 1000:.0f}~{tmax * 1000:.0f}mm로 나란한 두 줄 벽을 못 찾았습니다(벽 두께를 `두께 최소 최대`로 바꾸거나, 한 줄 벽이면 takeoff를 쓰세요).")
    print(f"두 줄 벽 {쌍}쌍 → 중심선 길이 {중심:,.2f}m (두께 {tmin * 1000:.0f}~{tmax * 1000:.0f}mm로 나란하고 겹치는 선만)")
    print("  두께별(mm 근처): " + ", ".join(f"{k_}mm {v}쌍" for k_, v in sorted(두께들.items(), key=lambda x: -x[1])[:6]))
    print("  레이어별 중심선: " + ", ".join(f"{k_} {v:,.1f}m" for k_, v in sorted(쌍층.items(), key=lambda x: -x[1])[:6]))
    print(f"  짝을 못 찾은 직선 길이는 {전체 - 짝지은:,.1f}m (한 줄 벽·가구·치수선 등, 안 셈)")
    if 잘림:
        print("  직선이 너무 많아 긴 것 3만 개만 봤습니다.")
    print("문·창 자리와 기둥, 두께가 다른 벽은 빠지거나 섞일 수 있으니 도면으로 확인하세요. 한 줄 중심선이라 벽 두께는 길이에 안 들어갑니다. " + REF)


def cmd_pdfscale(file="", *opt):
    """pdfscale 도면.pdf — 도면 안에 적힌 축척(1:100 등)과 용지 크기를 찾아 takeoff에 쓸 축척을 제안한다."""
    if not file:
        return print("쓰는 법: pdfscale 도면.pdf   (도면에 적힌 '1:100' 같은 축척과 용지 크기를 찾음)")
    try:
        try:
            import pymupdf as fz
        except ImportError:
            import fitz as fz
    except ImportError:
        return print("PDF를 읽으려면 PyMuPDF가 필요합니다(선택 설치).")
    if not Path(file).exists():
        return print(f"파일이 없습니다: {file}")
    try:
        doc = fz.open(file)
    except Exception as e:
        return print(f"PDF를 열지 못했습니다: {e}")
    용지 = {"A0": (841, 1189), "A1": (594, 841), "A2": (420, 594), "A3": (297, 420), "A4": (210, 297)}
    키워드 = re.compile(r"scale|축척|척도|S\s*=", re.I)
    점 = re.compile(r"1\s*[:：]\s*(\d{1,4})\b")
    빗 = re.compile(r"1\s*/\s*(\d{1,4})\b")
    확실, 그냥 = {}, {}
    print(f"PDF {doc.page_count}쪽:")
    for n in range(min(doc.page_count, 30)):
        pg = doc[n]
        w, h = sorted((pg.rect.width * 0.3528, pg.rect.height * 0.3528))
        종 = next((k_ for k_, (a_, b_) in 용지.items() if abs(w - a_) < 5 and abs(h - b_) < 5), "")
        줄 = []
        for b in pg.get_text("blocks"):
            글 = str(b[4])
            있음 = bool(키워드.search(글))
            찾 = [int(x) for x in 점.findall(글)] + ([int(x) for x in 빗.findall(글)] if 있음 else [])
            for v in 찾:
                (확실 if 있음 else 그냥)[v] = (확실 if 있음 else 그냥).get(v, 0) + 1
                줄.append(("확실" if 있음 else "참고", v))
        종류 = f", 용지 {종}" if 종 else f", 용지 약 {w:.0f}×{h:.0f}mm"
        설명 = ", ".join(f"1:{v}({k_})" for k_, v in sorted(set(줄), key=lambda x: (x[0], x[1]))) if 줄 else "축척 글자 못 찾음"
        print(f"  {n + 1}쪽{종류}: {설명}")
    if 확실:
        대표 = max(확실, key=lambda k_: 확실[k_])
        print(f"제안: 축척 글자와 같이 적힌 1:{대표}이 가장 많습니다 → `takeoff {Path(file).name} 축척 {대표}`")
    elif 그냥:
        대표 = max(그냥, key=lambda k_: 그냥[k_])
        print(f"축척이라는 글자 없이 1:{대표}만 보입니다(시각·비율일 수도 있음). 확실하지 않으니 도면의 치수선 하나를 재어 확인한 뒤 축척을 정하세요.")
    else:
        print("축척 글자를 못 찾았습니다(스캔·윤곽선 글자일 수 있음). 치수선 하나의 길이를 알려 주시면 그 값으로 축척을 계산합니다.")
    print("적힌 축척은 확대·축소 인쇄로 달라질 수 있고 쪽마다 다를 수 있습니다. " + REF)


def cmd_pages(file="", *opt):
    """pages 도면.pdf 축척 100 [벽만 굵기값] [표 파일.csv] — 여러 쪽 PDF를 쪽마다 따로 세어 합계를 낸다."""
    if not file:
        return print("쓰는 법: pages 도면.pdf 축척 100 [벽만 굵기값] [표 파일.csv]   (여러 쪽을 쪽별로 세고 합계)")
    o = _읽기옵션표(opt)
    try:
        try:
            import pymupdf as fz
        except ImportError:
            import fitz as fz
    except ImportError:
        return print("PDF를 읽으려면 PyMuPDF가 필요합니다(선택 설치).")
    if not str(file).lower().endswith(".pdf") or not Path(file).exists():
        return print("PDF 파일을 말해 주세요.")
    if not o["축척"]:
        return print("축척을 꼭 말해 주세요. 예: pages 도면.pdf 축척 100 (모르면 pdfscale 도면.pdf)")
    n쪽 = fz.open(file).page_count
    조각 = [t.strip().lower().replace(" ", "") for t in str(o["벽만"]).split(",") if t.strip()]
    합, 줄, 읽음 = {}, [], 0
    print(f"PDF {n쪽}쪽, 축척 1:{o['축척']:g}" + (f", 벽만 '{o['벽만']}'" if 조각 else ""))
    for n in range(1, min(n쪽, 60) + 1):
        try:
            개, 길, _, _ = _도면읽기(file, "", o["축척"], n, None)
        except ValueError as e:
            print(f"  {n}쪽: 못 읽음 — {str(e)[:50]}")
            continue
        읽음 += 1
        쓸 = {k_: v for k_, v in 길.items() if not 조각 or any(t in k_.lower().replace(" ", "") for t in 조각)}
        쪽합 = sum(쓸.values())
        for k_, v in 쓸.items():
            합[k_] = 합.get(k_, 0) + v
            줄.append((n, k_, round(v, 2)))
        print(f"  {n}쪽: 선 {쪽합:,.1f}m ({len(쓸)}종)")
    if not 읽음:
        return
    print(f"{읽음}쪽 합계 선 길이 {sum(합.values()):,.1f}m")
    for k_, v in sorted(합.items(), key=lambda x: -x[1])[:8]:
        print(f"  {k_}: {v:,.1f}m")
    if o["표"]:
        print("표 파일:", _표쓰기(o["표"], ("쪽", "선 종류", "길이m"), 줄))
    print("쪽마다 축척이 다르면 맞지 않습니다(pdfscale로 확인). 쪽 사이에 같은 도면이 겹쳐 들어 있으면 두 번 셉니다. " + REF)


def cmd_qtydiff(a="", b="", *opt):
    """qtydiff 옛도면 새도면 [단위] [축척 100] [쪽 N] [표 파일.csv] — 두 도면의 블록 개수·선 길이 차이만 표로(어디가 바뀐 그림은 drawdiff)."""
    if not a or not b:
        return print("쓰는 법: qtydiff 옛도면 새도면 [단위] [축척 100]   (수량이 얼마나 늘고 줄었는지. 달라진 자리 그림은 drawdiff)")
    o = _읽기옵션표(opt)
    결과 = []
    for f in (a, b):
        try:
            개, 길, 말, _ = _도면읽기(f, o["단위"], o["축척"], o["쪽"], None)
        except ValueError as e:
            return print(e)
        개, 길, _, _ = _매핑적용(개, 길, _매핑읽기(o["매핑"]))
        결과.append((개, 길))
    (개1, 길1), (개2, 길2) = 결과
    줄, 바뀜 = [], 0
    print(f"옛: {Path(a).name}  →  새: {Path(b).name}")
    for k_ in sorted(set(개1) | set(개2), key=lambda k_: -max(개1.get(k_, 0), 개2.get(k_, 0))):
        x, y = 개1.get(k_, 0), 개2.get(k_, 0)
        줄.append(("블록(개)", k_, x, y, y - x))
        if x != y:
            바뀜 += 1
            print(f"  블록 {k_}: {x:g} → {y:g} ({y - x:+g}개)")
    for k_ in sorted(set(길1) | set(길2), key=lambda k_: -max(길1.get(k_, 0), 길2.get(k_, 0))):
        x, y = 길1.get(k_, 0), 길2.get(k_, 0)
        줄.append(("선 길이(m)", k_, round(x, 2), round(y, 2), round(y - x, 2)))
        if abs(y - x) > max(0.05, x * 0.001):
            바뀜 += 1
            print(f"  선 {k_}: {x:,.2f}m → {y:,.2f}m ({y - x:+,.2f}m{', %+.1f%%' % ((y - x) / x * 100) if x else ''})")
    if not 바뀜:
        print("수량이 같습니다(블록 개수·선 길이 모두).")
    if o["표"]:
        print("표 파일:", _표쓰기(o["표"], ("종류", "이름", "옛", "새", "차이"), 줄))
    print("수량만 비교합니다(옮겨진 것은 안 잡힘). 달라진 자리를 보려면 drawdiff. " + REF)


_기호짐작 = {
    "문": ("door", "문"), "창": ("window", "창"), "계단": ("stair", "계단"),
    "변기·세면": ("toilet", "wc", "변기", "lavatory", "세면"), "기둥": ("column", "기둥"),
    "가구": ("chair", "table", "desk", "의자", "책상", "탁자"), "콘센트·스위치": ("outlet", "콘센트", "switch", "스위치"),
    "조명": ("light", "lamp", "조명", "등기구"), "소방": ("fire", "소화", "sprinkler", "감지기"),
}


def cmd_symbols(file="", *opt):
    """symbols 도면.dxf [단위] — 블록 이름으로 문·창·계단·변기·기둥 같은 기호를 짐작해 개수를 낸다(제안만, 확정은 사람)."""
    if not file:
        return print("쓰는 법: symbols 도면.dxf   (블록 이름으로 문·창 같은 기호를 짐작해 개수를 보여 줌. 맞으면 map으로 저장)")
    try:
        개, 길, 말, _ = _도면읽기(file, opt[0] if opt else "", None, 1, None)
    except ValueError as e:
        return print(e)
    if not 개:
        return print("블록(기호)이 없습니다. 선으로만 그린 기호는 못 셉니다(PDF·사진은 qty).")
    분류, 못 = {}, {}
    for n, v in 개.items():
        소 = n.lower()
        종 = next((k_ for k_, ws in _기호짐작.items() if any(w in 소 for w in ws)), "")
        (분류.setdefault(종, {}) if 종 else 못).__setitem__(n, v)
    for 종, d in 분류.items():
        print(f"{종} 같음: 합계 {sum(d.values())}개 — " + ", ".join(f"{n} {v}" for n, v in sorted(d.items(), key=lambda x: -x[1])[:6]))
    if 못:
        print(f"이름으로 짐작이 안 되는 블록 {len(못)}종: " + ", ".join(f"{n} {v}" for n, v in sorted(못.items(), key=lambda x: -x[1])[:10]))
    print("이름만 보고 한 짐작입니다. 맞는 것은 `map 블록 패턴 품목`으로 저장하세요(예: map 블록 *DOOR* 문). " + REF)


def _노가다시험():
    """면적·길이표·점검·글자 바꾸기·속성표·치수·벽선·PDF 축척·쪽별·수량 비교(가짜 도면)."""
    import contextlib
    import io
    import tempfile
    import ezdxf

    def 돌려(함수, *a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            함수(*a)
        return b.getvalue()

    with tempfile.TemporaryDirectory() as td:
        T = Path(td)
        d = ezdxf.new("R2010")
        d.header["$INSUNITS"] = 6
        d.layers.add("룸")
        d.layers.add("빈층")
        d.layers.add("벽")
        d.blocks.new("안쓰는블록")
        d.blocks.new("DOOR1")
        b = d.blocks.new("TAGBLK")
        b.add_attdef("NAME", (0, 0), "기본")
        m = d.modelspace()
        m.add_lwpolyline([(0, 0), (10, 0), (10, 5), (0, 5)], close=True, dxfattribs={"layer": "룸"})
        m.add_circle((20, 20), 1, dxfattribs={"layer": "기둥"})
        for i in range(30):
            m.add_line((i, 8), (i + 1, 8), dxfattribs={"layer": "벽"})
        m.add_line((0, 8), (1, 8), dxfattribs={"layer": "벽"})  # 겹침
        m.add_line((3, 3), (3, 3), dxfattribs={"layer": "벽"})  # 길이 0
        m.add_line((1e6, 1e6), (1e6 + 1, 1e6), dxfattribs={"layer": "벽"})  # 멀리
        m.add_blockref("DOOR1", (2, 2))
        m.add_blockref("DOOR1", (6, 2))
        m.add_text("개정 A 도면", dxfattribs={"insert": (1, 1), "layer": "룸"})
        r = m.add_blockref("TAGBLK", (4, 4))
        r.add_auto_attribs({"NAME": "펌프-1"})
        dim = m.add_linear_dim(base=(2500, 1000), p1=(0, 0), p2=(5000, 0), text="4500")
        dim.render()
        f = T / "t.dxf"
        d.saveas(str(f))
        t = 돌려(cmd_area, str(f))
        assert "룸: 1개, 50.00㎡ (15.1평)" in t and "기둥: 1개, 3.14㎡" in t, "면적 합계가 다릅니다"
        t = 돌려(cmd_lenlist, str(f), "레이어", "룸", "표", str(T / "l.csv"))
        assert "합계: 30.00m" in t and (T / "l.csv").exists(), "길이표가 다릅니다"
        t = 돌려(cmd_audit, str(f), "정리본", str(T / "c.dxf"))
        assert "겹친 선·원·블록·글자: 1개" in t and "길이 0인 선: 1개" in t, "겹침·길이 0 점검이 다릅니다"
        assert "안쓰는블록" in t and "빈층" in t and "멀리 떨어진 점" in t and "낙서·잘못 둔 물건 후보): 1개" in t, "쓰지 않는 것·먼 점 점검이 다릅니다"
        assert (T / "c.dxf").exists(), "정리본이 안 만들어짐"
        assert "원본과 같은 이름" in 돌려(cmd_audit, str(f), "정리본", str(f)), "원본 덮어쓰기 막기"
        t = 돌려(cmd_textfind, str(f), "개정")
        assert "1개" in t, "글자 찾기"
        t = 돌려(cmd_textfix, str(f), "개정 A", "개정 B", "저장", str(T / "x.dxf"))
        assert "1개" in t and (T / "x.dxf").exists(), "글자 바꾸기"
        assert "개정 B" in 돌려(cmd_textfind, str(T / "x.dxf"), "개정 B"), "바꾼 글자가 저장 안 됨"
        assert "개정 A" in 돌려(cmd_textfind, str(f), "개정 A"), "원본이 바뀌면 안 됨"
        t = 돌려(cmd_textfix, str(f), "없는말", "x")
        assert "아무것도 바꾸지 않았" in t
        t = 돌려(cmd_attrib, str(f), "표", str(T / "a.csv"))
        assert "펌프-1" in t and (T / "a.csv").exists(), "속성표"
        t = 돌려(cmd_dimcheck, str(f))
        assert "4500" in t and "5,000.00" in t, "치수 글자 불일치 찾기"
        t = 돌려(cmd_symbols, str(f))
        assert "문 같음: 합계 2개" in t, "기호 짐작"
        w = ezdxf.new("R2010")
        w.header["$INSUNITS"] = 6
        wm = w.modelspace()
        for y in (0, 0.2):
            wm.add_line((0, y), (10, y), dxfattribs={"layer": "벽"})
        for x in (20, 20.2):
            wm.add_line((x, 0), (x, 5), dxfattribs={"layer": "벽"})
        wm.add_line((0, 30), (3, 30), dxfattribs={"layer": "치수"})
        w.saveas(str(T / "w.dxf"))
        t = 돌려(cmd_wallline, str(T / "w.dxf"))
        assert "2쌍" in t and "15.00m" in t, "두 줄 벽 중심선이 다릅니다"
        d2 = ezdxf.new("R2010")
        d2.header["$INSUNITS"] = 6
        d2.blocks.new("DOOR1")
        m2 = d2.modelspace()
        m2.add_blockref("DOOR1", (0, 0))
        m2.add_line((0, 0), (12, 0), dxfattribs={"layer": "벽"})
        d3 = ezdxf.new("R2010")
        d3.header["$INSUNITS"] = 6
        d3.blocks.new("DOOR1")
        m3 = d3.modelspace()
        for i in range(3):
            m3.add_blockref("DOOR1", (i, 0))
        m3.add_line((0, 0), (10, 0), dxfattribs={"layer": "벽"})
        d2.saveas(str(T / "q1.dxf"))
        d3.saveas(str(T / "q2.dxf"))
        t = 돌려(cmd_qtydiff, str(T / "q1.dxf"), str(T / "q2.dxf"), "표", str(T / "q.csv"))
        assert "블록 DOOR1: 1 → 3 (+2개)" in t and "12.00m → 10.00m" in t and (T / "q.csv").exists(), "수량 비교"
        # 저장해 둔 벽만 기본값 + 표 파일 + 쪽별 합계 + 축척 찾기
        try:
            import pymupdf as fz
        except ImportError:
            try:
                import fitz as fz
            except ImportError:
                return
        pdf = fz.open()
        for n in range(2):
            pg = pdf.new_page(width=842, height=595)
            pg.draw_line((50, 50), (50 + 283.46, 50), color=(0, 0, 0), width=3.0)
            pg.draw_line((50, 100), (50 + 283.46, 100), color=(0, 0, 1), width=0.3)
            pg.insert_text((600, 560), "SCALE 1:100", fontsize=9)
        pdf.save(str(T / "p.pdf"))
        pdf.close()
        t = 돌려(cmd_pdfscale, str(T / "p.pdf"))
        assert "A4" in t and "1:100(확실)" in t and "축척 100" in t, "PDF 축척 찾기"
        t = 돌려(cmd_pages, str(T / "p.pdf"), "축척", "100", "벽만", "굵기3.00", "표", str(T / "pg.csv"))
        assert "2쪽 합계 선 길이 20.0m" in t and (T / "pg.csv").exists(), "쪽별 합계"
        mp = T / "m.json"
        돌려(cmd_map, str(mp), "벽만", "색#000000굵기3.00")
        t = 돌려(cmd_takeoff, str(T / "p.pdf"), "축척", "100", "매핑", str(mp), "그림없음", "표", str(T / "tk.csv"))
        assert "저장해 둔 기본값" in t and "굵기0.30" not in t.split("제외하기로")[0].split("레이어별")[1], "저장한 벽만 기본값"
        assert (T / "tk.csv").exists(), "takeoff 표 파일"
        t = 돌려(cmd_takeoff, str(T / "p.pdf"), "축척", "100", "매핑", str(mp), "그림없음", "벽만", "전체")
        assert "굵기0.30" in t, "벽만 전체로 기본값 끄기"
        mp2 = T / "m2.json"
        돌려(cmd_map, str(mp2), "벽만", "굵기9.99")
        t = 돌려(cmd_takeoff, str(T / "p.pdf"), "축척", "100", "매핑", str(mp2), "그림없음")
        assert "전체 선을 셌습니다" in t, "안 맞는 기본값은 전체로"
        sc = fz.open()
        sc.new_page(width=600, height=800)
        sc.save(str(T / "s.pdf"))
        sc.close()
        t = 돌려(cmd_takeoff, str(T / "s.pdf"), "축척", "100")
        assert "스캔·사진 PDF" in t and "qty" in t, "스캔 PDF 안내"


def 자체시험():
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cmd_fit("10", "H7/g6")
        cmd_stack("50±0.2", "-20±0.1", "-28±0.1")
        cmd_gear("2", "20", "40")
        cmd_unit("3", "인치")
        cmd_pcd("60", "6")
        cmd_grid("100", "60", "4", "3", "10")
        cmd_bend("2", "90", "2", "30", "40")
        cmd_stock("봉", "20", "1000")
        cmd_taper("20", "10", "50")
        cmd_expand("200", "PLA", "40")
        cmd_bolt("M4")
        cmd_inertia("사각", "20", "5")
        cmd_slope("150", "1800")
        cmd_arc("50", "80")
        cmd_spring("1", "10", "8")
        cmd_torque("M6")
        cmd_polyarea("0,0", "10,0", "10,5", "0,5")
        cmd_gentol("50", "m")
        cmd_paper("200", "120", "80")
        cmd_tri("3", "4", "5")
        cmd_circ3("0,0", "10,0", "0,10")
        cmd_snap("12", "1.6", "1.0", "PETG")
        cmd_clearance()
        cmd_beam("한쪽", "100", "20", "3", "5", "PLA")
        cmd_thread("M8")
        cmd_volume("원통", "100", "200")
        cmd_rpm("20", "100")
        cmd_it("25", "7")
        cmd_chamfer("1")
        cmd_rough("선삭")
        cmd_partlist("몸통:1:PLA", "볼트M3:4:강철")
        cmd_cone("80", "50", "100")
        cmd_pulley("40", "80", "1200")
        cmd_shrink("100", "ABS")
        cmd_layers("60", "0.2")
        cmd_bearing("608")
        cmd_key("20")
        cmd_boltlen("12", "M4")
        cmd_stair("2800")
        cmd_resistor("5", "2", "20")
        cmd_battery("2000", "500")
        cmd_plant("100", "0.5")
        cmd_turf("50")
        cmd_soil("30", "300", "토사")
        cmd_paving("20", "300", "300")
        cmd_grade("0.5", "10")
        cmd_fence("30", "2")
        cmd_sprinkler("100", "4")
        cmd_irrigation("100", "5")
        cmd_concrete("20", "150")
        cmd_rebar("5", "4", "200", "D10")
        cmd_tile("10", "300", "600", "3")
        cmd_paint("50", "10", "2")
        cmd_brick("20", "0.5B")
        cmd_lumber("90", "90", "3000")
        cmd_flow("50", "1.5")
        cmd_wire("50", "10", "2.5", "220")
        cmd_amps("2000", "220")
        cmd_roof("6", "4")
        cmd_belt("100", "50", "300")
        cmd_strip("5", "14.4", "12")
        cmd_solar("400", "3.5")
        cmd_filament("1.75", "100m", "PLA")
        cmd_filament("1.75", "1000g", "PLA")
        cmd_flowrate("0.4", "0.2", "150")
        cmd_stepsmm("200", "16", "20", "2")
        cmd_stepsmm("200", "16", "8")
        cmd_ramp("600", "12")
        cmd_baluster("3", "100", "20")
        cmd_stud("4", "450")
        cmd_drywall("20")
        cmd_ohm("12", "2")
        cmd_rc("10000", "100")
        cmd_tapdrill("M6")
        cmd_feed("2","3000","0.03")
        cmd_lever("100","300","100")
        cmd_pressure("50","6")
        cmd_power("2","3000")
        cmd_servo("10","5")
        cmd_angle("3","4")
        cmd_diag("3000","4000")
        cmd_circle("100")
        cmd_divide("1000","7")
        cmd_heatloss("10","1.0","20")
        cmd_lux("3000","10")
        cmd_lights("20","300","800","0.6")
        cmd_heat("10","40","2000")
        cmd_drop("1")
        cmd_lead("8","300")
        cmd_trace("1","1","10")
        cmd_charge("2000","500")
        cmd_awg("18")
        cmd_deck("10","140","5","3600")
        cmd_joist("4","400")
        cmd_rain("100","100")
        cmd_shadow("2","30")
        cmd_wallpaper("20","2.4")
        cmd_flooring("20","2.4")
        cmd_rpar("100","220")
        cmd_rser("100","220")
        cmd_vdiv("12","10000","4700")
        cmd_timer555("1000","10000","1")
        cmd_pwm("50","12")
        cmd_mix("300","2:1")
        cmd_ratio("10","25","40")
        cmd_percent("80","100")
        cmd_avg("50.1","50.3","49.9","50.2")
        cmd_hours("1h30m","45m","2h")
        cmd_polygon("6","20")
        cmd_sector("50","90")
        cmd_ellipse("100","60")
        cmd_hexnut("10")
        cmd_cylwall("50","40","30")
        cmd_fitcount("220","220","50","40","5")
        cmd_nozzle("0.4")
        cmd_walls("0.45","3")
        cmd_walls("0.45","1.2mm")
        cmd_topbottom("0.2","5")
        cmd_overhang("45")
        cmd_dbm("20")
        cmd_dbm("100mw")
        cmd_bitrate("500MB","100Mbps")
        cmd_cctv("16","4","30")
        cmd_poe("6.5","12.95","15.4")
        cmd_wavelen("2.4")
        cmd_temp("200","C")
        cmd_press("6","bar")
        cmd_kwh("1500","3.5")
        cmd_aircon("15")
        cmd_kmh("100","kmh")
        cmd_washer("M6")
        cmd_shear("2000","6","2")
        cmd_bearp("2000","6","4")
        cmd_sf("50","12")
        cmd_weld("6","100")
        cmd_tank("50","100")
        cmd_fill("200","12")
        cmd_pump("30","10","0.5")
        cmd_vent("5","4","2.4","6")
        cmd_buckle("300","10","5","2500")
        cmd_ppi("1920","1080","24")
        cmd_aspect("1920","1080","1280")
        cmd_fov("36","50")
        cmd_throw("3","1.5")
        cmd_throw("w2","1.5")
        cmd_frames("90","30")
        cmd_mortar("20","20")
        cmd_gravel("10","100","1.6")
        cmd_footing("20","0.6","0.4")
        cmd_slab("150")
        cmd_insul("100","0.035")
        cmd_jae("100","100","3600")
        cmd_shelf("1800","5","18")
        cmd_screwn("1200","200")
        cmd_ergo("책상")
        cmd_ladder("4")
        cmd_chain("17","34","400","12.7")
        cmd_wheel("100","200")
        cmd_geartrain("20:60","15:45")
        cmd_crank("25","3000")
        cmd_motorsel("2","1500","1.5")
        cmd_ldo("12","5","0.5")
        cmd_fuse("5")
        cmd_cap("1000","12")
        cmd_ledrow("12","3.2")
        cmd_uart("115200","1000")
        cmd_mass("철","100")
        cmd_centroid("0,0","4,0","4,3","0,3")
        cmd_perim("0,0","4,0","4,3","0,3")
        cmd_tilt("30","0.5")
        cmd_friction("20","0.4")
        cmd_pallet("300","200","150")
        cmd_rope("100","5")
        cmd_helix("100","300","3")
        cmd_note("12")
        cmd_moment("200","500")
        cmd_takeoff(_견적시험()[0], "그림없음")
        cmd_estimate(*_견적시험())
        _수량표시험()
        _표시시험()
        _덩어리시험()
        _pdf글자시험()
        _pdf벽시험()
        _노가다시험()
    text = out.getvalue()
    assert "10.000 ~ 10.015" in text, "fit H7/g6 Ø10 구멍 값이 다릅니다"
    assert "9.986 ~ 9.995" in text, "fit H7/g6 Ø10 축 값이 다릅니다: " + text
    assert "결과 치수(틈): 2.000" in text, "stack 합이 다릅니다"
    assert "중심 거리 60" in text, "gear 중심 거리가 다릅니다"
    assert "76.2mm" in text, "unit 인치가 다릅니다"
    assert "(30.00, 0.00)" in text and "(-30.00, 0.00)" in text, "pcd 좌표가 다릅니다"
    assert "4×3=12개" in text, "grid 개수가 다릅니다"
    assert "굽힘 공제(BD) 3.8" in text, "bend 공제가 다릅니다"
    assert "무게 2466." in text, "stock 봉 무게가 다릅니다"
    assert "Ø4.5" in text, "bolt M4 값이 다릅니다"
    assert "I = 208.3" in text, "inertia 사각이 다릅니다"
    assert "4.76°" in text, "slope가 다릅니다"
    assert "넓이 50," in text, "polyarea가 다릅니다"
    assert "±0.3mm" in text, "gentol이 다릅니다"
    assert "각 36.87°" in text, "tri가 다릅니다"
    assert "처짐 약 10.58mm" in text, "beam 처짐이 다릅니다: " + text
    assert "보통나사 피치 1.25mm" in text, "thread가 다릅니다"
    assert "= 1.571 L" in text, "volume이 다릅니다"
    assert "회전수 약 1592 rpm" in text, "rpm이 다릅니다"
    assert "공차 폭 21µm" in text, "it가 다릅니다"
    assert "빗변 1.41mm" in text, "chamfer가 다릅니다"
    assert "Ra 0.8~6.3" in text, "rough가 다릅니다"
    assert "총 2종, 5개" in text, "partlist가 다릅니다"
    assert "부피 337.7 cm³" in text, "cone이 다릅니다: " + text
    assert "피동 약 600rpm" in text, "pulley가 다릅니다"
    assert "설계 약 100.81mm" in text, "shrink가 다릅니다"
    assert "약 300층" in text, "layers가 다릅니다"
    assert "안지름 8 × 바깥지름 22 × 폭 7" in text, "bearing이 다릅니다"
    assert "평행키 6×6mm" in text, "key가 다릅니다"
    assert "최소 16.6mm" in text and "표준 길이로는 20mm" in text, "boltlen이 다릅니다"
    assert "16단(오름 16개), 챌판 175.0mm, 디딤판 약 280mm" in text, "stair가 다릅니다"
    assert "표준값(E12) 150Ω" in text, "resistor가 다릅니다"
    assert "실사용 약 3.2시간" in text, "battery가 다릅니다"
    assert "정방형 배식 약 400주" in text and "삼각형(지그재그) 배식 약 462주" in text, "plant가 다릅니다"
    assert "약 556장, 로스 10% 더하면 612장" in text, "turf가 다릅니다: " + text
    assert "= 9.00 m³" in text, "soil이 다릅니다"
    assert "약 223장, 로스 5% 더하면 234장" in text, "paving이 다릅니다"
    assert "경사 5.0%" in text, "slope가 다릅니다"
    assert "말뚝 16개" in text, "fence가 다릅니다"
    assert "정방 배치하면 약 7개" in text, "sprinkler가 다릅니다"
    assert "하루 약 500리터" in text, "irrigation이 다릅니다"
    assert "= 3.00 m³" in text and "레미콘(6m³/대) 약 1대" in text, "concrete가 다릅니다"
    assert "총 209m, 약 117.0kg" in text, "rebar가 다릅니다"
    assert "약 55장, 로스 10% 더하면 61장" in text, "tile이 다릅니다"
    assert "약 10.0리터" in text, "paint가 다릅니다"
    assert "약 1500매, 로스 5% 더하면 1575매" in text, "brick이 다릅니다"
    assert "약 7.3재" in text, "lumber가 다릅니다"
    assert "약 176.7 L/분" in text, "flow가 다릅니다"
    assert "전압강하 약 7.0V (3.2%)" in text, "wire가 다릅니다"
    assert "= 약 9.1A" in text, "amps가 다릅니다"
    assert "높이 1.20m" in text, "roof가 다릅니다"
    assert "약 837.7mm" in text, "belt가 다릅니다"
    assert "총 72W, 12V면 6.0A" in text, "strip이 다릅니다"
    assert "하루 약 1050Wh" in text, "solar가 다릅니다"
    assert "100m ≈ 무게 약 298g" in text, "filament가 다릅니다"
    assert "= 12.0 mm³/s" in text, "flowrate가 다릅니다"
    assert "80.00 스텝/mm" in text and "400.00 스텝/mm" in text, "stepsmm이 다릅니다"
    assert "수평 길이 7200mm" in text, "ramp가 다릅니다"
    assert "세로 살 25개" in text, "baluster가 다릅니다"
    assert "스터드 약 10개" in text, "stud가 다릅니다"
    assert "약 13장, 로스 10% 더하면 14장" in text, "drywall이 다릅니다"
    assert "저항 6.00Ω, 전력 24.00W" in text, "ohm이 다릅니다"
    assert "시정수 1초" in text, "rc가 다릅니다"
    assert "중심 (5.000, 5.000), 반지름 7.071" in text, "circ3가 다릅니다"
    assert "ε = 1.5·두께·변위/길이² = 1.67%" in text, "snap이 다릅니다"
    assert "k = 1.239" in text, "spring이 다릅니다: " + text
    assert '탭 밑구멍 약 5mm' in text, 'tapdrill이 다릅니다'
    assert '이송속도 180 mm/분' in text, 'feed이 다릅니다'
    assert '출력 300.0N' in text, 'lever이 다릅니다'
    assert '힘 약 1178N' in text, 'pressure이 다릅니다'
    assert '축 출력 약 628W' in text, 'power이 다릅니다'
    assert '약 2.00kgf (19.6N)' in text, 'servo이 다릅니다'
    assert '각도 36.87°' in text, 'angle이 다릅니다'
    assert '대각선 5000.00' in text, 'diag이 다릅니다'
    assert '둘레 314.16, 넓이 7853.98' in text, 'circle이 다릅니다'
    assert '7등분: 간격 142.857' in text, 'divide이 다릅니다'
    assert '열손실 약 200W' in text, 'heatloss이 다릅니다'
    assert '평균 약 300lx' in text, 'lux이 다릅니다'
    assert '= 12.5 → 13개' in text, 'lights이 다릅니다'
    assert '약 14.0분' in text, 'heat이 다릅니다'
    assert '약 4.43m/s' in text, 'drop이 다릅니다'
    assert '= 2400 mm/분' in text, 'lead이 다릅니다'
    assert '배선 폭 약 0.30mm' in text, 'trace이 다릅니다'
    assert '약 4.8시간' in text, 'charge이 다릅니다'
    assert '지름 약 1.024mm, 단면적 약 0.823mm²' in text, 'awg이 다릅니다'
    assert '약 20장, 로스 5% 더하면 21장' in text, 'deck이 다릅니다'
    assert '장선 약 11개' in text, 'joist이 다릅니다'
    assert '분당 약 166.7L' in text, 'rain이 다릅니다'
    assert '그림자 길이 약 3.46m' in text, 'shadow이 다릅니다'
    assert '약 8롤, 로스 10% 더하면 8롤' in text, 'wallpaper이 다릅니다'
    assert '→ 9박스' in text, 'flooring이 다릅니다'
    assert '병렬 합성 약 68.75Ω' in text, 'rpar이 다릅니다'
    assert '직렬 합성 320.00Ω' in text, 'rser이 다릅니다'
    assert '출력 약 3.837V' in text, 'vdiv이 다릅니다'
    assert '주파수 약 68.6Hz' in text, 'timer555이 다릅니다'
    assert '평균 전압 약 6.00V' in text, 'pwm이 다릅니다'
    assert 'A 200.0, B 100.0' in text, 'mix이 다릅니다'
    assert '= 40 : 100.000' in text, 'ratio이 다릅니다'
    assert '+25.00% (증가)' in text, 'percent이 다릅니다'
    assert '평균 50.1250' in text, 'avg이 다릅니다'
    assert '합계 4시간 15분' in text, 'hours이 다릅니다'
    assert '외접원 지름 40.000' in text, 'polygon이 다릅니다'
    assert '호 길이 78.540' in text, 'sector이 다릅니다'
    assert '넓이 4712.39' in text, 'ellipse이 다릅니다'
    assert '대각(꼭짓점 사이) 약 11.547' in text, 'hexnut이 다릅니다'
    assert '부피 21205.8' in text, 'cylwall이 다릅니다'
    assert '최대 20개' in text, 'fitcount이 다릅니다'
    assert '선폭 흔히 0.40~0.48mm' in text, 'nozzle이 다릅니다'
    assert '두께 약 1.35mm' in text, 'walls이 다릅니다'
    assert '벽 3줄 필요' in text, 'walls2이 다릅니다'
    assert '두께 1.00mm' in text, 'topbottom이 다릅니다'
    assert '대부분 서포트 없이' in text, 'overhang이 다릅니다'
    assert '20dBm = 100mW' in text, 'dbm이 다릅니다'
    assert '100mW = 20.00dBm' in text, 'dbm2이 다릅니다'
    assert '약 40.0초' in text, 'bitrate이 다릅니다'
    assert '≈ 20.74TB' in text, 'cctv이 다릅니다'
    assert '합계 34.85W' in text, 'poe이 다릅니다'
    assert '파장 124.9mm' in text, 'wavelen이 다릅니다'
    assert '200.0℃ = 392.0℉ = 473.1K' in text, 'temp이 다릅니다'
    assert '87.02psi' in text, 'press이 다릅니다'
    assert '= 5.250kWh' in text, 'kwh이 다릅니다'
    assert '냉방 능력 약 6750~9750W' in text, 'aircon이 다릅니다'
    assert '27.778m/s' in text, 'kmh이 다릅니다'
    assert 'M6 평와셔: 안지름 6.4, 바깥지름 12, 두께 1.6' in text, 'washer이 다릅니다'
    assert '전단 응력 약 35.4MPa' in text, 'shear이 다릅니다'
    assert '지압 응력 약 83.3MPa' in text, 'bearp이 다릅니다'
    assert '안전율 50 ÷ 12 = 4.17배' in text, 'sf이 다릅니다'
    assert '목 두께 약 4.24mm' in text, 'weld이 다릅니다'
    assert '약 196.3L' in text, 'tank이 다릅니다'
    assert '약 16.7분' in text, 'fill이 다릅니다'
    assert '수동력 약 49.0W' in text, 'pump이 다릅니다'
    assert '= 288㎥/h' in text, 'vent이 다릅니다'
    assert '임계 좌굴 하중 약 29N' in text, 'buckle이 다릅니다'
    assert '91.8ppi' in text, 'ppi이 다릅니다'
    assert '화면비 16:9' in text, 'aspect이 다릅니다'
    assert '세로 720.0' in text, 'aspect2이 다릅니다'
    assert '화각 약 39.6°' in text, 'fov이 다릅니다'
    assert '화면 폭 약 2.00m' in text, 'throw이 다릅니다'
    assert '투사 거리 약 3.00m' in text, 'throw2이 다릅니다'
    assert '= 2700프레임' in text, 'frames이 다릅니다'
    assert '(40kg 포대 6포)' in text, 'mortar이 다릅니다'
    assert '부피 1.00㎥, 무게 약 1.60톤' in text, 'gravel이 다릅니다'
    assert '콘크리트 4.80㎥ (할증 5% 포함 5.04㎥)' in text, 'footing이 다릅니다'
    assert '자중 약 3.60kN/㎡' in text, 'slab이 다릅니다'
    assert 'R 2.86㎡K/W' in text, 'insul이 다릅니다'
    assert '약 10.8재' in text, 'jae이 다릅니다'
    assert '칸 안 높이 427.5mm' in text, 'shelf이 다릅니다'
    assert '양끝 포함 7개' in text, 'screwn이 다릅니다'
    assert '책상 높이 700~740mm' in text, 'ergo이 다릅니다'
    assert '바닥에서 벽까지 약 1.00m' in text, 'ladder이 다릅니다'
    assert '짝수 90링크' in text, 'chain이 다릅니다'
    assert '3.77km/h' in text, 'wheel이 다릅니다'
    assert '총 감속비 9.00:1' in text, 'geartrain이 다릅니다'
    assert '평균 속도 5.00m/s' in text, 'crank이 다릅니다'
    assert '약 471W' in text, 'motorsel이 다릅니다'
    assert '발열 3.50W' in text, 'ldo이 다릅니다'
    assert '표준 정격 7.5A' in text, 'fuse이 다릅니다'
    assert '저장 에너지 0.072J' in text, 'cap이 다릅니다'
    assert '3개 직렬' in text, 'ledrow이 다릅니다'
    assert '11520바이트/초' in text, 'uart이 다릅니다'
    assert '= 785.0g' in text, 'mass이 다릅니다'
    assert '도심 (2.00, 1.50), 넓이 12.00' in text, 'centroid이 다릅니다'
    assert '둘레 14.00' in text, 'perim이 다릅니다'
    assert '→ 미끄러집니다' in text, 'tilt이 다릅니다'
    assert '마찰력 약 78.5N' in text, 'friction이 다릅니다'
    assert '층당 15개 × 10층 = 150개' in text, 'pallet이 다릅니다'
    assert '파단 하중 약 4903N (약 500kgf)' in text, 'rope이 다릅니다'
    assert '길이 989.1mm' in text, 'helix이 다릅니다'
    assert '880.0Hz' in text, 'note이 다릅니다'
    assert '= 100.0N·m' in text, 'moment이 다릅니다'
    assert 'AP: 5개' in text, 'takeoff 블록(중첩 포함)이 다릅니다'
    assert '케이블: 17.00m' in text, 'takeoff 길이이 다릅니다'
    assert '겹쳐 그린 선 1개는' in text, '겹침 제외이 다릅니다'
    assert '공급가액: 641,897' in text, 'estimate 공급가액이 다릅니다'
    assert '합계: 706,087' in text, 'estimate 합계이 다릅니다'
    assert '블록 ODF 2개' in text, 'estimate 빠진 항목이 다릅니다'
    assert 'AP: 5개' in text, 'qty 수량표이 다릅니다'
    assert '수량표(눈으로 세어' in text, '수량표로 견적이 다릅니다'
    assert '눈으로 보고 세어서' in text, '사진·PDF 안내이 다릅니다'
    print("캐드 계산 명령 시험: 통과")
