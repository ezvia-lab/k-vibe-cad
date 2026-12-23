"""주차장 계산기·설계(참고용). kcad.py가 cmd_ 함수를 명령으로 불러 쓴다.

parking 60 40 [직각|평행|60도|45도] [확장형 30%] [경형 10%] [장애인 3%] [차로 6m] [출입구 1]
parking 3만평 · parking 99174㎡ · parking 대지.dxf [m] · parking 0,0 80,0 80,30 35,30 35,70 0,70
parking 500대 [옵션…]          → 필요한 땅 어림(정사각형 가정)
parking 설계 이름 60 40 [옵션…] → projects/이름/model.py를 만들고 build
"""
import math
import re
import sys
from pathlib import Path

import 도우미

NOTICE = "참고용이며 안전을 보증하지 않습니다."
ROOT = Path(__file__).resolve().parent
평 = 3.3058  # 1평 = 3.3058㎡
각도말 = {"직각": 90, "90도": 90, "평행": 0, "60도": 60, "45도": 45, "사선": 60}
빠진것 = "조경·보행로·출입구·기둥·경사로·전기차 충전 칸·관리실은 빠져 있습니다(실제 대수는 줄어듭니다)."


def _수(글):
    """'3만' '1,200' '2.5천' → 숫자. 못 읽으면 None."""
    m = re.fullmatch(r"([\d,]*\.?\d+)\s*(만|천)?", 글.strip())
    if not m:
        return None
    return float(m.group(1).replace(",", "")) * {"만": 10000, "천": 1000, None: 1}[m.group(2)]


def _옵션(args):
    """옵션 말을 읽고, 남은 말(크기)을 돌려준다."""
    옵 = {"각도": 90, "확장형": 0, "경형": 0, "장애인": 0, "차로": None, "출입구": 2, "가로지르는차로": None, "방향": "자동"}
    가정, 남은, i = [], [], 0
    말들 = [a for a in args if a.strip()]
    while i < len(말들):
        a = 말들[i].strip()
        다음 = 말들[i + 1].strip() if i + 1 < len(말들) else ""
        m = re.fullmatch(r"(확장형|경형|장애인(?:\s?전용)?|차로|출입구|가로지르는차로|가로차로|방향)\s*(.*)", a)
        if a in 각도말:
            옵["각도"] = 각도말[a]
        elif a in ("교차", "교차주차"):
            옵["각도"] = "교차"
        elif re.fullmatch(r"\d+도", a):
            옵["각도"] = int(a[:-1])
        elif m:
            이름, 값 = m.group(1), m.group(2)
            if 이름 == "장애인" and 다음 == "전용":  # '장애인 전용 3%'
                i += 1
                다음 = 말들[i + 1].strip() if i + 1 < len(말들) else ""
            if not 값 and 다음 and re.match(r"[\d.,]+|가로|세로", 다음):
                값, i = 다음, i + 1
            이름 = "장애인" if 이름.startswith("장애인") else "가로지르는차로" if 이름 == "가로차로" else 이름
            if 이름 in ("확장형", "경형", "장애인"):
                n = _수(값.rstrip("%퍼센트 ")) if 값 else None
                if n is None:
                    n = {"확장형": 30, "경형": 10, "장애인": 3}[이름]
                    가정.append({"확장형": "확장형 30%(노외주차장 최소 비율, 현행 조문 확인)",
                               "경형": "경형 10%(정해진 비율 없음, 고칠 수 있음)",
                               "장애인": "장애인 전용 3%(장애인등편의법·조례로 정함, 현행 조문·조례 확인)"}[이름])
                옵[이름] = n
            elif 이름 == "차로":
                m2 = re.fullmatch(r"([\d.,]+)\s*(m|미터|mm|cm)?", 값)
                if m2:
                    n = float(m2.group(1).replace(",", ""))
                    옵["차로"] = n * {"m": 1000, "미터": 1000, "mm": 1, "cm": 10}.get(m2.group(2) or ("m" if n <= 100 else "mm"))
            elif 이름 == "출입구":
                옵["출입구"] = 1 if re.match(r"1", 값) else 2
            elif 이름 == "가로지르는차로":
                옵["가로지르는차로"] = int(_수(값) or 0)
            elif 이름 == "방향" and 값 in ("가로", "세로", "자동"):
                옵["방향"] = 값
        else:
            남은.append(a)
        i += 1
    return 옵, 가정, 남은


def _대지(남은):
    """크기 말 → (대지, 가정 글, 넓이 단위 여부). 대지는 (가로, 세로) mm 또는 [(x, y)] mm."""
    글 = " ".join(남은).replace("×", " ").replace("*", " ")
    글 = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", " ", 글)
    dxf = [a for a in 남은 if a.lower().endswith(".dxf")]
    if dxf:
        단위 = next((a for a in 남은 if a in ("mm", "cm", "m", "인치", "피트")), None)
        윤곽 = 도우미.대지윤곽(dxf[0], 단위)
        return (윤곽, f"DXF {Path(dxf[0]).name}의 가장 큰 닫힌 선을 대지로 봤습니다.") if 윤곽 else (None, "")
    점들 = re.findall(r"(-?[\d.]+)\s*,\s*(-?[\d.]+)", 글)
    if len(점들) >= 3:
        점 = [(float(x), float(y)) for x, y in 점들]
        큰 = max(max(abs(x), abs(y)) for x, y in 점)
        배 = 1000 if 큰 <= 1000 else 1
        return [(x * 배, y * 배) for x, y in 점], f"꼭짓점 {len(점)}개를 {'m' if 배 == 1000 else 'mm'}로 봤습니다."
    m = re.fullmatch(r"\s*([\d,.]+\s*(?:만|천)?)\s*(평|㎡|m2|m²|제곱미터|헥타르|ha)\s*", 글)
    if m:
        n = _수(m.group(1))
        넓이 = n * 평 if m.group(2) == "평" else n * 10000 if m.group(2) in ("헥타르", "ha") else n
        변 = math.sqrt(넓이) * 1000
        return (변, 변), f"넓이 {넓이:,.0f}㎡({넓이 / 평:,.0f}평)를 정사각형 {변 / 1000:,.1f}m × {변 / 1000:,.1f}m로 가정했습니다. 실제 모양을 주면 더 정확합니다."
    값들 = re.findall(r"([\d,.]+)\s*(mm|cm|m|미터)?", 글)
    if len(값들) >= 2:
        수 = [float(v.replace(",", "")) for v, _ in 값들[:2]]
        단위 = [u for _, u in 값들[:2]]
        if any(단위):
            배 = [{"mm": 1, "cm": 10, "m": 1000, "미터": 1000}[u or next(x for x in 단위 if x)] for u in 단위]
            return (수[0] * 배[0], 수[1] * 배[1]), ""
        if max(수) <= 1000:
            return (수[0] * 1000, 수[1] * 1000), f"숫자만 있어 m로 봤습니다({수[0]:g}m × {수[1]:g}m). mm면 'mm'를 붙여 주세요."
        return (수[0], 수[1]), f"숫자가 커서 mm로 봤습니다({수[0] / 1000:g}m × {수[1] / 1000:g}m)."
    return None, ""


def _계산(대지, 옵):
    return 도우미.주차설계(대지, 각도=옵["각도"], 확장형=옵["확장형"], 경형=옵["경형"], 장애인=옵["장애인"],
                       차로=옵["차로"], 출입구=옵["출입구"], 가로지르는차로=옵["가로지르는차로"], 방향=옵["방향"])


def _알림():
    글 = list(dict.fromkeys(도우미.알림))
    도우미.알림.clear()
    return [g.replace("주차 설계: ", "") for g in 글]


def _법(r, 옵):
    줄 = ["칸 크기: 주차장법 시행규칙 제3조 제1항 (현행 조문 확인)",
         f"차로 너비 {r['차로'] / 1000:g}m: 같은 규칙 제6조 제1항 제3호, {r['방식']}·출입구 {'1개' if 옵['출입구'] == 1 else '2개 이상'} 기준 (현행 조문 확인)"]
    if r["각도"] != 0 and 옵["확장형"] < 30:
        줄.append("노외주차장이면 확장형 칸을 30% 이상 두어야 합니다: 같은 규칙 제6조 제1항 제14호 (현행 조문 확인). '확장형'을 붙여 다시 셀 수 있습니다")
    if not 옵["장애인"]:
        줄.append("장애인 전용 칸은 넣지 않았습니다. 장애인등편의법·조례로 비율이 정해집니다(보통 2~4%, 현행 조문·조례 확인). '장애인 3%'처럼 붙이세요")
    출입 = 도우미._찾기("노외주차장 출입구", "너비")
    출입50 = 도우미._찾기("노외주차장 출입구", "50대 이상 한 곳 너비")
    if 출입 and 출입50:
        줄.append(f"출입구 너비 {출입 / 1000:g}m 이상, 50대 이상이면 입구·출구를 따로 두거나 {출입50 / 1000:g}m 이상: 같은 규칙 제6조 제1항 제4호 (현행 조문 확인)")
    if r["대수"] > 400:
        줄.append("400대가 넘으면 입구·출구를 따로 두고 보행 안전시설이 필요합니다: 같은 규칙 제6조 제1항 제7호·제15호 (현행 조문 확인)")
    return 줄


def _요약(r, 옵, 가정):
    넓이 = r["넓이"] / 1e6
    print(NOTICE)
    for g in 가정:
        print(f"가정: {g}")
    print(f"대지: {r['대지'][0] / 1000:,.1f}m × {r['대지'][1] / 1000:,.1f}m{' 안 다각형' if r['윤곽'] else ''}, 넓이 약 {넓이:,.0f}㎡({넓이 / 평:,.0f}평)")
    print(f"주차 방식: {r['방식']} 주차, 차로 {r['차로'] / 1000:g}m" if r["차로"] else f"주차 방식: {r['방식']}")
    print(f"주차 대수: 약 {r['대수']:,}대 ({r['줄수']}줄, 한 줄 최대 {r['한줄칸수']}칸, 줄 방향 {r['줄방향'] or '-'})")
    if r["종류별"]:
        print("칸 종류: " + " · ".join(f"{t} {n:,}대" for t, n in r["종류별"].items()))
    if r["대수"]:
        print(f"한 대당 땅: 약 {넓이 / r['대수']:,.1f}㎡ (차로 포함)")
    for g in _알림():
        print(f"알림: {g}")
    print("근거(법 이름):")
    for g in _법(r, 옵):
        print(f"  - {g}")
    print(f"빠진 것: {빠진것}")
    print("허가 도면은 건축사 몫입니다. 그림으로 보려면: parking 설계 이름 (같은 크기·옵션)")


def _거꾸로(목표, 옵, 가정):
    """N대가 들어갈 정사각형 땅을 찾는다(어림)."""
    한변 = lambda s: _계산((s * 1000, s * 1000), 옵)["대수"]
    lo, hi = 10, max(20, int(math.sqrt(목표 * 40)) + 10)
    while 한변(hi) < 목표 and hi < 5000:
        lo, hi = hi, hi * 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if 한변(mid) < 목표 else (lo, mid)
    _알림()
    r = _계산((hi * 1000, hi * 1000), 옵)
    넓이 = hi * hi
    print(NOTICE)
    for g in 가정:
        print(f"가정: {g}")
    print(f"{목표:,}대를 {r['방식']} 주차로 넣으려면(어림, 정사각형 땅 가정):")
    print(f"  땅 약 {hi}m × {hi}m = 약 {넓이:,}㎡({넓이 / 평:,.0f}평) → 실제 약 {r['대수']:,}대")
    print(f"  한 대당 약 {넓이 / max(r['대수'], 1):,.1f}㎡ (차로 포함)")
    if r["종류별"]:
        print("  칸 종류: " + " · ".join(f"{t} {n:,}대" for t, n in r["종류별"].items()))
    print("  땅 모양이 길쭉하거나 꺾여 있으면 더 넓어야 합니다. 실제 땅 크기를 주면 다시 셉니다.")
    for g in _알림():
        print(f"알림: {g}")
    print("근거(법 이름):")
    for g in _법(r, 옵):
        print(f"  - {g}")
    print(f"빠진 것: {빠진것}")


MODEL = '''from build123d import *
from 도우미 import *

# 주차장 설계(참고용) — parking 설계로 만든 파일. 숫자를 고치고 build 하면 배치도가 다시 그려집니다.
# 칸 크기·차로 너비는 규격 사전(주차장법 시행규칙 제3조·제6조, 현행 조문 확인)에서 읽습니다.
# 조경·보행로·출입구·기둥·경사로는 빠져 있습니다. 허가 도면은 건축사 몫입니다.
{요청}
PARAMS = {{"대지가로_m": {가로},  # {가로원}
          "대지세로_m": {세로},  # {세로원}
          "주차각도": {각도},  # 90=직각, 0=평행, 60·45=사선(대향)
          "확장형_퍼센트": {확장형},  # 노외주차장은 30 이상(제6조 제1항 제14호, 현행 조문 확인)
          "경형_퍼센트": {경형},
          "장애인_퍼센트": {장애인},  # 조례로 정함(보통 2~4, 현행 조문·조례 확인)
          "차로폭_m": {차로},  # 0=법 최소 너비 자동
          "출입구수": {출입구},  # 1 또는 2(2개 이상) — 차로 최소 너비가 달라짐
          "가로지르는차로": {가로차로},  # -1=자동(100m마다 하나)
          "줄방향": {방향},  # 0=자동, 1=가로, 2=세로
          "축척": {축척}, "바닥두께": 2.0, "주차면높이": 1.2}}
대지윤곽_m = {윤곽}  # 꼭짓점(m). None이면 위의 가로·세로 네모


def plan():
    p = PARAMS
    대지 = [(x * 1000, y * 1000) for x, y in 대지윤곽_m] if 대지윤곽_m else (p["대지가로_m"] * 1000, p["대지세로_m"] * 1000)
    return 주차설계(대지, 각도=p["주차각도"], 확장형=p["확장형_퍼센트"], 경형=p["경형_퍼센트"], 장애인=p["장애인_퍼센트"],
                차로=p["차로폭_m"] * 1000 or None, 출입구=p["출입구수"],
                가로지르는차로=None if p["가로지르는차로"] < 0 else p["가로지르는차로"],
                방향={{1: "가로", 2: "세로"}}.get(p["줄방향"], "자동"))


def build():
    p = PARAMS; s = p["축척"]
    배치 = plan()
    가로, 세로 = 배치["대지"][0] / s, 배치["대지"][1] / s
    전체 = p["바닥두께"] + p["주차면높이"]
    if 배치["윤곽"]:  # 다각형 대지: 윤곽을 그대로 올린다
        판 = extrude(Face(Wire.make_polygon([Vector(x / s - 가로 / 2, y / s - 세로 / 2, 0) for x, y in 배치["윤곽"]], close=True)), 전체)
    else:
        판 = Pos(0, 0, 전체 / 2) * Box(가로, 세로, 전체)
    차로 = [Pos((x + w / 2) / s - 가로 / 2, (y + h / 2) / s - 세로 / 2, 전체) * Box(w / s, h / s, p["주차면높이"] * 2)
          for x, y, w, h in 배치["차로들"]]
    return 판 - 차로 if 차로 else 판  # 차로를 한 번에 깎는다(칸마다 깎으면 멈춘다)
'''


def _설계(이름, 대지, 옵, 가정, 요청):
    import kcad
    path = kcad.PROJECTS / kcad.safe(이름)
    if path.exists():
        sys.exit(f"이미 있는 작업입니다: {이름} (고치려면 projects/{이름}/model.py의 숫자를 바꾸고 build)")
    if 옵["각도"] not in 도우미.주차형식:
        sys.exit(f"{옵['각도']} 주차는 아직 지원하지 않음(직각·평행·60도·45도만).")
    윤곽 = 대지 if isinstance(대지, list) else None
    if 윤곽:
        x0, y0 = min(p[0] for p in 윤곽), min(p[1] for p in 윤곽)
        윤곽 = [(round((x - x0) / 1000, 3), round((y - y0) / 1000, 3)) for x, y in 윤곽]
        가로, 세로 = max(p[0] for p in 윤곽), max(p[1] for p in 윤곽)
    else:
        가로, 세로 = round(대지[0] / 1000, 3), round(대지[1] / 1000, 3)
    if max(가로, 세로) > 100000:
        sys.exit("땅이 너무 큽니다(100km 넘음). 크기를 확인해 주세요.")
    축척 = next(s for s in (100, 200, 300, 500, 1000, 2000, 5000, 10000, 20000, 50000) if max(가로, 세로) * 1000 / s <= 250)
    글 = MODEL.format(요청=f"# 요청: {요청}" if 요청 else "", 가로=f"{가로:g}", 세로=f"{세로:g}",
                    가로원=f"처음 값 {가로:g}m" + (" (윤곽 둘레 상자, 윤곽이 있으면 안 씀)" if 윤곽 else ""), 세로원=f"처음 값 {세로:g}m",
                    각도=옵["각도"], 확장형=f"{옵['확장형']:g}", 경형=f"{옵['경형']:g}", 장애인=f"{옵['장애인']:g}",
                    차로=f"{(옵['차로'] or 0) / 1000:g}", 출입구=옵["출입구"],
                    가로차로=-1 if 옵["가로지르는차로"] is None else 옵["가로지르는차로"],
                    방향={"자동": 0, "가로": 1, "세로": 2}[옵["방향"]], 축척=축척,
                    윤곽="[" + ", ".join(f"({x:g}, {y:g})" for x, y in 윤곽) + "]" if 윤곽 else "None")
    path.mkdir(parents=True)
    (path / "model.py").write_text(글, encoding="utf-8", newline="\n")
    kcad.note(path, f"요청: parking 설계 {요청}")
    print(NOTICE)
    for g in 가정:
        print(f"가정: {g}")
    print(f"파일을 만들었습니다: {path / 'model.py'} (모형 축척 1/{축척})")
    도우미.알림.clear()
    kcad.cmd_build(이름)


def cmd_parking(*args):
    """주차장 계산기(참고용): parking 60 40 · parking 3만평 · parking 500대 · parking 설계 이름 60 40 [옵션]"""
    args = [a for arg in args for a in str(arg).split()] if len(args) == 1 else [str(a) for a in args]
    if not args:
        sys.exit(__doc__)
    설계 = args[0] == "설계"
    이름 = None
    if 설계:
        if len(args) < 3:
            sys.exit("쓰는 법: parking 설계 이름 60 40 [직각|평행|60도|45도] [확장형 30%] [장애인 3%]")
        이름, args = args[1], args[2:]
    옵, 가정, 남은 = _옵션(args)
    if 옵["각도"] == "교차" or (isinstance(옵["각도"], int) and 옵["각도"] not in 도우미.주차형식):
        sys.exit(f"{옵['각도']}{'' if 옵['각도'] == '교차' else '도'} 주차는 아직 지원하지 않음(직각·평행·60도·45도만).")
    목표 = next((a for a in 남은 if re.fullmatch(r"[\d,.]+\s*(만|천)?\s*대", a)), None)
    if 목표 and not 설계:
        return _거꾸로(int(_수(목표[:-1])), 옵, 가정)
    대지, 말 = _대지(남은)
    if 대지 is None:
        for g in _알림():
            print(f"알림: {g}")
        sys.exit("땅 크기를 읽지 못했습니다. 예: parking 60 40 · parking 60m 40m · parking 3만평 · parking 500대")
    if 말:
        가정.insert(0, 말)
    if 설계:
        return _설계(이름, 대지, 옵, 가정, " ".join(args))
    _요약(_계산(대지, 옵), 옵, 가정)
