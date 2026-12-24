from build123d import *

# 파이프 클립: C자 고리 + 벽에 붙이는 판 + 나사 구멍 두 개 (mm). 안지름은 파이프 바깥지름보다 0.3 작게 해 꽉 물린다.
PARAMS = {"파이프지름": 22, "벽두께": 3, "폭": 14, "입구": 17, "판길이": 50, "나사지름": 4.2}
중요 = ["파이프지름"]


def build():
    p = PARAMS
    r = p["파이프지름"] / 2
    ring = extrude(Circle(r + p["벽두께"]) - Circle(r - 0.3), p["폭"])
    # 입구: 위쪽을 잘라 파이프를 눌러 끼운다
    ring -= Pos(0, r, 0) * Box(p["입구"], r * 2, p["폭"] * 3, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    plate = Pos(0, -(r + p["벽두께"]) + p["벽두께"] / 2, p["폭"] / 2) * Box(p["판길이"], p["벽두께"], p["폭"])
    clip = ring + plate
    for x in (-p["판길이"] / 2 + 7, p["판길이"] / 2 - 7):
        clip -= Pos(x, -(r + p["벽두께"]) + p["벽두께"] / 2, p["폭"] / 2) * Rot(90, 0, 0) * Cylinder(p["나사지름"] / 2, p["벽두께"] * 3)
    return clip
