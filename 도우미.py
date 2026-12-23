"""도우미: model.py에서 `from 도우미 import *` 로 불러 쓰는 함수 모음.

글자 새기기, 나사·인서트 구멍, 안전한 모서리, 큰 물건 나누기, 윤곽(SVG·DXF) 세우기,
모형 벽 보강, 부품 겹침 확인. 어떤 함수도 build를 멈추지 않게, 실패하면 원래 모양을 돌려주고
`알림`에 이유를 남긴다. 규격 치수는 규격 사전에서만 읽고 지어내지 않는다.
"""
import json
import math
import shutil
import tempfile
from pathlib import Path

from build123d import (Box, Cylinder, Location, Pos, Rot, Text, Compound, Face, Wire,
                       Vector, Plane, export_stl, extrude, import_svg, RegularPolygon, fillet, chamfer)

ROOT = Path(__file__).resolve().parent
알림 = []  # build_hook이 화면과 info["알림"]에 옮기고 비운다
기본글꼴 = "C:/Windows/Fonts/malgun.ttf"
기본판 = (220, 220, 250)
사전없음 = "사전에 없음, 실물(제품 설명서) 치수를 물어보세요"


def _알려(글):
    if 글 not in 알림:
        알림.append(글)


# ---------------------------------------------------------------- 규격 사전
def _사전():
    """규격.json과 규격/*.json 전체를 합쳐 {이름: 값}으로 읽는다."""
    표 = {}
    파일 = [ROOT / "규격.json"] + sorted((ROOT / "규격").glob("*.json"))
    for 경로 in 파일:
        try:
            for 이름, 값 in json.loads(경로.read_text(encoding="utf-8")).items():
                if not 이름.startswith("_") and isinstance(값, dict):
                    표.setdefault(이름, 값)
        except Exception as 오류:
            _알려(f"규격 파일 {경로.name}을 읽지 못했습니다({오류}).")
    return 표


def _찾기(규격, 칸):
    """'M4' → 'M4 나사' 항목에서 칸 값을 찾는다. 없으면 None(알림 남김)."""
    표 = _사전()
    키 = next((k for k in 표 if k == 규격 or k.startswith(규격 + " ")), None)
    if 키 is None:
        _알려(f"'{규격}': {사전없음}.")
        return None
    값 = 표[키].get(칸)
    if not isinstance(값, (int, float)):
        _알려(f"'{규격}'의 '{칸}': {사전없음}.")
        return None
    return float(값)


def 통과구멍(규격):
    """나사가 지나가는 구멍 지름(mm). 없으면 None."""
    지름 = _찾기(규격, "통과 구멍")
    return None if 지름 is None else {"지름": 지름}


def 탭구멍(규격):
    """나사산을 직접 내는 밑구멍 지름(mm). 없으면 None."""
    지름 = _찾기(규격, "나사산 낼 구멍")
    return None if 지름 is None else {"지름": 지름}


def 인서트구멍(규격):
    """열 인서트 너트 구멍. 사전에 제품마다 달라 치수가 없어서 보통 None."""
    표 = _사전()
    값 = next((v for k, v in 표.items() if "인서트" in k and 규격 in k and "구멍 지름" in v), None)
    if 값 is None:
        _알려(f"'{규격}' 인서트 구멍: {사전없음}. 판매처 권장 구멍 지름을 알려 주세요.")
        return None
    return {"지름": float(값["구멍 지름"])}


def 너트자리(규격):
    """육각 너트가 들어갈 자리: 맞변(마주 보는 면 사이)과 두께. 없으면 None."""
    맞변, 두께 = _찾기(규격, "너트 맞변"), _찾기(규격, "너트 두께")
    return None if 맞변 is None or 두께 is None else {"맞변": 맞변, "두께": 두께}


# ---------------------------------------------------------------- 면 위에 공구 놓기
def _놓기(공구, 모양, 면, x, y):
    """공구는 원점에서 -Z 쪽이 물건 속이 되게 만든다. 면(위·아래·앞·뒤)의 가운데+(x,y)에 옮긴다."""
    b = 모양.bounding_box()
    cx, cy, cz = (b.min.X + b.max.X) / 2, (b.min.Y + b.max.Y) / 2, (b.min.Z + b.max.Z) / 2
    if 면 == "위":
        return Pos(cx + x, cy + y, b.max.Z) * 공구
    if 면 == "아래":
        return Pos(cx + x, cy + y, b.min.Z) * (Rot(180, 0, 0) * 공구)
    if 면 == "앞":
        return Pos(cx + x, b.min.Y, cz + y) * (Rot(90, 0, 0) * 공구)
    if 면 == "뒤":
        return Pos(cx + x, b.max.Y, cz + y) * (Rot(-90, 0, 0) * 공구)
    raise ValueError(f"면은 위·아래·앞·뒤 중 하나여야 합니다('{면}').")


def _축길이(모양, 면):
    s = 모양.bounding_box().size
    return s.Z if 면 in ("위", "아래") else s.Y


def _잘못됨(결과):
    """결과 모양이 깨졌거나 비었는지."""
    try:
        유효 = 결과.is_valid() if callable(결과.is_valid) else 결과.is_valid
        return (not 유효) or 결과.volume <= 0
    except Exception:
        return True


# ---------------------------------------------------------------- 글자
def 글자(모양, 문구, 크기=8, 깊이=0.6, 면="위", 위치=(0, 0), 돋움=False, 글꼴=None):
    """면에 글자를 새긴다(돋움=True면 튀어나오게). 실패하면 원래 모양."""
    try:
        if 크기 < 5:
            _알려(f"글자 크기 {크기}mm: 5mm보다 작으면 뭉개져 안 읽힐 수 있습니다.")
        if 깊이 < 0.4:
            _알려(f"글자 깊이 {깊이}mm: 0.4mm보다 얕으면 출력에서 안 보일 수 있습니다.")
        글꼴 = str(글꼴 or 기본글꼴)
        if Path(글꼴).exists():
            쓰기 = {"font_path": 글꼴}
        else:
            _알려(f"글꼴 파일 '{글꼴}'이 없어 기본 글꼴을 씁니다. 한글이 안 나올 수 있으니 글꼴 파일 경로를 확인하세요.")
            쓰기 = {"font": "Malgun Gothic"}
        평면 = Text(문구, font_size=크기, **쓰기)
        if 평면.area <= 0:
            _알려(f"'{문구}': 글꼴에 글자가 없어 새기지 못했습니다. 다른 글꼴을 쓰세요.")
            return 모양
        _알려("글꼴 사용권(상업 사용·재배포)은 사용자가 글꼴 제공처에서 직접 확인하세요.")
        if 돋움:
            공구 = Pos(0, 0, -0.01) * extrude(평면, 깊이 + 0.01)  # 면에서 바깥쪽
        else:
            공구 = Pos(0, 0, -깊이) * extrude(평면, 깊이 + 0.2)   # 면에서 안쪽(+살짝 밖)
        공구 = _놓기(공구, 모양, 면, 위치[0], 위치[1])
        결과 = (모양 + 공구) if 돋움 else (모양 - 공구)
        if _잘못됨(결과):
            _알려("글자를 넣었더니 모양이 깨져 글자 없이 둡니다.")
            return 모양
        return 결과
    except Exception as 오류:
        _알려(f"글자 새기기 실패({오류}). 글자 없이 둡니다.")
        return 모양


# ---------------------------------------------------------------- 구멍
def 구멍뚫기(모양, 규격, 종류="통과", 위치=[(0, 0)], 깊이=None, 면="위", 여유=0.3):
    """규격 나사 구멍을 위치마다 뚫는다. 종류: 통과·탭·인서트·너트·머리(볼트 머리 자리).
    위치는 면 가운데 기준 (x, y). 깊이를 안 주면 통과는 끝까지. 여유는 출력 때 줄어드는 몫(mm).
    사전에 없으면 원래 모양 + 알림."""
    try:
        육각 = False
        if 종류 == "통과":
            치수 = 통과구멍(규격)
            지름 = None if 치수 is None else 치수["지름"] + 여유
            깊이 = 깊이 or _축길이(모양, 면) + 1
        elif 종류 == "탭":
            치수 = 탭구멍(규격)
            지름 = None if 치수 is None else 치수["지름"]
            깊이 = 깊이 or 10
        elif 종류 == "인서트":
            치수 = 인서트구멍(규격)
            지름 = None if 치수 is None else 치수["지름"]
            깊이 = 깊이 or 6
        elif 종류 == "너트":
            치수 = 너트자리(규격)
            지름 = None if 치수 is None else 치수["맞변"] + 여유
            깊이 = 깊이 or (None if 치수 is None else 치수["두께"])
            육각 = True
        elif 종류 == "머리":
            머리 = _찾기(규격, "머리 지름(육각 구멍 볼트)")
            높이 = _찾기(규격, "머리 높이")
            지름 = None if 머리 is None or 높이 is None else 머리 + 여유
            깊이 = 깊이 or 높이
        else:
            _알려(f"구멍 종류 '{종류}'를 모릅니다(통과·탭·인서트·너트·머리).")
            return 모양
        if 지름 is None or not 깊이:
            return 모양  # 이유는 이미 알림에 있음
        결과 = 모양
        for x, y in 위치:
            if 육각:
                공구 = Pos(0, 0, -깊이) * extrude(RegularPolygon(지름 / math.sqrt(3), 6), 깊이 + 0.2)
            else:
                공구 = Pos(0, 0, -깊이 + (깊이 + 0.2) / 2) * Cylinder(지름 / 2, 깊이 + 0.2)
            결과 = 결과 - _놓기(공구, 모양, 면, x, y)
        if _잘못됨(결과):
            _알려(f"{규격} 구멍을 뚫었더니 모양이 깨져 뚫지 않고 둡니다.")
            return 모양
        return 결과
    except Exception as 오류:
        _알려(f"{규격} 구멍 뚫기 실패({오류}). 구멍 없이 둡니다.")
        return 모양


# ---------------------------------------------------------------- 모서리
def _다듬기(함수, 이름, 모양, 값, 모서리):
    """값을 절반씩 줄여 3번까지 다시 해 보고, 안 되면 원래 모양."""
    try:
        선택 = 모서리 if 모서리 is not None else 모양.edges()
        현재 = float(값)
        for 번 in range(4):
            try:
                결과 = 함수(선택, 현재)
                if not _잘못됨(결과):
                    if 번:
                        _알려(f"{이름} {값}mm가 안 돼서 {현재:g}mm로 줄였습니다.")
                    return 결과
            except Exception:
                pass
            현재 /= 2
        _알려(f"{이름}에 실패했습니다(값을 {값}mm에서 {값 / 8:g}mm까지 줄여도 실패). 원래 모양으로 둡니다.")
    except Exception as 오류:
        _알려(f"{이름} 실패({오류}). 원래 모양으로 둡니다.")
    return 모양


def 둥글게(모양, 반지름, 모서리=None):
    """모서리를 둥글린다. 모서리를 안 주면 전부."""
    return _다듬기(lambda e, r: fillet(e, r), "둥글게 처리", 모양, 반지름, 모서리)


def 깎기(모양, 길이, 모서리=None):
    """모서리를 비스듬히 깎는다."""
    return _다듬기(lambda e, r: chamfer(e, r), "모서리 깎기", 모양, 길이, 모서리)


# ---------------------------------------------------------------- 나누기
나누기핀 = []  # 마지막 나누기에서 만든 핀 목록(따로 뽑는 용)


def 나누기(모양, 판=기본판, 핀지름=5, 핀길이=10, 틈=0.3):
    """판보다 큰 축을 같은 길이로 잘라 조각 list를 돌려준다. 자른 면마다 핀 구멍 2개(양쪽)를 내고
    따로 뽑을 핀은 `나누기핀`에 쌓는다(핀 지름 그대로, 구멍은 지름+틈). 판에 들어가면 [모양]."""
    나누기핀.clear()
    try:
        b = 모양.bounding_box()
        최소 = [b.min.X, b.min.Y, b.min.Z]
        크기 = [b.size.X, b.size.Y, b.size.Z]
        개수 = [max(1, math.ceil(크기[i] / 판[i] - 1e-9)) for i in range(3)]
        if sum(n - 1 for n in 개수) == 0:
            return [모양]
        칸 = [크기[i] / 개수[i] for i in range(3)]
        한쪽 = 핀길이 / 2 + 0.5   # 구멍 깊이(핀 반쪽 + 여유)
        구멍지름 = 핀지름 + 틈

        def 칸상자(i, j, k):
            중심 = [최소[a] + 칸[a] * (n + 0.5) for a, n in enumerate((i, j, k))]
            return Pos(*중심) * Box(*칸)

        조각 = {}
        for i in range(개수[0]):
            for j in range(개수[1]):
                for k in range(개수[2]):
                    조각[(i, j, k)] = 모양 & 칸상자(i, j, k)
        # 이웃한 두 칸 사이마다 핀 구멍
        for 칸번호 in list(조각):
            for 축 in range(3):
                다음 = list(칸번호)
                다음[축] += 1
                다음 = tuple(다음)
                if 다음 not in 조각:
                    continue
                평면 = 최소[축] + 칸[축] * (칸번호[축] + 1)
                다른 = [a for a in range(3) if a != 축]
                긴 = max(다른, key=lambda a: 칸[a])
                짧 = next(a for a in 다른 if a != 긴)
                중심점 = []
                for 비율 in (0.25, 0.75):
                    p = [0.0, 0.0, 0.0]
                    p[축] = 평면
                    p[긴] = 최소[긴] + 칸[긴] * (칸번호[긴] + 비율)
                    p[짧] = 최소[짧] + 칸[짧] * (칸번호[짧] + 0.5)
                    중심점.append(p)
                for p in 중심점:
                    방향 = [0, 0, 0]
                    방향[축] = 1
                    회전 = {0: Rot(0, 90, 0), 1: Rot(-90, 0, 0), 2: Rot(0, 0, 0)}[축]
                    통 = Cylinder(구멍지름 / 2, 한쪽 * 2)  # 평면에 걸쳐 양쪽 한쪽씩
                    통 = Pos(*p) * (회전 * 통)
                    # 핀이 들어갈 만큼 양쪽에 재료가 있는지 확인
                    양쪽 = [(조각[칸번호] & 통).volume, (조각[다음] & 통).volume]
                    if min(양쪽) < 통.volume * 0.4:
                        _알려("나눈 면에 핀을 넣을 재료가 모자란 자리가 있어 그 핀은 뺐습니다.")
                        continue
                    조각[칸번호] = 조각[칸번호] - 통
                    조각[다음] = 조각[다음] - 통
                    나누기핀.append(Cylinder(핀지름 / 2, 핀길이))
        목록 = [v for v in 조각.values() if v.volume > 0.001]
        _알려(f"{len(목록)}조각으로 나눴습니다(핀 {len(나누기핀)}개, 핀 지름 {핀지름}mm·길이 {핀길이}mm, "
            f"구멍은 틈 {틈}mm). 핀은 따로 뽑아 끼우세요.")
        return 목록
    except Exception as 오류:
        _알려(f"나누기 실패({오류}). 나누지 않고 한 덩어리로 둡니다.")
        return [모양]


# ---------------------------------------------------------------- 윤곽
def 윤곽세우기(파일, 두께):
    """SVG·DXF의 닫힌 선(사각형·원·닫힌 폴리라인)을 두께만큼 세운다. 안쪽 도형은 구멍이 된다.
    SVG는 1단위=1mm로 읽는다. 실패하면 None."""
    try:
        경로 = Path(파일)
        종류 = 경로.suffix.lower()
        if 종류 == ".svg":
            with tempfile.TemporaryDirectory() as 임시:  # 엔진이 한글 경로를 못 읽음
                복사 = Path(임시) / "in.svg"
                shutil.copy(경로, 복사)
                면들 = [f for f in import_svg(str(복사)) if isinstance(f, Face)]
        elif 종류 == ".dxf":
            import ezdxf
            문서 = ezdxf.readfile(str(경로))
            면들 = []
            for e in 문서.modelspace():
                if e.dxftype() == "CIRCLE":
                    면들.append(Pos(e.dxf.center.x, e.dxf.center.y, 0) * Face(Wire.make_circle(e.dxf.radius, Plane.XY)))
                elif e.dxftype() == "LWPOLYLINE" and e.closed:
                    if any(abs(p[4]) > 1e-9 for p in e.get_points()):
                        _알려("DXF 폴리라인의 호(곡선)는 직선으로 근사하지 못해 건너뜁니다.")
                        continue
                    점 = [Vector(p[0], p[1], 0) for p in e.get_points()]
                    면들.append(Face(Wire.make_polygon(점, close=True)))
        else:
            _알려("윤곽은 .svg 또는 .dxf만 읽습니다.")
            return None
        if not 면들:
            _알려(f"{경로.name}: 닫힌 선을 못 찾았습니다(열린 선·곡선 경로는 못 읽습니다).")
            return None
        입체 = sorted(((f.area, extrude(f, 두께)) for f in 면들), key=lambda t: -t[0])
        결과 = None
        for 순서, (넓이, s) in enumerate(입체):
            점 = s.center() + Vector(0, 0, 0)
            안쪽 = sum(1 for _, t in 입체[:순서] if t.is_inside(점))
            if 안쪽 % 2 == 0:
                결과 = s if 결과 is None else 결과 + s
            else:
                결과 = 결과 - s
        return 결과
    except Exception as 오류:
        _알려(f"윤곽 세우기 실패({오류}).")
        return None


# ---------------------------------------------------------------- 모형 치수
def 모형치수(실제mm, 축척, 최소=1.2):
    """실제 치수를 축척(100 또는 1/100)으로 줄인 값. 최소보다 얇아지면 최소로 올리고 알린다."""
    비율 = 축척 if 축척 < 1 else 1 / 축척
    값 = 실제mm * 비율
    if 값 < 최소:
        _알려(f"실제 {실제mm:g}mm → 1:{round(1 / 비율):g} 모형 {값:.2f}mm → {최소:g}mm로 보강(출력에 필요한 최소 두께).")
        return 최소
    return 값


# ---------------------------------------------------------------- 주차 배치
def 주차배치(대지가로, 대지세로, 칸폭=None, 칸길이=None, 차로=6000, 가로지르는차로=2):
    """네모 대지(실제 mm)에 직각 주차 칸을 채운 배치. model.py의 plan()이 이것을 돌려주면 build 때 배치도가 나온다.
    칸 치수는 규격 사전 '주차칸 일반형'에서 읽는다. 차로 6000은 흔한 값(현행 조문 확인). 왼쪽 아래가 (0, 0)."""
    칸폭 = 칸폭 or _찾기("주차칸", "일반형 폭")
    칸길이 = 칸길이 or _찾기("주차칸", "일반형 길이")
    결과 = {"종류": "주차장", "대지": (대지가로, 대지세로), "칸폭": 칸폭, "칸길이": 칸길이, "차로": 차로,
          "묶음": [], "차로들": [], "줄수": 0, "한줄칸수": 0, "대수": 0}
    if 칸폭 and 칸길이:
        모듈 = 2 * 칸길이 + 차로  # 줄 + 차로 + 줄

        def 짜기(차로먼저):  # 아래부터 쌓는다. 모든 줄은 차로 하나와 맞닿는다
            줄, 가로차로, y = [], [], 0
            if 차로먼저:  # 차로, (줄·줄·차로)…, 맨 위 한 줄
                가로차로.append(0)
                y = 차로
                while y + 모듈 + 칸길이 <= 대지세로:
                    줄 += [y, y + 칸길이]
                    가로차로.append(y + 2 * 칸길이)
                    y += 모듈
                if y + 칸길이 <= 대지세로:
                    줄.append(y)
            else:  # (줄·차로·줄)…, 남으면 줄·차로
                while y + 모듈 <= 대지세로:
                    줄 += [y, y + 칸길이 + 차로]
                    가로차로.append(y + 칸길이)
                    y += 모듈
                if y + 칸길이 + 차로 <= 대지세로:
                    줄.append(y)
                    가로차로.append(y + 칸길이)
            return 줄, 가로차로

        줄, 가로차로 = max(짜기(True), 짜기(False), key=lambda 안: len(안[0]))  # 줄이 많은 쪽, 같으면 차로 먼저
        구간수 = 가로지르는차로 + 1
        구간길이 = (대지가로 - (구간수 + 1) * 차로) / 구간수
        칸수 = int(구간길이 // 칸폭) if 구간길이 > 0 else 0
        if not 줄 or 칸수 < 1:
            _알려(f"주차 배치: 대지 {대지가로 / 1000:g}m × {대지세로 / 1000:g}m가 작아 칸을 놓지 못했습니다(0대).")
        else:
            여유 = (구간길이 - 칸수 * 칸폭) / 2
            시작 = [차로 + i * (구간길이 + 차로) for i in range(구간수)]
            결과["차로들"] = [(0, y, 대지가로, 차로) for y in 가로차로]
            결과["차로들"] += [(x - 차로, 0, 차로, 대지세로) for x in 시작 + [대지가로]]
            결과["묶음"] = [(x + 여유, 아래, 칸폭, 칸길이, 칸수) for 아래 in 줄 for x in 시작]
            결과.update({"줄수": len(줄), "한줄칸수": 구간수 * 칸수, "대수": len(줄) * 구간수 * 칸수})
    결과["제목"] = f"주차장 배치도 (참고용) — 약 {결과['대수']:,}대"
    결과["설명"] = (f"대지 {대지가로 / 1000:g}m × {대지세로 / 1000:g}m (약 {대지가로 * 대지세로 / 1e6:,.0f}㎡) · "
                + (f"주차칸 {칸폭 / 1000:g}×{칸길이 / 1000:g}m · " if 칸폭 and 칸길이 else "")
                + f"차로 {차로 / 1000:g}m · {결과['줄수']}줄 × 한 줄 {결과['한줄칸수']}칸")
    return 결과


# ---------------------------------------------------------------- 겹침 확인
def 겹침확인(부품들, 틈=0.3):
    """{"이름": 모양}에서 서로 파고든 쌍(겹친 부피)과 틈이 모자란 쌍(거리) 문장 list. 문제없으면 []."""
    결과 = []
    이름들 = list(부품들)
    for i, a in enumerate(이름들):
        for b in 이름들[i + 1:]:
            try:
                겹침 = (부품들[a] & 부품들[b])
                부피 = 겹침.volume if 겹침 is not None else 0
                if 부피 > 0.01:
                    결과.append(f"'{a}'와 '{b}'가 {부피:.1f} mm³ 파고들었습니다.")
                    continue
                거리 = 부품들[a].distance_to(부품들[b])
                if 거리 < 틈:
                    결과.append(f"'{a}'와 '{b}' 사이 틈이 {거리:.2f}mm로 {틈}mm보다 모자랍니다(끼워 맞춤이면 출력 뒤 안 움직일 수 있음).")
            except Exception as 오류:
                결과.append(f"'{a}'와 '{b}' 겹침을 확인하지 못했습니다({오류}).")
    return 결과


# ---------------------------------------------------------------- build 연결
def _내보내기(모양, 목적):
    """영문 임시 폴더에 쓰고 한글 경로로 옮긴다."""
    with tempfile.TemporaryDirectory() as 임시:
        export_stl(모양, str(Path(임시) / "x.stl"))
        shutil.move(str(Path(임시) / "x.stl"), str(목적))


def build_hook(out, shape, module, info):
    """kcad build 끝에 불린다. 부품별 STL·나눈 조각·겹침 결과를 만들고 알림 줄(list)을 돌려준다."""
    줄 = []
    try:
        out = Path(out)
        부품함수 = module.get("parts")
        부품들 = {}
        if callable(부품함수):
            try:
                부품들 = dict(부품함수())
            except Exception as 오류:
                _알려(f"parts() 실행 실패({오류}). 부품별 파일은 건너뜁니다.")
        for 이름, 부품 in 부품들.items():
            try:
                _내보내기(부품, out / f"부품_{이름}.stl")
            except Exception as 오류:
                _알려(f"부품 '{이름}' 저장 실패({오류}).")
        if 부품들:
            줄.append(f"부품 {len(부품들)}개를 부품_이름.stl로 저장했습니다.")
            문제 = 겹침확인(부품들)
            줄 += 문제 or ["부품끼리 겹치거나 틈이 모자란 곳이 없습니다."]
            info["겹침"] = 문제

        분할 = module.get("SPLIT")
        if 분할:
            판 = tuple(분할) if isinstance(분할, (tuple, list)) else 기본판
            크기 = shape.bounding_box().size
            if any(c > p for c, p in zip((크기.X, 크기.Y, 크기.Z), 판)):
                조각 = 나누기(shape, 판)
                for n, 한 in enumerate(조각, 1):
                    _내보내기(한, out / f"조각_{n}.stl")
                if 나누기핀:
                    _내보내기(나누기핀[0], out / "핀.stl")
                줄.append(f"판 {판}보다 커서 {len(조각)}조각(조각_1.stl…)과 핀.stl(핀 {len(나누기핀)}개 뽑기)을 냈습니다.")
                info["조각파일"] = len(조각)
            else:
                줄.append("SPLIT이 켜져 있지만 물건이 판에 들어가 나누지 않았습니다.")
    except Exception as 오류:
        _알려(f"도우미 build_hook 실패({오류}).")
    줄 += list(알림)
    if 알림:
        info["알림"] = list(알림)
    알림.clear()
    return 줄
