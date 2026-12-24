from build123d import *

# 가격표 꽂이: 작은 블록에 기울어진 홈 (mm). 종이 가격표·메뉴 카드를 꽂는다.
PARAMS = {"가로": 70, "깊이": 28, "높이": 22, "홈두께": 2.6, "홈깊이": 14, "기울기": 12}
원하는크기 = (70, 28, 22)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    block = Box(p["가로"], p["깊이"], p["높이"], align=at)
    slot = Pos(0, 0, p["높이"]) * Rot(p["기울기"], 0, 0) * Box(p["가로"] - 12, p["홈두께"], p["홈깊이"] * 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    return block - slot
