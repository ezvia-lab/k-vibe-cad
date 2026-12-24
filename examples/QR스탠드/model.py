from build123d import *

# QR·안내문 스탠드: 기울어진 홈에 A6(105×148) 종이나 카드를 꽂는다 (mm). 종이 두께 0.3 + 여유 해서 홈 두께 3.
# 매장 계산대·테이블용. QR은 종이로 뽑아 꽂으므로 추적 주소가 들어간 QR만 쓴다.
PARAMS = {"가로": 130, "깊이": 44, "높이": 30, "홈두께": 3.2, "홈깊이": 20, "기울기": 15, "앞턱": 0}
원하는크기 = (130, 44, 30)


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    block = Box(p["가로"], p["깊이"], p["높이"], align=at)
    slot = Pos(0, 0, p["높이"]) * Rot(p["기울기"], 0, 0) * Box(p["가로"] - 16, p["홈두께"], p["홈깊이"] * 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    return block - slot
