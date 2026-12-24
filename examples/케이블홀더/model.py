from build123d import *

# 책상 케이블 홀더: 둥근 케이블 홈 여러 개가 위로 트인 블록 (mm). 뒷면은 양면테이프로 붙인다.
PARAMS = {"홈개수": 3, "홈지름": 6, "홈간격": 14, "벽두께": 3, "높이": 16, "깊이": 18, "입구틈": 4.5}
원하는크기 = (48, 18, 16)


def build():
    p = PARAMS
    n, d, gap = p["홈개수"], p["홈지름"], p["홈간격"]
    w = n * gap + 2 * p["벽두께"]
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    body = Box(w, p["깊이"], p["높이"], align=at)
    cz = p["높이"] / 2
    for i in range(n):
        x = (i - (n - 1) / 2) * gap
        body -= Pos(x, 0, cz) * Rot(90, 0, 0) * Cylinder(d / 2, p["깊이"] * 2)
        # 입구 틈: 홈 한가운데부터 위로 이어 붙여 닿기만 하는 날카로운 자리가 없게 한다
        body -= Pos(x, 0, cz) * Box(p["입구틈"], p["깊이"] * 2, p["높이"], align=(Align.CENTER, Align.CENTER, Align.MIN))
    return body
