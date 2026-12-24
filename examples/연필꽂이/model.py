from build123d import *

# 연필꽂이: 육각 통 + 가운데 칸막이 (mm). 육각은 꼭짓점이 위로 가지 않고 평평한 면이 바닥에 놓인다.
PARAMS = {"지름": 80, "높이": 100, "벽두께": 2.4, "바닥두께": 3, "칸막이두께": 2.4}


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    outer = extrude(RegularPolygon(p["지름"] / 2, 6), p["높이"])
    inner = Pos(0, 0, p["바닥두께"]) * extrude(RegularPolygon(p["지름"] / 2 - p["벽두께"] / 0.866, 6), p["높이"])
    cup = outer - inner
    wall = Pos(0, 0, p["바닥두께"]) * Box(p["칸막이두께"], p["지름"] * 0.866 - 1, p["높이"] - p["바닥두께"] - 20, align=at)
    return cup + wall
