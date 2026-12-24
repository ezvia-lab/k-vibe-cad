from build123d import *

# 뚜껑(상자 몸통용): 판 + 아래로 내려가는 테두리. 몸통의 계단 안쪽에 틈 0.3mm로 끼워진다 (mm).
PARAMS = {"가로": 70, "깊이": 50, "벽두께": 2.4, "계단깊이": 3, "틈": 0.3, "판두께": 2.4, "테두리두께": 1.2}
원하는크기 = (70, 50, 5.4)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    plate = Box(p["가로"], p["깊이"], p["판두께"], align=at)
    # 몸통 계단의 안쪽 크기(가로-벽두께)에서 틈만큼 줄인 바깥 크기 / 거기서 테두리 두께만큼 안쪽을 판다
    ow = p["가로"] - p["벽두께"] - 2 * p["틈"]
    od = p["깊이"] - p["벽두께"] - 2 * p["틈"]
    rim = Pos(0, 0, p["판두께"]) * Box(ow, od, p["계단깊이"], align=at) - Pos(0, 0, p["판두께"]) * Box(ow - 2 * p["테두리두께"], od - 2 * p["테두리두께"], p["계단깊이"], align=at)
    return plate + rim
