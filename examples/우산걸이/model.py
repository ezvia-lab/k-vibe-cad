from build123d import *

# 현관 우산·가방 걸이: 벽판 + 위로 휜 갈고리 + 나사 구멍 두 개 (mm). 옆모양을 눕혀 뽑는다.
PARAMS = {"폭": 28, "두께": 6, "벽판높이": 80, "팔길이": 55, "끝높이": 28, "나사지름": 4.5}
원하는크기 = (55, 80, 28)
LOAD = {"이름": "우산", "kg": 1.0, "위치": (35, 10, 14)}
힘방향 = "XY"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다
MOUNT = "벽"


def build():
    p = PARAMS
    t, w = p["두께"], p["폭"]
    at = (Align.MIN, Align.MIN, Align.MIN)
    back = Box(t, p["벽판높이"], w, align=at)
    arm = Box(p["팔길이"], t, w, align=at)
    tip = Pos(p["팔길이"] - t, 0, 0) * Box(t, p["끝높이"], w, align=at)
    hook = back + arm + tip
    for y in (p["벽판높이"] - 14, p["벽판높이"] - 44):
        hook -= Pos(0, y, w / 2) * Rot(0, 90, 0) * Cylinder(p["나사지름"] / 2, t * 3)
    return hook
