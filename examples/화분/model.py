from build123d import *

# 화분: 위가 넓은 원뿔 통 + 바닥 배수 구멍 (mm). 바깥으로 벌어진 각도가 작아 받침 없이 뽑힌다.
PARAMS = {"아래지름": 70, "위지름": 90, "높이": 90, "벽두께": 2.4, "바닥두께": 3, "배수구멍지름": 6, "배수구멍수": 5}


def build():
    p = PARAMS
    r0, r1, h, t = p["아래지름"] / 2, p["위지름"] / 2, p["높이"], p["벽두께"]
    outer = Cone(r0, r1, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    # 안쪽 통: 벽두께가 옆면에서 일정하도록 반지름을 같은 비율로 줄인다
    inner = Pos(0, 0, p["바닥두께"]) * Cone(r0 - t, r1 - t, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    pot = outer - inner
    pot -= Pos(0, 0, -1) * Cylinder(p["배수구멍지름"] / 2, p["바닥두께"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    n = p["배수구멍수"] - 1
    ring = (r0 - t) * 0.62
    import math
    for i in range(n):
        a = 2 * math.pi * i / max(n, 1)
        pot -= Pos(ring * math.cos(a), ring * math.sin(a), -1) * Cylinder(p["배수구멍지름"] / 2, p["바닥두께"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return pot
