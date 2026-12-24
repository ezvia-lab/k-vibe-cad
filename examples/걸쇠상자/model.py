from build123d import *

# 딸깍 상자(몸통): 상자와 같지만 위쪽 안쪽 벽에 작은 오목 자리가 있어, 뚜껑의 볼록이 "딸깍" 걸린다 (mm).
# 뚜껑은 examples/걸쇠상자뚜껑. 두 파일의 가로·깊이·벽두께·틈·볼록높이·볼록폭이 같아야 한다.
# 벽이 얇으면 오목 자리를 파고 남는 벽이 1.2mm 밑이 되어 벽두께를 4.0으로 했다. 끼움 틈 0.3mm는 가정값이라 시험 출력으로 조절한다.
PARAMS = {"가로": 70, "깊이": 50, "높이": 30, "벽두께": 4.0, "바닥두께": 2.4, "계단깊이": 3, "틈": 0.3,
          "볼록높이": 0.5, "볼록폭": 12, "볼록간격": 30}
원하는크기 = (70, 50, 30)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    box = Box(p["가로"], p["깊이"], p["높이"], align=at)
    cavity = Pos(0, 0, p["바닥두께"]) * Box(p["가로"] - 2 * p["벽두께"], p["깊이"] - 2 * p["벽두께"], p["높이"], align=at)
    sw, sd = p["가로"] - p["벽두께"], p["깊이"] - p["벽두께"]
    step = Pos(0, 0, p["높이"] - p["계단깊이"]) * Box(sw, sd, p["계단깊이"] + 1, align=at)
    body = box - cavity - step
    # 계단 안쪽 긴 벽(앞·뒤)에 반지름 1mm 둥근 오목 자리 2개씩 (깊이 = 볼록높이)
    r = 1.0
    z = p["높이"] - p["계단깊이"] / 2
    for sy in (-1, 1):
        for sx in (-1, 1):
            cy = sy * (sd / 2 - p["볼록높이"])
            groove = Pos(sx * p["볼록간격"] / 2, cy, z) * Rot(0, 90, 0) * Cylinder(r, p["볼록폭"])
            body = body - groove
    return body
