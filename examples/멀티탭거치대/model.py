from build123d import *

# 멀티탭 벽 거치대: ㄴ자 받침 + 앞턱 + 벽 나사 구멍 두 개 (mm). 옆모양을 눕혀 뽑아 받침 없이 된다.
# 멀티탭 높이·너비를 재서 "받침깊이", "앞턱높이"를 맞춘다.
PARAMS = {"폭": 40, "두께": 4, "벽판높이": 70, "받침깊이": 45, "앞턱높이": 18, "나사지름": 4.5}
원하는크기 = (45, 70, 40)
LOAD = {"이름": "멀티탭", "kg": 0.8, "위치": (25, 4, 20)}
힘방향 = "XY"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다
MOUNT = "벽"


def build():
    p = PARAMS
    t, w = p["두께"], p["폭"]
    at = (Align.MIN, Align.MIN, Align.MIN)
    back = Box(t, p["벽판높이"], w, align=at)
    shelf = Box(p["받침깊이"], t, w, align=at)
    lip = Pos(p["받침깊이"] - t, 0, 0) * Box(t, p["앞턱높이"], w, align=at)
    holder = back + shelf + lip
    for y in (p["벽판높이"] - 12, p["벽판높이"] - 40):
        holder -= Pos(0, y, w / 2) * Rot(0, 90, 0) * Cylinder(p["나사지름"] / 2, t * 3)
    return holder
