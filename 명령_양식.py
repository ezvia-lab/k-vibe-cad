"""한국식 도면 양식: build 때 도면_KS.svg를 만든다(A4·A3 가로, 윤곽선·중심마크·표제란·척도·제3각법).

수치는 공개 자료(ISO 5457·JIS·KS A ISO 5455 권장 척도) 기준 어림이다. 정식 제출용이면 KS 원문(KS A 0106·KS B 0001)으로 확인한다.
kcad는 함수 안에서 늦게 불러온다(순환 방지).
"""
import datetime
import html
from pathlib import Path

NOTICE = "참고용(자동 작성). 제출용이면 KS 원문 양식으로 확인하세요."
PAPERS = (("A4", 297, 210), ("A3", 420, 297))
MARGIN, FILE_MARGIN = 10, 20  # 윤곽선 여백, 철 여백(왼쪽)
BLOCK_W, BLOCK_H = 130, 38  # 표제란
SCALES = [(50, 1), (20, 1), (10, 1), (5, 1), (2, 1), (1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 50), (1, 100), (1, 200)]  # KS A ISO 5455 권장 척도 (n, d) = n:d
INK, DIM = "#111", "#b3360a"


def _글폭(text, font):
    return sum(font if ord(ch) > 0x2E7F else font * (0.35 if ch in ".,:;()·' " else 0.62) for ch in str(text))


def _수(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def choose(size):
    """(용지, 가로, 세로, 확대, 축소) — 권장 척도 중 들어가는 가장 큰 것. A4를 먼저 보고, A3이 더 큰 척도면 A3."""
    X, Y, Z = size
    best = None
    for name, pw, ph in PAPERS:
        aw = pw - FILE_MARGIN - MARGIN - 2 * 12  # 윤곽선 안쪽, 바깥 치수 여백 12mm씩
        ah = ph - 2 * MARGIN - BLOCK_H - 2 * 12
        for n, d in SCALES:
            s = n / d
            if (X + Y) * s + 28 <= aw and (Z + Y) * s + 28 <= ah:
                if best is None or s > best[0] + 1e-9:
                    best = (s, name, pw, ph, n, d)
                break
    if best is None:
        n, d = SCALES[-1]
        return ("A3", 420, 297, n, d)
    return best[1], best[2], best[3], best[4], best[5]


def _symbol(x, y, k=1.0):
    """제3각법 기호: 왼쪽 사다리꼴(정면), 오른쪽 겹친 두 원(측면)."""
    a, h = 3.0 * k, 4.5 * k
    return (f'<path d="M{x:.2f} {y - a:.2f}L{x + 7 * k:.2f} {y - h:.2f}V{y + h:.2f}L{x:.2f} {y + a:.2f}Z" stroke="{INK}" stroke-width="0.35" fill="none"/>'
            f'<circle cx="{x + 14 * k:.2f}" cy="{y:.2f}" r="{h:.2f}" stroke="{INK}" stroke-width="0.35" fill="none"/>'
            f'<circle cx="{x + 14 * k:.2f}" cy="{y:.2f}" r="{a:.2f}" stroke="{INK}" stroke-width="0.35" fill="none"/>'
            f'<path d="M{x - 2 * k:.2f} {y:.2f}H{x + 20 * k:.2f}" stroke="{INK}" stroke-width="0.2" stroke-dasharray="4 1 1 1"/>')


def sheet(shape, views, title, name, scale_n, scale_d, paper, pw, ph, 재질="PLA(가정)", 정보=None, holes=()):
    정보 = 정보 or {}
    s = scale_n / scale_d
    box = shape.bounding_box().size
    X, Y, Z = box.X, box.Y, box.Z
    left, right, top, bottom = FILE_MARGIN, pw - MARGIN, MARGIN, ph - MARGIN
    parts, texts = [], []
    # 윤곽선(굵은 실선 0.5)과 중심마크
    parts.append(f'<rect x="{left}" y="{top}" width="{right - left}" height="{bottom - top}" stroke="{INK}" stroke-width="0.5" fill="none"/>')
    cx, cy = (left + right) / 2, (top + bottom) / 2
    parts.append(f'<path d="M{cx} {top}v5M{cx} {bottom}v-5M{left} {cy}h5M{right} {cy}h-5" stroke="{INK}" stroke-width="0.5"/>')
    parts.append(f'<rect x="3" y="3" width="{pw - 6}" height="{ph - 6}" stroke="#bbb" stroke-width="0.15" fill="none" stroke-dasharray="2 2"/>')  # 용지 가장자리
    # 그림 자리: 표제란 위쪽 칸
    area_top, area_bottom = top + 12, bottom - BLOCK_H - 12
    area_left, area_right = left + 12, right - 12
    total_w, total_h = (X + Y) * s + 28, (Z + Y) * s + 28
    ox = area_left + ((area_right - area_left) - total_w) / 2 + 14  # 정면 왼쪽 끝(왼쪽 치수 여백 14)
    oy = area_top + ((area_bottom - area_top) - total_h) / 2 + 14
    # 제3각법: 윗면은 정면 위, 우측면은 정면 오른쪽
    fx0, fy0 = ox, oy + Y * s + 14  # 정면 왼쪽 위
    fx1, fy1 = fx0 + X * s, fy0 + Z * s
    tx0, ty0 = fx0, oy  # 윗면
    rx0, ry0 = fx1 + 14, fy0  # 우측면
    pos = {"정면": (fx0 + X * s / 2, fy0 + Z * s / 2), "윗면": (tx0 + X * s / 2, ty0 + Y * s / 2), "우측면": (rx0 + Y * s / 2, ry0 + Z * s / 2)}
    for label, (lines, _, _) in views.items():
        px, py = pos[label]
        for kind, pts in lines:
            line = " ".join(f"{px + x * s:.3f},{py - y * s:.3f}" for x, y in pts)
            if kind == "숨은":
                parts.append(f'<polyline points="{line}" stroke="{INK}" stroke-width="0.25" stroke-dasharray="2 1" fill="none"/>')
            else:
                parts.append(f'<polyline points="{line}" stroke="{INK}" stroke-width="0.5" fill="none"/>')
        texts.append(f'<text x="{px:.2f}" y="{(py - (Y if label == "윗면" else Z) * s / 2 - 3) if label != "윗면" else (ty0 - 3):.2f}" font-size="3.5" text-anchor="middle" fill="{INK}">{label}도</text>')

    def arrow(x, y, dx, dy):
        a = 2.2
        bx, by = x - dx * a, y - dy * a
        return f"M{x:.2f} {y:.2f}L{bx - dy * 0.7:.2f} {by + dx * 0.7:.2f}L{bx + dy * 0.7:.2f} {by - dx * 0.7:.2f}Z"

    def hdim(xa, xb, y, ya, value):  # 가로 치수: 보조선은 ya에서 y 너머로
        sg = 1 if y > ya else -1
        parts.append(f'<path d="M{xa:.2f} {ya + sg * 1:.2f}V{y + sg * 1.5:.2f}M{xb:.2f} {ya + sg * 1:.2f}V{y + sg * 1.5:.2f}M{xa:.2f} {y:.2f}H{xb:.2f}" stroke="{DIM}" stroke-width="0.25" fill="none"/>'
                     f'<path d="{arrow(xa, y, -1, 0)}{arrow(xb, y, 1, 0)}" fill="{DIM}" stroke="none"/>')
        texts.append(f'<text x="{(xa + xb) / 2:.2f}" y="{y - 1:.2f}" font-size="3.5" text-anchor="middle" fill="{DIM}">{_수(value)}</text>')

    def vdim(ya, yb, x, xa, value):  # 세로 치수
        sg = 1 if x > xa else -1
        parts.append(f'<path d="M{xa + sg * 1:.2f} {ya:.2f}H{x + sg * 1.5:.2f}M{xa + sg * 1:.2f} {yb:.2f}H{x + sg * 1.5:.2f}M{x:.2f} {ya:.2f}V{yb:.2f}" stroke="{DIM}" stroke-width="0.25" fill="none"/>'
                     f'<path d="{arrow(x, ya, 0, -1)}{arrow(x, yb, 0, 1)}" fill="{DIM}" stroke="none"/>')
        texts.append(f'<text transform="translate({x - 1:.2f} {(ya + yb) / 2:.2f}) rotate(-90)" font-size="3.5" text-anchor="middle" fill="{DIM}">{_수(value)}</text>')

    hdim(fx0, fx1, fy1 + 8, fy1, X)  # 정면 가로
    vdim(fy0, fy1, fx0 - 8, fx0, Z)  # 정면 높이
    vdim(ty0, ty0 + Y * s, tx0 - 8, tx0, Y)  # 윗면 세로
    hdim(rx0, rx0 + Y * s, ry0 + Z * s + 8, ry0 + Z * s, Y)  # 우측면 가로(안쪽 깊이)
    # 중심선(가는 일점쇄선): 구멍이 둥글게 보이는 그림에만. 번호는 지름 순.
    bb = shape.bounding_box()
    cxm, cym, czm = bb.center().X, bb.center().Y, bb.center().Z
    where = {"윗면": ("윗면", lambda u, v: (u - cxm, v - cym)), "앞면": ("정면", lambda u, v: (u - cxm, v - czm)), "옆면": ("우측면", lambda u, v: (u - cym, v - czm))}
    group = {"윗면": "윗면", "밑면": "윗면", "앞면": "앞면", "뒷면": "앞면", "옆면": "옆면", "오른쪽면": "옆면", "왼쪽면": "옆면"}
    for h in holes:
        view, conv = where[group[h[0]]]
        dx, dy = conv(h[2], h[3])
        px, py = pos[view]
        mx, my, rr = px + dx * s, py - dy * s, h[1] / 2 * s + 2.5
        parts.append(f'<path d="M{mx - rr:.2f} {my:.2f}H{mx + rr:.2f}M{mx:.2f} {my - rr:.2f}V{my + rr:.2f}" stroke="{INK}" stroke-width="0.18" stroke-dasharray="5 1 1 1" fill="none"/>')
    # 표제란(오른쪽 아래): 도명 / 도번·척도·투영법 / 작성일·단위·재질
    bx0, by0 = right - BLOCK_W, bottom - BLOCK_H
    rows = [(by0, 14), (by0 + 14, 12), (by0 + 26, 12)]
    parts.append(f'<rect x="{bx0}" y="{by0}" width="{BLOCK_W}" height="{BLOCK_H}" stroke="{INK}" stroke-width="0.5" fill="#fff"/>')
    parts.append(f'<path d="M{bx0} {by0 + 14}H{right}M{bx0} {by0 + 26}H{right}M{bx0 + 50} {by0 + 14}V{bottom}M{bx0 + 90} {by0 + 14}V{bottom}" stroke="{INK}" stroke-width="0.25"/>')

    def cell(x, y, label, value, size=3.6):
        texts.append(f'<text x="{x + 1.5}" y="{y + 3.2}" font-size="2.4" fill="#555">{html.escape(label)}</text>')
        texts.append(f'<text x="{x + 1.5}" y="{y + 9.2 if y == by0 else y + 8.8}" font-size="{size}" fill="{INK}">{html.escape(str(value))}</text>')

    cell(bx0, by0, "도명(품명)", title, 5)
    cell(bx0, by0 + 14, "도번", 정보.get("도번", name))
    cell(bx0 + 50, by0 + 14, "척도", f"{scale_n}:{scale_d}", 4.5)
    texts.append(f'<text x="{bx0 + 91.5}" y="{by0 + 17.2}" font-size="2.4" fill="#555">투영법</text>')
    parts.append(_symbol(bx0 + 95, by0 + 22, 0.9))
    texts.append(f'<text x="{bx0 + 121}" y="{by0 + 23.5}" font-size="3" fill="{INK}">3각</text>')
    cell(bx0, by0 + 26, "작성일 / 작성자", datetime.date.today().isoformat() + ("  " + str(정보["작성자"]) if 정보.get("작성자") else ""), 3.2)
    cell(bx0 + 50, by0 + 26, "단위", "mm")
    cell(bx0 + 90, by0 + 26, "재질", 재질, 3.2)
    # 주서(참고 사항) — 왼쪽 아래
    lines = [f"주서  1. 별도 지시 없는 치수 공차: {정보.get('공차', '±0.2 (3D 출력 가정)')}",
             "      2. 모서리 둥글림·모따기는 모형 따름  3. 단위 mm"]
    groups = {}
    for h in holes:
        key = (round(h[1], 1), bool(getattr(h, "관통", True)), round(h[4], 1))
        groups[key] = groups.get(key, 0) + 1
    if groups:
        text = ", ".join(f"{n}-Ø{_수(d)} " + ("관통" if th else f"깊이 {_수(dp)}") for (d, th, dp), n in groups.items())
        lines.append(f"      4. 구멍: {text}")
    extra = 정보.get("주서")
    if isinstance(extra, (list, tuple)):
        for k, t in enumerate(extra, start=len(lines) + 2):
            lines.append(f"      {k}. {t}")
    lines = lines[:7]
    거칠기 = 정보.get("거칠기")
    if 거칠기:  # 윤곽선 오른쪽 위: "나머지 면" 표면 거칠기 기호(√)
        sx, sy = right - 48, top + 9
        texts.append(f'<text x="{sx - 14}" y="{sy - 0.5}" font-size="3" fill="{INK}">나머지</text>')
        parts.append(f'<path d="M{sx} {sy - 3}l1.8 3l3.6 -7.5h14" stroke="{INK}" stroke-width="0.35" fill="none"/>')
        texts.append(f'<text x="{sx + 8}" y="{sy - 8.6}" font-size="3" fill="{INK}">{html.escape(str(거칠기))}</text>')
    for i, t in enumerate(lines):
        texts.append(f'<text x="{left + 3}" y="{by0 + 4 + i * 4.6:.2f}" font-size="3" fill="{INK}">{html.escape(t)}</text>')
    # 개정란(표제란 바로 위)
    rv0 = by0 - 10
    parts.append(f'<rect x="{bx0}" y="{rv0}" width="{BLOCK_W}" height="10" stroke="{INK}" stroke-width="0.25" fill="#fff"/>'
                 f'<path d="M{bx0} {rv0 + 5}H{right}M{bx0 + 12} {rv0}V{by0}M{bx0 + 100} {rv0}V{by0}" stroke="{INK}" stroke-width="0.25"/>')
    for x, t in ((bx0 + 2, "기호"), (bx0 + 14, "개정 내용"), (bx0 + 102, "날짜")):
        texts.append(f'<text x="{x}" y="{rv0 + 3.6}" font-size="2.6" fill="#555">{t}</text>')
    texts.append(f'<text x="{bx0 + 4}" y="{rv0 + 8.6}" font-size="3" fill="{INK}">A</text><text x="{bx0 + 14}" y="{rv0 + 8.6}" font-size="3" fill="{INK}">{html.escape(str(정보.get("개정", "최초 작성")))}</text>'
                 f'<text x="{bx0 + 102}" y="{rv0 + 8.6}" font-size="3" fill="{INK}">{datetime.date.today().isoformat()}</text>')
    note = f"{NOTICE} · 전체 {_수(X)}×{_수(Y)}×{_수(Z)} mm · {paper}"
    texts.append(f'<text x="{left + 2}" y="{bottom - 2}" font-size="2.6" fill="#555">{html.escape(note)}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {pw} {ph}" width="{pw}mm" height="{ph}mm">'
            f'<g font-family="Malgun Gothic, sans-serif"><rect width="{pw}" height="{ph}" fill="#fff"/>{"".join(parts)}<g stroke="none">{"".join(texts)}</g></g></svg>')


def _info(module):
    raw = module.get("도면정보", {}) if isinstance(module, dict) else {}
    return raw if isinstance(raw, dict) else {}


def build_hook(out, shape, module, info):
    import kcad
    out = Path(out)
    size = shape.bounding_box().size
    paper, pw, ph, n, d = choose((size.X, size.Y, size.Z))
    정보 = _info(module)
    if 정보.get("용지") in {p[0] for p in PAPERS}:
        paper, pw, ph = next(p for p in PAPERS if p[0] == 정보["용지"])
    if isinstance(정보.get("척도"), str) and ":" in 정보["척도"]:
        try:
            a, b = (int(v) for v in 정보["척도"].split(":"))
            n, d = a, b
        except ValueError:
            pass
    title = str(정보.get("도명") or module.get("품명") or out.parents[1].name)
    name = out.parents[1].name + "-" + out.name
    try:
        from 명령_건축 import holes_of
        holes = holes_of(shape)
    except Exception:
        holes = []
    svg = sheet(shape, kcad.views_of(shape), title, name, n, d, paper, pw, ph, str(정보.get("재질", module.get("재질", "PLA(가정)"))), 정보, holes)
    (out / "도면_KS.svg").write_text(svg, encoding="utf-8")
    info["KS도면"] = {"용지": paper, "척도": f"{n}:{d}", "투영법": "제3각법", "구멍": len(holes)}
    return [f"한국식 도면: {out / '도면_KS.svg'} ({paper} 가로, 척도 {n}:{d}, 제3각법, 윤곽선·중심마크·표제란·개정란·주서"
            + (f", 구멍 {len(holes)}개 중심선" if holes else "") + ". 참고용)"]
