from build123d import *

# 딸깍 상자 뚜껑: 판 + 테두리 + 테두리 바깥 긴 쪽에 작은 볼록 2개씩. 몸통(examples/걸쇠상자)의 오목 자리에 딸깍 걸린다 (mm).
PARAMS = {"가로": 70, "깊이": 50, "벽두께": 4.0, "계단깊이": 3, "틈": 0.3, "판두께": 2.4, "테두리두께": 1.2,
          "볼록높이": 0.5, "볼록폭": 12, "볼록간격": 30}
원하는크기 = (70, 50, 5.4)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    plate = Box(p["가로"], p["깊이"], p["판두께"], align=at)
    ow = p["가로"] - p["벽두께"] - 2 * p["틈"]
    od = p["깊이"] - p["벽두께"] - 2 * p["틈"]
    rim = Pos(0, 0, p["판두께"]) * Box(ow, od, p["계단깊이"], align=at) - Pos(0, 0, p["판두께"]) * Box(ow - 2 * p["테두리두께"], od - 2 * p["테두리두께"], p["계단깊이"], align=at)
    lid = plate + rim
    r = 1.0
    z = p["판두께"] + p["계단깊이"] / 2
    for sy in (-1, 1):
        for sx in (-1, 1):
            cy = sy * (od / 2 - (r - p["볼록높이"]))
            bump = Pos(sx * p["볼록간격"] / 2, cy, z) * Rot(0, 90, 0) * Cylinder(r, p["볼록폭"])
            lid = lid + bump
    return lid
