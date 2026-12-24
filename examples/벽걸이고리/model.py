from build123d import *

# 벽걸이 고리: 세운 판(나사 구멍 2개) + 앞으로 나온 팔 + 끝 턱 (mm)
# 무게가 걸리는 부품이라 시험 출력 후 쓰세요.
PARAMS = {"폭": 20, "판높이": 60, "두께": 5, "팔길이": 30, "끝턱높이": 12, "나사구멍": 4.5}


# 간이 점검(참고용)용: 벽에 고정, 힘을 받는 팔의 치수(mm)
MOUNT = "벽"
힘방향 = "YZ"  # 휘거나 당겨지는 축. 이 축으로는 층을 쌓지 않는다
ARM = {"이름": "고리 팔", "길이": PARAMS["팔길이"], "폭": PARAMS["폭"], "두께": PARAMS["두께"]}


def build():
    p = PARAMS
    w, t = p["폭"], p["두께"]
    at = (Align.CENTER, Align.MIN, Align.MIN)
    plate = Box(w, t, p["판높이"], align=at)
    arm = Box(w, p["팔길이"], t, align=at)
    tip = Pos(0, p["팔길이"] - t, 0) * Box(w, t, p["끝턱높이"], align=at)
    hook = plate + arm + tip
    for z in (p["판높이"] * 0.45, p["판높이"] * 0.8):
        hook -= Pos(0, t / 2, z) * Rot(90, 0, 0) * Cylinder(p["나사구멍"] / 2, t * 3)
    return hook
