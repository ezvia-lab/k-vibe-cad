from build123d import *

# 약통 뚜껑: 판 + 아래로 내려가는 둥근 테두리 (mm). 약통 PARAMS와 같은 값을 쓴다.
PARAMS = {"지름": 50, "벽두께": 2.4, "계단깊이": 3, "틈": 0.3, "판두께": 2.4, "테두리두께": 1.2}
원하는크기 = (50, 50, 5.4)


def build():
    p = PARAMS
    r = p["지름"] / 2
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    plate = Cylinder(r, p["판두께"], align=at)
    outer = r - p["벽두께"] / 2 - p["틈"]
    rim = Pos(0, 0, p["판두께"]) * (Cylinder(outer, p["계단깊이"], align=at) - Cylinder(outer - p["테두리두께"], p["계단깊이"], align=at))
    return plate + rim
