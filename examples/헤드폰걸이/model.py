from build123d import *

# 책상 모서리에 끼우는 헤드폰걸이: ㄷ자 집게 + 아래로 내려온 걸이 막대 (mm)
# 옆모습을 바닥에 눕혀 압출해서 받침 없이 뽑힌다. 힘이 걸리는 방향이 층을 따라가 튼튼하다.
PARAMS = {"책상두께": 25, "폭": 35, "벽두께": 5, "집게깊이": 60, "걸이길이": 70, "걸이돌출": 45, "끝턱높이": 12}


def build():
    p = PARAMS
    t, w, d = p["벽두께"], p["폭"], p["집게깊이"]
    h = p["책상두께"] + 2 * t            # 집게 전체 높이
    at = (Align.MIN, Align.MIN, Align.MIN)
    # x = 책상 안쪽 방향, y = 위아래(옆모습 평면), z = 폭(압출 방향)
    back = Box(t, h + p["걸이길이"], w, align=at)                 # 바깥쪽 세로 판(아래로 걸이 길이만큼 더 내려감)
    back = Pos(0, -p["걸이길이"], 0) * back
    top = Pos(0, h - t, 0) * Box(d, t, w, align=at)               # 책상 위에 올라가는 팔
    bot = Box(d, t, w, align=at)                                  # 책상 밑으로 들어가는 팔
    peg = Pos(-p["걸이돌출"], -p["걸이길이"], 0) * Box(p["걸이돌출"], t, w, align=at)   # 헤드폰을 거는 막대
    lip = Pos(-p["걸이돌출"], -p["걸이길이"], 0) * Box(t, t + p["끝턱높이"], w, align=at)  # 빠지지 않게 끝턱
    return back + top + bot + peg + lip
