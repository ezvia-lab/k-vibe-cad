from build123d import *

# 약통·소품통(몸통): 둥근 통 + 위쪽 계단. 뚜껑은 examples/약통뚜껑. 나사 뚜껑 아님, 꽉 끼는 방식 (mm).
PARAMS = {"지름": 50, "높이": 45, "벽두께": 2.4, "바닥두께": 2.4, "계단깊이": 3, "틈": 0.3}
원하는크기 = (50, 50, 45)


def build():
    p = PARAMS
    r = p["지름"] / 2
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    body = Cylinder(r, p["높이"], align=at)
    cavity = Pos(0, 0, p["바닥두께"]) * Cylinder(r - p["벽두께"], p["높이"], align=at)
    step = Pos(0, 0, p["높이"] - p["계단깊이"]) * Cylinder(r - p["벽두께"] / 2, p["계단깊이"] + 1, align=at)
    return body - cavity - step
