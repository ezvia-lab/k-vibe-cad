from build123d import *
import math

# 교체용 손잡이(노브): 둥근 손잡이 + 옆 홈 + D자 축 구멍 (mm). 축 지름은 실물을 재서 넣는다.
PARAMS = {"지름": 30, "높이": 18, "축지름": 6, "축평면폭": 5.4, "축깊이": 12, "홈개수": 12, "홈지름": 3, "여유": 0.2}


def build():
    p = PARAMS
    r = p["지름"] / 2
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    knob = Cylinder(r, p["높이"], align=at)
    for i in range(p["홈개수"]):
        a = 2 * math.pi * i / p["홈개수"]
        knob -= Pos(r * math.cos(a), r * math.sin(a), 0) * Cylinder(p["홈지름"] / 2, p["높이"], align=at)
    shaft = Cylinder(p["축지름"] / 2 + p["여유"], p["축깊이"], align=at)
    # D자: 한쪽을 평평하게 깎는다(축평면폭 = 평면까지 거리의 두 배가 아니라 축 지름 방향 폭)
    flat_cut = Pos(p["축평면폭"] / 2 + p["여유"] + p["축지름"] / 2, 0, 0) * Box(p["축지름"], p["축지름"] * 2, p["축깊이"], align=at)
    return knob - (shaft - flat_cut)
