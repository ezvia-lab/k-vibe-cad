from build123d import *

# 컵받침(코스터): 둥근 판 + 가장자리 턱 + 바닥 홈 (mm). 물방울이 흘러내리지 않게 턱을 둔다.
PARAMS = {"지름": 95, "두께": 4, "턱너비": 2.4, "턱높이": 2}


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    disc = Cylinder(p["지름"] / 2, p["두께"], align=at)
    rim = Cylinder(p["지름"] / 2, p["턱높이"], align=at) - Cylinder(p["지름"] / 2 - p["턱너비"], p["턱높이"], align=at)
    return disc + Pos(0, 0, p["두께"]) * rim
