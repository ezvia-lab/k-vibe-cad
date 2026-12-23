"""건축·도면 명령: dxf(읽기), 도면.dxf·치수도면.svg 내보내기(build_hook), scale(모형 벽), site(건폐율·용적률).

새 패키지 없이 ezdxf·build123d만 쓴다. kcad는 함수 안에서 늦게 불러온다(순환 방지).
"""
import html
import math
import re
import shutil
import tempfile
import warnings
from collections import Counter
from pathlib import Path

NOTICE = "참고용이며 안전을 보증하지 않습니다."
ARCHITECT = "허가 도면·구조 계산은 건축사·구조기술사 몫입니다."
PLATE = 220  # 출력판 한 변(mm). 흔한 가정용 프린터 출력판 220×220
MIN_WALL = 1.2  # 출력 가능한 최소 벽(mm). 건축지침.md 2절

# 단위 코드($INSUNITS) -> (이름, mm 환산)
UNITS = {1: ("인치", 25.4), 2: ("피트", 304.8), 4: ("mm", 1.0), 5: ("cm", 10.0), 6: ("m", 1000.0)}
# 사용자가 직접 붙이는 단위 말 -> (이름, mm 환산)
UNIT_WORDS = {"mm": ("mm", 1.0), "밀리": ("mm", 1.0), "cm": ("cm", 10.0), "센티": ("cm", 10.0), "m": ("m", 1000.0), "미터": ("m", 1000.0),
              "인치": ("인치", 25.4), "in": ("인치", 25.4), "피트": ("피트", 304.8), "ft": ("피트", 304.8)}

# 용도지역 -> (용적률 최소, 최대, 건폐율 상한). 출처: 건축지침.md 4절
# 용적률 범위 [확인]: 국토계획법 시행령 제85조 / 건폐율 상한 [확인 필요]: 시행령 제84조. 없는 칸은 None.
ZONES = {
    "1종일반주거": (100, 200, 60),
    "2종일반주거": (100, 250, None),
    "3종일반주거": (100, 300, None),
    "일반상업": (200, 1300, 80),
    "중심상업": (None, None, 90),
}
# 주차 칸 치수(m). 출처: 건축지침.md 4절·규격/건축.json "주차칸": 일반형 2.5×5.0 [확인], 직각 주차 차로 폭 6.0 [확인 필요]
SLOT_W, SLOT_L, AISLE = 2.5, 5.0, 6.0


def num(text):
    """'1,000㎡' 같은 글에서 숫자만. 못 읽으면 None."""
    found = re.search(r"-?\d+(?:\.\d+)?", str(text).replace(",", ""))
    return float(found.group()) if found else None


def shoelace(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


# ---------------------------------------------------------------- dxf 읽기
def cmd_dxf(file="", unit="", *_):
    try:
        if not file:
            return print("쓰는 법: dxf 파일이름.dxf [mm|cm|m|인치|피트]")
        if str(file).lower().endswith(".dwg"):
            return print("DWG는 바로 읽지 못합니다. 캐드에서 '다른 이름으로 저장 → DXF'로 저장해 받아 주세요.")
        if not Path(file).is_file():
            return print(f"파일이 없습니다: {file}")
        import ezdxf
        from ezdxf import bbox
        try:
            doc = ezdxf.readfile(str(file))
        except Exception as error:
            return print(f"DXF를 읽지 못했습니다(깨졌거나 DXF가 아닐 수 있음): {type(error).__name__}")
        msp = doc.modelspace()
        code = doc.header.get("$INSUNITS", 0)
        name, to_mm = UNITS.get(code, (None, 1.0))
        count = Counter(e.dxf.layer for e in msp)
        lines = [f"파일: {Path(file).name} (도형 {sum(count.values())}개)"]
        forced = UNIT_WORDS.get(str(unit).strip().lower())
        if unit and not forced:
            return print(f"모르는 단위입니다: {unit}. mm·cm·m·인치·피트 중에서 붙여 주세요.")
        if forced:
            was = name or "없음"
            name, to_mm = forced
            lines.append(f"단위: {name} (직접 지정. 파일에 적힌 단위: {was})")
        else:
            lines.append(f"단위: {name}" if name else "단위: 파일에 적혀 있지 않음 → mm로 가정(확인 필요)")
        try:
            box = bbox.extents(msp)
            if box.has_data:
                s = box.size
                lines.append(f"전체 크기: {s.x * to_mm:.0f} × {s.y * to_mm:.0f} mm ({s.x * to_mm / 1000:.2f} × {s.y * to_mm / 1000:.2f} m)")
                big = max(s.x, s.y) * to_mm
                if big > 1_000_000 or 0 < big < 1:
                    lines.append(f"※ 크기가 이상해 보입니다(가장 긴 변 {big / 1000:,.2f} m). 단위가 틀렸을 수 있으니 'dxf 파일 mm'처럼 단위를 붙여 다시 보세요.")
        except Exception:
            lines.append("전체 크기: 계산하지 못했습니다.")
        shown = sorted(count.items(), key=lambda kv: -kv[1])
        lines.append("레이어별 도형 수: " + ", ".join(f"{k} {v}" for k, v in shown[:8]) + (f" 외 {len(shown) - 8}개 레이어" if len(shown) > 8 else ""))
        areas = []
        for e in msp:
            try:
                kind = e.dxftype()
                if kind == "CIRCLE":
                    areas.append((math.pi * e.dxf.radius ** 2, e.dxf.layer))
                elif kind in ("LWPOLYLINE", "POLYLINE") and e.is_closed:
                    pts = [(p[0], p[1]) for p in e.get_points()] if kind == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                    if len(pts) >= 3:
                        areas.append((shoelace(pts), e.dxf.layer))
            except Exception:
                pass
        if areas:
            top = sorted(areas, reverse=True)[:5]
            lines.append("닫힌 도형 넓이(큰 순): " + ", ".join(f"{a * to_mm ** 2 / 1e6:.2f}㎡({layer})" for a, layer in top))
            lines.append("(호·곡선 변은 직선으로 보고 계산한 어림값)")
        else:
            lines.append("닫힌 도형이 없습니다(선이 끝까지 이어져 닫혀 있어야 넓이를 낼 수 있습니다).")
        print("\n".join(lines))
    except Exception as error:
        print(f"dxf를 처리하지 못했습니다: {type(error).__name__}. 쓰는 법: dxf 파일이름.dxf")


# ---------------------------------------------------------------- build_hook
def holes_of(shape):
    """세로(Z축) 원통 면 중 구멍(안쪽을 향한 면)을 찾아 [(지름, x, y)]. 한 바퀴가 다 있는 것만."""
    groups = {}
    for face in shape.faces():
        if "CYLINDER" not in str(face.geom_type).upper():
            continue
        axis = face.axis_of_rotation
        if axis is None or abs(abs(axis.direction.Z) - 1) > 1e-6:
            continue
        p = face.position_at(0.5, 0.5)
        n = face.normal_at(p)
        if (axis.position.X - p.X) * n.X + (axis.position.Y - p.Y) * n.Y <= 0:
            continue  # 바깥으로 불룩한 면(기둥)
        r, h = face.radius, face.bounding_box().size.Z
        key = (round(axis.position.X, 2), round(axis.position.Y, 2), round(r, 3))
        groups[key] = groups.get(key, 0) + face.area / (r * h) if h > 0 else 0
    return sorted(((2 * r, x, y) for (x, y, r), cover in groups.items() if cover >= 2 * math.pi * 0.98), key=lambda t: (-t[2], t[1]))


def polylines(edges, ox, oy):
    """edge 목록 -> 점 목록들. 직선은 두 점, 곡선은 40칸으로 쪼갠다."""
    out = []
    for edge in edges:
        n = 1 if "LINE" in str(edge.geom_type).upper() else 40
        out.append([(edge.position_at(i / n).X + ox, edge.position_at(i / n).Y + oy) for i in range(n + 1)])
    return out


def view_edges(shape):
    """정면·우측면·윗면의 보이는 선. kcad.drawing()과 같은 방법(project_to_viewport)."""
    box = shape.bounding_box()
    c, size = box.center(), box.size
    far = max(size.X, size.Y, size.Z) * 10
    specs = [("정면", (0, -far, 0), (0, 0, 1), size.X, size.Z), ("우측면", (far, 0, 0), (0, 0, 1), size.Y, size.Z),
             ("윗면", (0, 0, far), (0, 1, 0), size.X, size.Y)]
    result = {}
    for label, eye, up, w, h in specs:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            seen, _ = shape.project_to_viewport((c.X + eye[0], c.Y + eye[1], c.Z + eye[2]), up, (c.X, c.Y, c.Z))
        result[label] = (list(seen), w, h)
    return result


def write_dxf(shape, target):
    import ezdxf
    from ezdxf import units
    views = view_edges(shape)
    gap = 20
    top_w, top_h = views["윗면"][1], views["윗면"][2]
    front_w = views["정면"][1]
    place = {"윗면": (0, 0), "정면": (0, top_h + gap), "우측면": (front_w + gap, top_h + gap)}
    doc = ezdxf.new("R2010")
    doc.units = units.MM
    msp = doc.modelspace()
    for label, (edges, w, h) in views.items():
        doc.layers.add(label)
        ox, oy = place[label][0] + w / 2, place[label][1] + h / 2  # 투영 좌표는 가운데가 (0,0)
        for pts in polylines(edges, ox, oy):
            if len(pts) == 2:
                msp.add_line(pts[0], pts[1], dxfattribs={"layer": label})
            else:
                msp.add_lwpolyline(pts, dxfattribs={"layer": label})
    with tempfile.TemporaryDirectory() as tmp:  # 한글 경로 대비: 영문 임시 폴더에 쓰고 옮긴다
        doc.saveas(str(Path(tmp) / "d.dxf"))
        shutil.move(str(Path(tmp) / "d.dxf"), str(target))


def write_svg(shape, params, holes, target):
    box = shape.bounding_box()
    edges = view_edges(shape)["윗면"][0]
    size = max(box.size.X, box.size.Y)
    s = 420 / size  # 그림 한 변 최대 420
    pad, w, h = 30, box.size.X * s, box.size.Y * s

    def px(x, y):  # 모형 좌표 -> 그림 좌표(y는 뒤집힘)
        return pad + (x - box.min.X) * s, pad + h - (y - box.min.Y) * s
    parts = []
    for pts in polylines(edges, box.center().X, box.center().Y):
        parts.append('<polyline points="' + " ".join("%.1f,%.1f" % px(x, y) for x, y in pts) + '" fill="none" stroke="#17212b" stroke-width="1.2"/>')
    badge = 9
    for i, (d, x, y) in enumerate(holes, 1):
        cx, cy = px(x, y)
        bx, by = cx + d * s / 2 + badge, cy - d * s / 2 - badge  # 구멍 오른쪽 위에 번호표
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#c2410c" stroke-width="0.8"/>'
                     f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(d * s / 2, 1.5):.1f}" fill="none" stroke="#c2410c" stroke-width="1"/>'
                     f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{badge}" fill="#fff" stroke="#c2410c"/>'
                     f'<text x="{bx:.1f}" y="{by + 4:.1f}" text-anchor="middle" font-size="12" fill="#c2410c">{i}</text>')
    tx, ty = pad + max(w, 200) + 40, pad + 4
    rows = [("크기(mm)", f"{box.size.X:.1f} × {box.size.Y:.1f} × {box.size.Z:.1f}")] + [(str(k), str(v)) for k, v in params.items()]
    rows += [(f"구멍 {i}", f"지름 {d:.2f}, 위치 ({x:.1f}, {y:.1f})") for i, (d, x, y) in enumerate(holes, 1)]
    for k, v in rows:
        parts.append(f'<text x="{tx}" y="{ty + 12}" font-size="13" fill="#17212b">{html.escape(k)}: {html.escape(v)}</text>')
        ty += 20
    parts.append(f'<text x="{pad}" y="{pad + h + 24}" font-size="12" fill="#555">윗면 · 단위 mm · 참고용</text>')
    width, height = tx + 340, max(pad + h + 40, ty + 20)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" width="{width:.0f}" height="{height:.0f}" '
           f'font-family="Malgun Gothic, sans-serif"><rect width="100%" height="100%" fill="#fff"/>{"".join(parts)}</svg>')
    target.write_text(svg, encoding="utf-8")


SLOT_COLORS = {"일반형": "#ffffff", "확장형": "#cfe2ff", "경형": "#fff1b8", "장애인 전용": "#7fb2f0"}  # 배치도 칸 색


def write_plan_svg(plan, target):
    """배치도 그림. plan은 도우미.주차배치()·주차설계()가 돌려준 것(실제 mm). 그림 단위는 m."""
    W, H = plan["대지"][0] / 1000, plan["대지"][1] / 1000
    k = max(W, 0.6 * H) / 315  # 글자·선 굵기를 대지 크기에 맞춘다
    pad, head = 12 * k, 26 * k
    stroke = f'stroke="#1a56b0" stroke-width="{max(0.12 * k, 0.03):.3f}"'
    outline, slots = plan.get("윤곽"), plan.get("칸들") or []
    parts = [f'<text x="0" y="{-14 * k:.2f}" font-size="{9 * k:.2f}" font-weight="bold">{html.escape(plan.get("제목", "배치도 (참고용)"))}</text>',
             f'<text x="0" y="{-5 * k:.2f}" font-size="{5 * k:.2f}" fill="#444">{html.escape(plan.get("설명", ""))}</text>']
    if outline:  # 다각형 대지: 둘레 상자는 옅게, 대지는 회색
        parts.append(f'<rect x="0" y="0" width="{W:.3f}" height="{H:.3f}" fill="none" stroke="#bbb" stroke-dasharray="{2 * k:.2f}" stroke-width="{0.2 * k:.3f}"/>'
                     f'<polygon points="{" ".join(f"{x / 1000:.3f},{H - y / 1000:.3f}" for x, y in outline)}" fill="#d9d9d9" stroke="#222" stroke-width="{0.5 * k:.3f}"/>')
    else:
        parts.append(f'<rect x="0" y="0" width="{W:.3f}" height="{H:.3f}" fill="#d9d9d9" stroke="#222" stroke-width="{0.5 * k:.3f}"/>')
    for kind, color in SLOT_COLORS.items():  # 칸 종류마다 path 하나(칸 하나 = M…Z 하나)
        d = "".join("M" + "L".join(f"{x / 1000:.3f} {H - y / 1000:.3f}" for x, y in pts) + "Z" for t, pts in slots if t == kind)
        if d:
            parts.append(f'<path class="칸 {kind}" d="{d}" fill="{color}" {stroke}/>')
    for x, y, w, l, n in plan["묶음"]:
        x, y, w, l = x / 1000, y / 1000, w / 1000, l / 1000
        top = H - y - l  # 그림은 위가 0
        d = "".join(f"M{x + i * w:.3f} {top:.3f}v{l:.3f}" for i in range(n + 1)) + f"M{x:.3f} {top:.3f}h{n * w:.3f}M{x:.3f} {top + l:.3f}h{n * w:.3f}"
        parts.append(f'<rect x="{x:.3f}" y="{top:.3f}" width="{n * w:.3f}" height="{l:.3f}" fill="#fff"/>'
                     f'<path d="{d}" stroke="#1a56b0" stroke-width="{max(0.12 * k, 0.03):.3f}" fill="none"/>')
    bar = max([b for b in (5, 10, 20, 50, 100, 200, 500) if b <= W / 5] or [5])
    by = H + 8 * k
    parts.append(f'<path d="M0 {by:.2f}h{bar}M0 {by - 2 * k:.2f}v{4 * k:.2f}M{bar} {by - 2 * k:.2f}v{4 * k:.2f}" stroke="#222" stroke-width="{0.5 * k:.3f}" fill="none"/>'
                 f'<text x="{bar + 4 * k:.2f}" y="{by + 2 * k:.2f}" font-size="{5 * k:.2f}">{bar}m</text>'
                 f'<text x="0" y="{by + 10 * k:.2f}" font-size="{4.5 * k:.2f}" fill="#444">'
                 + ("회색=차로·빈 땅, 칸 색=종류(아래). 조경·보행로·출입구·기둥·경사로 미반영. 안전·허가를 보증하지 않습니다.</text>" if slots else
                    "회색=차로, 흰 칸=주차칸. 조경·보행로·출입구·장애인 전용 칸 미반영. 안전·허가를 보증하지 않습니다.</text>"))
    extra = 0
    if slots:  # 범례: 색 · 종류 · 대수
        counts = Counter(t for t, _ in slots)
        lx = 0
        for kind, color in SLOT_COLORS.items():
            if counts[kind]:
                parts.append(f'<rect x="{lx:.2f}" y="{by + 14 * k:.2f}" width="{5 * k:.2f}" height="{3.5 * k:.2f}" fill="{color}" {stroke}/>'
                             f'<text x="{lx + 6.5 * k:.2f}" y="{by + 17.3 * k:.2f}" font-size="{4.5 * k:.2f}">{kind} {counts[kind]:,}대</text>')
                lx += (12 + 4.6 * (len(kind) + 1) + 2.6 * len(f"{counts[kind]:,}")) * k  # 한글 1자 ≈ 글자 크기
        extra = 9 * k
    vw, vh = max(W, 215 * k) + 2 * pad, H + head + pad + 16 * k + extra
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad:.2f} {-head:.2f} {vw:.2f} {vh:.2f}" width="1100" '
           f'font-family="Malgun Gothic, sans-serif"><rect x="{-pad:.2f}" y="{-head:.2f}" width="{vw:.2f}" height="{vh:.2f}" fill="#fff"/>{"".join(parts)}</svg>')
    Path(target).write_text(svg, encoding="utf-8")


def write_plan_dxf(plan, target):
    """배치도 캐드 파일. 실제 치수(mm), 레이어는 대지·주차칸."""
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new("R2010")
    doc.units = units.MM
    msp = doc.modelspace()
    doc.layers.add("대지")
    doc.layers.add("주차칸")
    W, H = plan["대지"]
    msp.add_lwpolyline(plan.get("윤곽") or [(0, 0), (W, 0), (W, H), (0, H)], close=True, dxfattribs={"layer": "대지"})
    for kind, pts in plan.get("칸들") or []:  # 칸 종류마다 레이어(주차칸_확장형 …)
        layer = "주차칸_" + kind.replace(" ", "")
        if layer not in doc.layers:
            doc.layers.add(layer)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})
    for x, y, w, l, n in plan["묶음"]:
        msp.add_lwpolyline([(x, y), (x + n * w, y), (x + n * w, y + l), (x, y + l)], close=True, dxfattribs={"layer": "주차칸"})
        for i in range(1, n):
            msp.add_line((x + i * w, y), (x + i * w, y + l), dxfattribs={"layer": "주차칸"})
    with tempfile.TemporaryDirectory() as tmp:  # 한글 경로 대비: 영문 임시 폴더에 쓰고 옮긴다
        doc.saveas(str(Path(tmp) / "d.dxf"))
        shutil.move(str(Path(tmp) / "d.dxf"), str(target))


def plan_notes(out, module, info):
    """model.py에 plan()이 있으면 배치도.svg·배치도.dxf를 만든다."""
    plan = module.get("plan") if isinstance(module, dict) else None
    if not callable(plan):
        return []
    notes = []
    try:
        data = plan()
        write_plan_svg(data, out / "배치도.svg")
        write_plan_dxf(data, out / "배치도.dxf")
        info["배치도"] = {key: data.get(key) for key in ("대수", "줄수", "한줄칸수", "방식", "종류별") if key in data}
        kinds = " · ".join(f"{t} {n:,}" for t, n in (data.get("종류별") or {}).items())
        notes.append(f"배치도: {out / '배치도.svg'} (약 {data.get('대수', 0):,}대{' — ' + kinds if kinds else ''}, 칸까지 보이는 평면 그림 + 배치도.dxf 실제 치수, 참고용)")
    except Exception as error:
        notes.append(f"알림: 배치도를 만들지 못했습니다({type(error).__name__}). build는 계속됩니다.")
    try:  # plan()을 부르다 생긴 도우미 알림을 전하고 비운다(다음 build로 넘어가지 않게)
        import 도우미
        notes += [f"알림: {글}" for 글 in 도우미.알림 if 글 not in info.get("알림", [])]
        도우미.알림.clear()
    except Exception:
        pass
    return notes


def build_hook(out, shape, module, info):
    notes = []
    out = Path(out)
    notes += plan_notes(out, module, info)
    try:
        write_dxf(shape, out / "도면.dxf")
        notes.append(f"도면 DXF: {out / '도면.dxf'} (정면·우측면·윗면 레이어, mm)")
    except Exception as error:
        notes.append(f"알림: 도면.dxf를 만들지 못했습니다({type(error).__name__}). build는 계속됩니다.")
    try:
        holes = holes_of(shape)
        write_svg(shape, module.get("PARAMS", {}) if isinstance(module, dict) else {}, holes, out / "치수도면.svg")
        info["구멍"] = [{"번호": i, "지름_mm": round(d, 2), "x": round(x, 1), "y": round(y, 1)} for i, (d, x, y) in enumerate(holes, 1)]
        notes.append(f"치수 도면: {out / '치수도면.svg'} (구멍 {len(holes)}개 번호·지름·위치 표)")
    except Exception as error:
        notes.append(f"알림: 치수도면.svg를 만들지 못했습니다({type(error).__name__}). build는 계속됩니다.")
    return notes


# ---------------------------------------------------------------- scale
def cmd_scale(ratio="", *real, **_):
    usage = "쓰는 법: scale 축척 실제mm값들  (예: scale 100 200 100 3000 → 1:100 모형)"
    try:
        r = num(str(ratio).replace("1:", "", 1) if str(ratio).startswith("1:") else ratio)
        values = [num(v) for v in real]
        if not r or r <= 0 or not values or None in values:
            return print(usage)
        lines = [NOTICE, f"축척 1:{r:g} 모형 (벽 최소 {MIN_WALL}mm, 건축지침.md 2절)", "실제 → 모형"]
        for v in values:
            m = v / r
            lines.append(f"  {v:g}mm → {m:.1f}mm" if m >= MIN_WALL else f"  {v:g}mm → {m:.1f}mm → {MIN_WALL}mm로 보강(벽이 너무 얇아 모형에서만 두껍게)")
        big = max(values) / r
        lines.append(f"가장 긴 값 {max(values):g}mm → 모형 {big:.1f}mm: " + (f"출력판 {PLATE}×{PLATE}mm에 들어갑니다." if big <= PLATE else f"출력판 {PLATE}×{PLATE}mm보다 큽니다. 나눠 출력하세요."))
        lines.append(ARCHITECT)
        print("\n".join(lines))
    except Exception:
        print(usage)


# ---------------------------------------------------------------- site
def cmd_site(land="", built="", floor="", parking="", zone="", *_):
    usage = "쓰는 법: site 대지㎡ 건축면적㎡ 연면적㎡ [주차면적㎡] [용도지역]  (예: site 330 165 495 \"\" 1종일반주거)"
    try:
        a, b, c = num(land), num(built), num(floor)
        if not a or a <= 0 or b is None or c is None or b < 0 or c < 0:
            return print(usage)
        cover, ratio = b / a * 100, c / a * 100
        lines = [NOTICE, f"건폐율 {cover:.1f}% (건축면적 {b:g} ÷ 대지 {a:g})", f"용적률 {ratio:.1f}% (지상층 연면적 {c:g} ÷ 대지 {a:g}; 지하층·일부 주차장 면적은 법에서 빠짐, 현행 조문 확인)"]
        if str(parking).strip():
            p = num(parking)
            if p is None or p < 0:
                lines.append("주차면적을 읽지 못했습니다(숫자㎡로 적어 주세요).")
            else:
                each = SLOT_W * SLOT_L + SLOT_W * AISLE / 2
                lines.append(f"주차 어림 약 {int(p // each)}대 (가정: 일반형 {SLOT_W}×{SLOT_L}m 칸, 직각 주차 차로 폭 {AISLE}m를 양쪽 칸이 나눠 씀 → 한 칸당 약 {each:g}㎡; 현행 조문 확인)")
                lines.append("실제 필요 대수는 용도·면적별로 주차장법 시행령·조례를 확인하세요(지침에 값 없음).")
        if str(zone).strip():
            key = re.sub(r"\s|지역|제", "", str(zone))
            row = ZONES.get(key)
            if not row:
                lines.append(f"용도지역 '{zone}'은 지침에 없습니다. 지침에 있는 곳: {', '.join(ZONES)} (현행 조문 확인)")
            else:
                lo, hi, cap = row
                lines.append(f"[{key}] " + (f"건폐율 상한 {cap}%(확인 필요) → {'초과' if cover > cap else '범위 안'}" if cap else "건폐율 상한: 지침에 값이 없음, 현행 조문 확인"))
                lines.append("   " + (f"용적률 범위 {lo}~{hi}%(국토계획법 시행령 제85조) → " + ("범위 초과" if ratio > hi else "범위보다 낮음" if ratio < lo else "범위 안") if lo else "용적률 범위: 지침에 값이 없음, 현행 조문 확인"))
                lines.append("   실제 상한은 시·군 조례가 정합니다. 현행 조문 확인.")
        lines.append(ARCHITECT)
        print("\n".join(lines))
    except Exception:
        print(usage)
