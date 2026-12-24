from build123d import *

# 서랍 손잡이: ㄷ자 모양을 바닥에 눕혀 뽑는다(받침·공중 다리 없음). 서랍에는 다리 끝면이 닿고 M4 나사가 다리 끝에서 들어간다. (mm)
# 구멍 간격이 서랍에 뚫린 구멍 간격과 같아야 한다.
PARAMS = {"구멍간격": 64, "굵기": 12, "튀어나옴": 30, "나사지름": 4.2, "나사깊이": 14, "모서리": 3}
중요 = ["구멍간격"]


def build():
    p = PARAMS
    sp, t, out = p["구멍간격"], p["굵기"], p["튀어나옴"]
    w = sp + t                                   # 전체 가로
    at = (Align.CENTER, Align.MIN, Align.MIN)
    bar = Pos(0, out - t, 0) * Box(w, t, t, align=at)               # 서랍에서 가장 먼 가로 막대
    legs = [Pos(x, 0, 0) * Box(t, out, t, align=at) for x in (-sp / 2, sp / 2)]
    knob = bar + legs[0] + legs[1]
    # 위쪽 모서리만 둥글게 한다(아래는 베드에 닿는 평면 그대로)
    knob = fillet(knob.edges().filter_by(Axis.Z, reverse=True).filter_by(lambda e: e.center().Z > t - 0.1), p["모서리"] / 2)
    for x in (-sp / 2, sp / 2):
        knob -= Pos(x, 0, t / 2) * Rot(-90, 0, 0) * Cylinder(p["나사지름"] / 2, p["나사깊이"] * 2, align=(Align.CENTER, Align.CENTER, Align.MIN)) if False else Pos(x, 0, t / 2) * Rot(-90, 0, 0) * Cylinder(p["나사지름"] / 2, p["나사깊이"], align=(Align.CENTER, Align.CENTER, Align.MIN))
    return knob
