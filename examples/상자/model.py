from build123d import *

# 뚜껑 끼우는 상자(몸통): 위쪽 안쪽에 계단이 있어 뚜껑 테두리가 들어간다 (mm). 뚜껑은 examples/상자뚜껑.
# 뚜껑과 같은 "가로·깊이·벽두께·틈"을 쓴다. 끼움 틈 0.3mm. 딸깍 걸쇠는 아직 없고 꽉 끼는 방식이다.
PARAMS = {"가로": 70, "깊이": 50, "높이": 30, "벽두께": 2.4, "바닥두께": 2.4, "계단깊이": 3, "틈": 0.3}
원하는크기 = (70, 50, 30)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    box = Box(p["가로"], p["깊이"], p["높이"], align=at)
    cavity = Pos(0, 0, p["바닥두께"]) * Box(p["가로"] - 2 * p["벽두께"], p["깊이"] - 2 * p["벽두께"], p["높이"], align=at)
    # 위 3mm는 벽을 반만 남겨 계단을 만든다 (뚜껑 테두리 자리)
    step = Pos(0, 0, p["높이"] - p["계단깊이"]) * Box(p["가로"] - p["벽두께"], p["깊이"] - p["벽두께"], p["계단깊이"] + 1, align=at)
    return box - cavity - step
