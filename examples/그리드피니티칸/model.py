from build123d import *

# 그리드피니티 방식 정리칸(42mm 격자, 단순화): 칸마다 모서리를 깎은 받침 + 속 파인 상자 (mm)
# 공식 규격과 완전히 같지는 않다. 판에 끼워 쓰려면 시험 조각을 먼저 뽑아 맞춰 볼 것.
PARAMS = {"가로칸": 2, "세로칸": 1, "높이단": 4, "벽두께": 1.6, "바닥두께": 1.6, "격자": 42, "여유": 0.5, "받침높이": 5, "받침모따기": 2.0}


def build():
    p = PARAMS
    g, gap = p["격자"], p["여유"]
    nx, ny = p["가로칸"], p["세로칸"]
    foot_h = p["받침높이"]
    total_h = 7 * p["높이단"]
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    body = Box(g * nx - gap, g * ny - gap, total_h - foot_h, align=at)
    body = Pos(0, 0, foot_h) * body
    for i in range(nx):
        for j in range(ny):
            x = (i - (nx - 1) / 2) * g
            y = (j - (ny - 1) / 2) * g
            foot = Box(g - gap, g - gap, foot_h, align=at)
            foot = chamfer(foot.edges().filter_by(Axis.Z, reverse=True).filter_by(lambda e: e.center().Z < 0.1), p["받침모따기"])
            body += Pos(x, y, 0) * foot
    pocket = Box(g * nx - gap - 2 * p["벽두께"], g * ny - gap - 2 * p["벽두께"], total_h, align=at)
    return body - Pos(0, 0, foot_h + p["바닥두께"]) * pocket
