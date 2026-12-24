from build123d import *

# 휴대폰 거치대: 바닥판 + 앞 턱 + 뒤로 기운 등받이 (mm, 도)
PARAMS = {"폭": 70, "바닥깊이": 80, "두께": 4, "등받이높이": 90, "세움각도": 65, "턱높이": 12, "폰두께": 12}


# 간이 점검(참고용)용: 올려놓을 휴대폰의 무게와 무게중심 위치(mm)
LOAD = {"이름": "휴대폰", "kg": 0.2, "위치": (42, 0, 72)}
힘방향 = "XZ"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다


def build():
    p = PARAMS
    w, t = p["폭"], p["두께"]
    at = (Align.MIN, Align.CENTER, Align.MIN)
    base = Box(p["바닥깊이"], w, t, align=at)
    lip = Box(t, w, t + p["턱높이"], align=at)
    back = Pos(t + p["폰두께"], 0, t) * Rot(0, 90 - p["세움각도"], 0) * Box(t, w, p["등받이높이"], align=at)
    return base + lip + back
