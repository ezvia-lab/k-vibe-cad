from build123d import *

# 태블릿 거치대: 바닥판 + 앞 턱 + 뒤로 기운 등받이 + 양옆 보강살 (mm, 도)
PARAMS = {"폭": 150, "바닥깊이": 110, "두께": 5, "등받이높이": 130, "세움각도": 70, "턱높이": 15, "태블릿두께": 10, "보강살두께": 5}


LOAD = {"이름": "태블릿", "kg": 0.5, "위치": (60, 0, 80)}
힘방향 = "XZ"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다


def build():
    p = PARAMS
    w, t = p["폭"], p["두께"]
    at = (Align.MIN, Align.CENTER, Align.MIN)
    base = Box(p["바닥깊이"], w, t, align=at)
    lip = Box(t, w, t + p["턱높이"], align=at)
    back = Pos(t + p["태블릿두께"], 0, t) * Rot(0, 90 - p["세움각도"], 0) * Box(t, w, p["등받이높이"], align=at)
    # 양옆 삼각 보강살: 등받이가 뒤로 밀리지 않게 바닥과 등받이를 이어 준다
    import math
    run = p["등받이높이"] * math.cos(math.radians(p["세움각도"]))
    rib = Polygon((t + p["태블릿두께"], 0), (t + p["태블릿두께"] + run + t, 0), (t + p["태블릿두께"] + run, p["등받이높이"] * math.sin(math.radians(p["세움각도"]))), align=None)
    ribs = Pos(0, 0, 0) * Rot(90, 0, 0) * extrude(rib, p["보강살두께"])
    left = Pos(0, -w / 2 + p["보강살두께"] / 2 + p["보강살두께"], t) * ribs
    right = Pos(0, w / 2 - p["보강살두께"] / 2, t) * ribs
    return base + lip + back + left + right
