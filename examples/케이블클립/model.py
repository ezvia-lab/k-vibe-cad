from build123d import *

# 케이블 클립: 양면테이프로 붙이는 평평한 밑판 + 선을 끼우는 C자 고리 (mm)
PARAMS = {"선굵기": 6, "입구": 4.5, "벽두께": 2.4, "폭": 12, "밑판가로": 22, "밑판두께": 2}


def build():
    p = PARAMS
    r = p["선굵기"] / 2 + 0.3  # 선이 헐겁지 않게 들어갈 틈
    outer = r + p["벽두께"]
    z = p["밑판두께"] + outer - p["벽두께"] / 2  # 고리가 밑판에 파묻혀 붙음
    base = Box(p["밑판가로"], p["폭"], p["밑판두께"], align=(Align.CENTER, Align.CENTER, Align.MIN))
    ring = Pos(0, 0, z) * Rot(90, 0, 0) * (Cylinder(outer, p["폭"]) - Cylinder(r, p["폭"] * 2))
    ring -= Pos(0, 0, z + outer) * Box(p["입구"], p["폭"] * 2, outer * 2)  # 위쪽 입구
    return base + ring
