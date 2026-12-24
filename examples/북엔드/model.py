from build123d import *

# 북엔드: ㄴ자 판 + 양옆 삼각 보강살 (mm). 책이 기대는 세운 판이 앞으로 넘어지지 않게 바닥판이 책 밑에 깔린다.
PARAMS = {"폭": 90, "높이": 120, "바닥깊이": 110, "두께": 4, "보강살두께": 4}
LOAD = {"이름": "책", "kg": 1.5, "위치": (60, 0, 50)}
힘방향 = "XZ"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다


def build():
    p = PARAMS
    w, t, h, d = p["폭"], p["두께"], p["높이"], p["바닥깊이"]
    at = (Align.MIN, Align.CENTER, Align.MIN)
    base = Box(d, w, t, align=at)
    wall = Box(t, w, h, align=at)
    tri = Polygon((t, 0), (d * 0.6, 0), (t, h * 0.7), align=None)
    rib = Rot(90, 0, 0) * extrude(tri, p["보강살두께"])
    left = Pos(0, -w / 2 + p["보강살두께"], t) * rib
    right = Pos(0, w / 2, t) * rib
    return base + wall + left + right
