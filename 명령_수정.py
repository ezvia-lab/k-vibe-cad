"""이미 있는 물건을 고치는 명령 모음: 숫자만 바꾸기, 크기별 묶음, 목표에 맞춰 찾기, 겹쳐 비교, 구멍 고치기,
레이저용 점검, 돌아가는 나사, 틈 시험판, 분해도. 계산·점검은 참고용이며 안전을 보증하지 않는다."""
import ast
import csv
import difflib
import itertools
import json
import math
import re
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

import kcad

MAX_VARIANTS = 30
FIT_WORDS = {"헐겁게": 0.4, "헐렁하게": 0.4, "부드럽게": 0.4, "보통": 0.3, "기본": 0.3, "꼭맞게": 0.2, "꼭": 0.2,
             "빡빡하게": 0.15, "뻑뻑하게": 0.15, "압입": 0.1}  # 한쪽 면 틈(mm). clearance 표와 같은 범위


# ------------------------------------------------------------------ 값 읽기
def _단위():
    from 명령_건축 import UNIT_WORDS
    try:
        from 명령_캐드 import UNITS
    except ImportError:
        UNITS = {}
    return {**{k: v for k, v in UNITS.items()}, **{k: v[1] for k, v in UNIT_WORDS.items()}, '"': 25.4}


def 값읽기(글, 지금=None):
    """'5' '3인치' '+10' '-2mm' '80%' '+10%' → 숫자(mm). +·-로 시작하면 지금 값에서 더하고 뺀다. '=-5'는 음수 그대로."""
    말 = str(글).strip().replace(",", "").replace(" ", "")
    그대로 = 말.startswith("=")
    m = re.fullmatch(r"([+-]?)(\d+(?:\.\d+)?|\.\d+)(.*)", 말.lstrip("="))
    if not m:
        raise ValueError(f"'{글}'은(는) 숫자로 읽을 수 없습니다.")
    부호, 수, 단위 = m[1], float(m[2]), m[3].lower()
    if 단위 in ("%", "퍼센트"):
        if 지금 is None:
            raise ValueError(f"'{글}': 지금 값이 없어 비율로 바꿀 수 없습니다.")
        return 지금 * ((1 + 수 / 100) if 부호 == "+" else (1 - 수 / 100) if 부호 == "-" else 수 / 100)
    배 = 1.0
    if 단위:
        표 = _단위()
        if 단위 not in 표:
            raise ValueError(f"'{글}': 모르는 단위 '{단위}'입니다. mm·cm·m·인치·피트·자·치를 쓸 수 있습니다.")
        배 = 표[단위]
    수 *= 배
    if 부호 and not 그대로 and 지금 is not None:
        return 지금 + (수 if 부호 == "+" else -수)
    return -수 if 부호 == "-" else 수


def _깔끔(값, 지금):
    """0.30000000004 같은 꼬리를 자르고, 개수처럼 정수였던 값은 정수로."""
    값 = round(값, 3)
    return int(값) if 값 == int(값) and isinstance(지금, int) else 값


def _이름찾기(말, params):
    """치수 이름. 띄어쓰기는 무시하고, 하나로 좁혀지면 줄여 말해도 된다."""
    납작 = {k.replace(" ", ""): k for k in params}
    말 = 말.strip().replace(" ", "")
    if 말 in 납작:
        return 납작[말]
    담은 = [v for k, v in 납작.items() if 말 and 말 in k]
    if len(담은) == 1:
        return 담은[0]
    if len(담은) > 1:
        raise ValueError(f"'{말}'이(가) 들어간 치수가 여럿입니다: {', '.join(담은)}. 정확한 이름을 적어 주세요.")
    비슷 = difflib.get_close_matches(말, 납작, 1, 0.5)
    raise ValueError(f"'{말}' 치수가 없습니다." + (f" 혹시 '{납작[비슷[0]]}'인가요?" if 비슷 else "") + f" 있는 치수: {', '.join(params)}")


def _params(source):
    for n in ast.parse(source).body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "PARAMS" for t in n.targets):
            return ast.literal_eval(n.value)
    raise ValueError("model.py에 PARAMS = {...}가 없습니다.")


def 바꿀값(source, 말들):
    """['두께=5', '틈=빡빡하게'] → ({이름: 새 값}, {이름: 옛 값})."""
    params, 새, 옛 = _params(source), {}, {}
    for 말 in 말들:
        이름, 등호, 글 = 말.partition("=")
        if not 등호 or not 글.strip():
            raise ValueError(f"'{말}': '두께=5'처럼 이름=값으로 적어 주세요.")
        이름 = _이름찾기(이름, params)
        지금 = params[이름]
        if isinstance(지금, bool) or not isinstance(지금, (int, float, str)):
            raise ValueError(f"'{이름}'은(는) 숫자 하나가 아니라서 이 명령으로 못 바꿉니다. model.py를 고쳐 주세요.")
        if isinstance(지금, str):
            값 = 글
        elif 글.replace(" ", "") in FIT_WORDS:
            if "틈" not in 이름 and "여유" not in 이름:
                raise ValueError(f"'{글}'은(는) 틈·여유 치수에만 쓸 수 있습니다('{이름}').")
            값 = FIT_WORDS[글.replace(" ", "")]
        else:
            값 = _깔끔(값읽기(글, 지금), 지금)
        if isinstance(지금, (int, float)) and 지금 > 0 and 값 < 0:
            raise ValueError(f"'{이름}'이(가) {값:g}mm로 음수가 됩니다. 지금 값은 {지금:g}mm입니다.")
        새[이름], 옛[이름] = 값, 지금
    return 새, 옛


def _작업폴더(name):
    """고쳐도 되는 폴더. 예제는 projects/로 베껴서 고친다."""
    path = kcad.project(name)
    if path.parent != kcad.PROJECTS:
        새 = kcad.PROJECTS / path.name
        shutil.copytree(path, 새, ignore=shutil.ignore_patterns("versions", "__pycache__"))
        print(f"예제 '{path.name}'을(를) 내 작업으로 베껴서 고칩니다(예제는 그대로).")
        path = 새
    return path


def _고쳐짓기(path, source, 새source):
    """model.py를 바꿔 build. 안 만들어지면 원래대로 되돌린다."""
    model = path / "model.py"
    model.write_text(새source, encoding="utf-8", newline="\n")
    try:
        kcad.cmd_build(path.name)
    except BaseException as e:
        model.write_text(source, encoding="utf-8", newline="\n")
        이유 = e.code if isinstance(e, SystemExit) else f"{type(e).__name__}: {e}"
        sys.exit(f"그 값으로는 만들 수 없어 원래 값으로 되돌렸습니다. 이유: {이유}")


def 그물크기말(path, source, 말들):
    """받은 삼각형 모양: '높이=100' 같은 말을 '배율=…'로 바꾼다(모양이 찌그러지지 않게 전체를 같은 비율로)."""
    import 명령_그물 as 그물
    크기말 = [말 for 말 in 말들 if 말.partition("=")[0] in ("가로", "세로", "높이")]
    if not 크기말:
        return 말들
    if len(말들) > 1:
        sys.exit("받은 3D 파일은 비율을 지키며 크기를 바꾸니 가로·세로·높이 가운데 하나만 적어 주세요.")
    k, _, v = 크기말[0].partition("=")
    V = 그물.그물모양(path, source)[0].reshape(-1, 3)
    지금 = float((V.max(0) - V.min(0))["가로 세로 높이".split().index(k)])
    try:
        새 = 값읽기(v, 지금)
    except ValueError as e:
        sys.exit(str(e))
    if not 0 < 새 < 100000:
        sys.exit(f"{k}은(는) 0보다 커야 합니다.")
    배율 = float(그물._값(그물.그물model(source, path), "PARAMS", {}).get("배율", 1.0))
    print(f"{k} {지금:.1f} → {새:.1f}mm (전체를 같은 비율로 {새 / 지금:.3g}배)")
    return (f"배율={round(배율 * 새 / 지금, 6)}",)


def cmd_set(name, *말들):
    """set 이름 두께=5 가로=3인치 … — 치수만 바꿔 다시 만든다."""
    path = kcad.project(name)
    source = (path / "model.py").read_text(encoding="utf-8")
    import 명령_그물 as 그물
    글 = source
    if 그물.그물인가(path, source):
        글, 말들 = 그물.그물model(source, path), 그물크기말(path, source, 말들)
    if not 말들:
        print(f"{name}에서 바꿀 수 있는 치수")
        for k, v in _params(글).items():
            print(f"- {k}: {v}")
        if 글 is not source or 그물.그물인가(path, source):
            print("- 가로·세로·높이: set 이름 높이=100처럼 하나를 적으면 비율을 지키며 전체가 그 크기로 바뀝니다")
        return
    try:
        새, 옛 = 바꿀값(글, 말들)
        새source = kcad.set_params(글, 새)
    except ValueError as e:
        sys.exit(str(e))
    if 새source == 글:
        return print("이미 그 값입니다. 바뀐 것이 없습니다.")
    path = _작업폴더(name)
    if not kcad.versions(path):  # 견줄 앞 버전이 있어야 바뀐 곳을 보여 줄 수 있다
        kcad.cmd_build(path.name)
    _고쳐짓기(path, source, 새source)
    print("바꾼 치수: " + ", ".join(f"{k} {옛[k]} → {새[k]}" for k in 새))
    if re.search(r"^원하는크기\s*=", source, re.M):
        print("알림: model.py의 '원하는크기'는 처음 요청 값 그대로입니다. 전체 크기를 일부러 바꿨다면 그 줄도 고쳐야 check가 맞게 나옵니다.")
    try:
        cmd_compare(path.name)
    except (Exception, SystemExit) as e:
        print(f"(겹쳐 보기 그림은 만들지 못했습니다: {e})")


# ------------------------------------------------------------------ 크기별 묶음
def _짓기(path, source):
    """바꾼 model.py를 임시 파일로 돌려 (모양, 모듈)을 돌려준다. 원래 model.py는 건드리지 않는다."""
    임시 = path / "_임시_변형.py"
    try:
        임시.write_text(source, encoding="utf-8", newline="\n")
        module = runpy.run_path(str(임시))
        shape = module["build"]()
    finally:
        임시.unlink(missing_ok=True)
    valid = shape.is_valid() if callable(shape.is_valid) else shape.is_valid
    if not valid or shape.volume <= 0:
        raise ValueError("모양이 깨졌습니다")
    return shape, module


def _표읽기(파일):
    """첫 줄이 치수 이름인 CSV. '이름' 칸이 있으면 파일 이름으로 쓴다."""
    data = Path(파일).read_bytes()
    for 코드 in ("utf-8-sig", "cp949"):
        try:
            글 = data.decode(코드)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("치수표 글자를 읽지 못했습니다. 엑셀에서 'CSV UTF-8'로 저장해 주세요.")
    줄들 = []
    for 줄 in csv.DictReader(글.splitlines()):
        칸 = {str(k).strip(): str(v).strip() for k, v in 줄.items() if k and v and str(v).strip()}
        if 칸:
            줄들.append((칸.pop("이름", ""), [f"{k}={v}" for k, v in 칸.items()]))
    return 줄들


def cmd_variants(name, *말들):
    """variants 이름 가로=40,50,60 두께=3,4 | 치수표.csv — 크기별로 한꺼번에 만든다."""
    path = kcad.project(name)
    source = (path / "model.py").read_text(encoding="utf-8")
    if not 말들:
        return print("쓰는 법: variants 이름 가로=40,50,60 [두께=3,4]  또는  variants 이름 치수표.csv(첫 줄이 치수 이름)")
    try:
        if len(말들) == 1 and 말들[0].lower().endswith(".csv"):
            if not Path(말들[0]).is_file():
                sys.exit(f"치수표가 없습니다: {말들[0]}")
            일 = _표읽기(말들[0])
        else:
            묶음 = []
            for 말 in 말들:
                k, _, v = 말.partition("=")
                묶음.append([f"{k}={x}" for x in v.split(",") if x.strip()])
            일 = [("", list(한)) for 한 in itertools.product(*묶음)]
        if not 일:
            sys.exit("만들 크기가 없습니다.")
        if len(일) > MAX_VARIANTS:
            sys.exit(f"{len(일)}가지는 너무 많습니다. 한 번에 {MAX_VARIANTS}가지까지 만듭니다.")
        값들 = [(제목, 바꿀값(source, 한)[0]) for 제목, 한 in 일]  # 하나라도 틀리면 만들기 전에 알린다
    except ValueError as e:
        sys.exit(str(e))
    path = _작업폴더(name)
    out = path / "크기별"
    if out.exists():
        shutil.rmtree(out)  # 이 명령이 만든 폴더만 비운다
    out.mkdir()
    from build123d import export_step, export_stl
    표, 쓴이름 = [], set()
    for n, (제목, 값) in enumerate(값들, 1):
        이름 = 제목 or "_".join(f"{k}{v:g}" if isinstance(v, (int, float)) else f"{k}{v}" for k, v in 값.items())
        이름 = re.sub(r'[\\/:*?"<>|\s]+', "_", 이름)[:60]
        if 이름 in 쓴이름:
            이름 = f"{이름}_{n}"
        쓴이름.add(이름)
        줄 = {"이름": 이름, **값}
        try:
            shape, module = _짓기(path, kcad.set_params(source, 값))
            with tempfile.TemporaryDirectory() as tmp:
                for 끝, 쓰기 in (("stl", export_stl), ("step", export_step)):
                    쓰기(shape, str(Path(tmp) / f"x.{끝}"))
                    shutil.move(str(Path(tmp) / f"x.{끝}"), str(out / f"{이름}.{끝}"))
            s = shape.bounding_box().size
            얇음 = kcad.wall_line(out / f"{이름}.stl")
            줄 |= {"가로_mm": round(s.X, 1), "세로_mm": round(s.Y, 1), "높이_mm": round(s.Z, 1),
                  "최대무게_g": round(shape.volume / 1000 * kcad.PLA_DENSITY, 1), "조각수": len(shape.solids()), "결과": 얇음}
        except Exception as e:
            줄["결과"] = f"만들지 못함({e})"
        표.append(줄)
    칸 = list(dict.fromkeys(k for 줄 in 표 for k in 줄 if k != "결과")) + ["결과"]
    with open(out / "크기표.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, 칸)
        w.writeheader()
        w.writerows(표)
    된것 = [z for z in 표 if "가로_mm" in z]
    for z in 표:
        if z in 된것:
            print(f"- {z['이름']}: {z['가로_mm']} x {z['세로_mm']} x {z['높이_mm']} mm, 최대 {z['최대무게_g']} g"
                  + (f", 조각 {z['조각수']}개" if z["조각수"] != 1 else "") + ("" if "찾지 못했" in z["결과"] else f" / {z['결과']}"))
        else:
            print(f"- {z['이름']}: {z['결과']}")
    print(f"{len(표)}가지 중 {len(된것)}가지를 만들었습니다: {out} (STL·STEP·크기표.csv)")


# ------------------------------------------------------------------ 목표에 맞는 치수 찾기
GOALS = {"무게": "g(속을 꽉 채운 무게)", "부피": "cm³", "가로": "mm", "세로": "mm", "높이": "mm", "여유": "배"}


def _찾기(재기, 처음, 목표, 단계=0.1):
    """재기(x)가 목표가 되는 x. 처음 값 둘레에서 부호가 바뀌는 곳을 찾아 반씩 좁힌다. 못 찾으면 None."""
    잰값 = {}

    def 차이(x):
        x = round(x, 4)
        if x not in 잰값:
            try:
                잰값[x] = 재기(x) - 목표
            except Exception:
                잰값[x] = None
        return 잰값[x]

    기준 = 차이(처음)
    if 기준 is None:
        return None
    if 기준 == 0:
        return 처음
    아래 = 위 = 처음
    짝 = None
    for 배 in (1.15, 1.4, 1.8, 2.5, 4):
        for 새, 안 in ((처음 * 배, 위), (처음 / 배, 아래)):
            d = 차이(새)
            if d is not None and (d > 0) != (기준 > 0):
                짝 = (안, 새)
                break
        if 짝:
            break
        위 = 처음 * 배 if 차이(처음 * 배) is not None else 위
        아래 = 처음 / 배 if 차이(처음 / 배) is not None else 아래
    if not 짝:
        return None
    a, b = 짝
    while abs(b - a) > 단계 / 4:
        m = (a + b) / 2
        d = 차이(m)
        if d is None:
            return None
        if (d > 0) == (차이(a) > 0):
            a = m
        else:
            b = m
    return (a + b) / 2


def cmd_goal(name="", 치수="", 목표="", *나머지):
    """goal 이름 두께 여유=2 [PETG] [적용] — 목표가 되는 치수를 거꾸로 찾는다."""
    if "=" in 치수 and "=" not in 목표:  # "goal 이름 무게=60"처럼 바꿀 치수를 빼고 말하면 두께로 찾는다
        나머지 = ((목표,) if 목표 else ()) + 나머지
        치수, 목표 = "두께", 치수
    무엇, 등호, 글 = 목표.partition("=")
    if not 등호 or 무엇 not in GOALS:
        return print("쓰는 법: goal 이름 두께 여유=2 [PLA|PETG|ABS] [적용]\n목표로 쓸 수 있는 것: "
                     + ", ".join(f"{k}({v})" for k, v in GOALS.items()))
    path = kcad.project(name)
    source = (path / "model.py").read_text(encoding="utf-8")
    try:
        params = _params(source)
        치수 = _이름찾기(치수, params)
        값 = 값읽기(글.rstrip("배gG그램") if 무엇 in ("여유", "무게") else 글)
    except ValueError as e:
        sys.exit(str(e))
    지금 = params[치수]
    if isinstance(지금, bool) or not isinstance(지금, (int, float)) or 지금 <= 0:
        sys.exit(f"'{치수}'은(는) 0보다 큰 숫자 치수가 아니라 찾을 수 없습니다.")
    재료 = next((m for m in 나머지 if m in kcad.ALLOWED), "PLA")
    if 무엇 == "여유":
        module = runpy.run_path(str(path / "model.py"))
        arm = module.get("ARM")
        if not arm or not arm.get("kg"):
            sys.exit("여유를 계산하려면 model.py에 ARM(힘을 받는 자리)과 걸 무게 \"kg\"이 있어야 합니다.")

        def 재기(x):  # ARM이 "두께"처럼 이름이든 PARAMS["두께"]든 따라가게 model.py를 새 값으로 다시 읽는다
            칸 = {"__name__": "model", "__file__": str(path / "model.py")}
            exec(compile(kcad.set_params(source, {치수: x}), "model.py", "exec"), 칸)
            팔, _ = kcad.arm_values(칸["ARM"], 칸["PARAMS"])
            return kcad.holding_limit(팔)[재료] / 팔["kg"]

        if abs(재기(지금) - 재기(지금 * 1.3)) < 1e-9:
            sys.exit(f"ARM이 '{치수}' 값을 따라가지 않아 여유가 바뀌지 않습니다. ARM에 \"두께\": \"{치수}\"처럼 이름으로 적어 주세요.")
    else:
        def 재기(x):
            shape, _ = _짓기(path, kcad.set_params(source, {치수: float(x)}))
            s = shape.bounding_box().size
            return {"무게": shape.volume / 1000 * kcad.PLA_DENSITY, "부피": shape.volume / 1000,
                    "가로": s.X, "세로": s.Y, "높이": s.Z}[무엇]
    try:
        처음값 = 재기(지금)
    except Exception as e:
        sys.exit(f"지금 치수로도 계산되지 않습니다: {e}")
    if 무엇 == "여유" and 처음값 >= 값:  # 이미 넉넉한데 얇게 깎으라고 권하지 않는다
        return print(f"지금 {치수} {지금:g}mm로 이미 여유({재료}) {처음값:.2f}배라 목표 {값:g}배를 넘습니다. 그대로 두면 됩니다. "
                     f"일부러 줄이려면 set {name} {치수}=값\n보 공식으로 어림한 값입니다. {kcad.REFERENCE_ONLY}")
    답 = _찾기(재기, 지금, 값)
    이름 = 무엇 + (f"({재료})" if 무엇 == "여유" else "")
    if 답 is None:
        sys.exit(f"{치수}을(를) {지금 / 4:g}~{지금 * 4:g}mm에서 바꿔 봐도 {이름} {값:g}이(가) 되지 않습니다(지금 {처음값:.2f}). 다른 치수로 해 보세요.")
    답 = math.ceil(답 * 10 - 0.01) / 10 if 무엇 == "여유" else round(답, 1)  # 여유는 모자라지 않게 올림
    print(f"{치수}: {지금:g} → {답:g}mm 이면 {이름} {처음값:.2f} → {재기(답):.2f} {GOALS[무엇].split('(')[0]} (목표 {값:g})")
    if 무엇 == "여유":
        print("보 공식으로 어림한 값입니다. " + kcad.REFERENCE_ONLY)
    if "적용" in 나머지:
        cmd_set(name, f"{치수}={답}")
    else:
        print(f"이대로 하려면: goal {name} {치수} {목표} {재료 + ' ' if 무엇 == '여유' else ''}적용")


# ------------------------------------------------------------------ 겹쳐 비교
def _선묶음(shape, 가운데):
    """세 방향에서 보이는 선. 두 버전을 같은 자리에 놓으려고 첫 모양의 가운데를 기준으로 옮긴다."""
    c = shape.bounding_box().center()
    d = (c.X - 가운데.X, c.Y - 가운데.Y, c.Z - 가운데.Z)
    옮김 = {"정면": (d[0], d[2]), "우측면": (d[1], d[2]), "윗면": (d[0], d[1])}
    return {k: [[(x + 옮김[k][0], y + 옮김[k][1]) for x, y in 점] for 종류, 점 in 선 if 종류 == "보임"]
            for k, (선, _, _) in kcad.views_of(shape).items()}


def _열쇠(점):
    a = tuple((round(x, 1) + 0.0, round(y, 1) + 0.0) for x, y in (점[0], 점[len(점) // 2], 점[-1]))
    return min(a, a[::-1])


def 겹친그림(옛, 새, 제목, 크기글):
    """그대로인 선은 회색, 없어진 선은 빨간 점선, 새 선은 파랑."""
    from html import escape
    a = 옛.bounding_box().center()
    선a, 선b = _선묶음(옛, a), _선묶음(새, a)
    칸, 왼, 높 = [], 0.0, 0.0
    전체 = max(max(abs(v) for 묶 in (선a, 선b) for 선 in 묶.values() for 점 in 선 for q in 점 for v in q), 1)
    글 = 전체 / 11
    for k in ("정면", "우측면", "윗면"):
        점들 = [q for 묶 in (선a, 선b) for 점 in 묶[k] for q in 점]
        x0, x1 = min(p[0] for p in 점들), max(p[0] for p in 점들)
        y0, y1 = min(p[1] for p in 점들), max(p[1] for p in 점들)
        칸.append((k, x0, x1, y0, y1, 왼))
        왼 += max(x1 - x0, 글 * 5) + 글 * 2
        높 = max(높, y1 - y0)
    몸 = []
    for k, x0, x1, y0, y1, 자리 in 칸:
        앞, 뒤 = {_열쇠(p) for p in 선a[k]}, {_열쇠(p) for p in 선b[k]}
        몸.append(f'<text x="{자리 + 글:.2f}" y="{글 * 3.2:.2f}" font-size="{글:.2f}" fill="#475569">{k}</text>')
        for 선, 다른, 꼴 in ((선b[k], 앞, None), (선a[k], 뒤, 'stroke="#dc2626" stroke-dasharray="{0:.2f} {1:.2f}"'.format(글 * .4, 글 * .25)),
                           (선b[k], 앞, 'stroke="#1d4ed8"')):
            for 점 in 선:
                같음 = _열쇠(점) in 다른
                if 같음 != (꼴 is None):
                    continue
                좌표 = " ".join(f"{x - x0 + 자리 + 글:.2f},{y1 - y + 글 * 4:.2f}" for x, y in 점)
                몸.append(f'<polyline points="{좌표}" {꼴 or "stroke=\"#94a3b8\""}/>')
    폭, 키 = 왼 + 글, 높 + 글 * 8
    범례 = "".join(f'<tspan fill="{색}" dx="{글:.2f}">{말}</tspan>' for 색, 말 in (("#94a3b8", "― 그대로"), ("#dc2626", "- - 없어진 선"), ("#1d4ed8", "― 새로 생긴 선")))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {폭:.2f} {키:.2f}" width="1000" font-family="Malgun Gothic,sans-serif">'
            f'<rect width="100%" height="100%" fill="#fff"/><text x="{글:.2f}" y="{글 * 1.6:.2f}" font-size="{글 * 1.1:.2f}" font-weight="700" fill="#17212b">{escape(제목)}</text>'
            f'<g fill="none" stroke-width="1.6" stroke-linecap="round" vector-effect="non-scaling-stroke">'
            + "".join(m.replace("/>", ' vector-effect="non-scaling-stroke"/>') for m in 몸 if m.startswith("<poly")) + "</g>"
            + "".join(m for m in 몸 if m.startswith("<text"))
            + f'<text x="0" y="{높 + 글 * 5.6:.2f}" font-size="{글 * .85:.2f}">{범례}</text>'
            f'<text x="{글:.2f}" y="{높 + 글 * 7:.2f}" font-size="{글 * .85:.2f}" fill="#17212b">{escape(크기글)}</text></svg>')


def 그물비교(path, a, b):
    """받은 삼각형 모양 두 버전을 같은 배율로 나란히 찍는다(윗줄 고치기 전, 아랫줄 고친 뒤)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    import 명령_그물 as 그물
    import 명령_받기 as 받기
    from 명령_출력 import 삼각형읽기
    g, 칸 = 받기._그림(), 360
    모양 = [np.asarray(삼각형읽기(path / "versions" / v / "model.stl"), float).reshape(-1, 3, 3) for v in (a, b)]
    판 = Image.new("RGB", (칸 * 3, (칸 + 30) * 2), "white")
    펜 = ImageDraw.Draw(판)
    try:
        글꼴 = ImageFont.truetype("malgun.ttf", 17)
    except OSError:
        글꼴 = ImageFont.load_default()
    with tempfile.TemporaryDirectory() as tmp:
        for 줄, (V, v, 색) in enumerate(zip(모양, (a, b), ("회색", "민트"))):
            for 열, 보기 in enumerate(("앞", "뒤", "비스듬히")):
                한장 = Path(tmp) / f"{줄}{열}.png"
                g.찍기(V, 한장, g.VIEWS[보기], g.COLORS.get(색, g.COLORS["민트"]), 칸, 칸)
                with Image.open(한장) as 그림:
                    판.paste(그림.convert("RGB"), (열 * 칸, 줄 * (칸 + 30) + 30))
            크기 = " x ".join(f"{x:.1f}" for x in np.ptp(V.reshape(-1, 3), axis=0))
            펜.text((8, 줄 * (칸 + 30) + 5), f"{'고치기 전' if not 줄 else '고친 뒤'} {v}   {크기} mm", fill="black", font=글꼴)
    file = path / "versions" / b / f"비교_{a}.png"
    판.save(file)
    양 = [abs(그물.부피(V)) / 1000 for V in 모양]
    print(f"{a} → {b}: 부피 {양[0]:.1f} → {양[1]:.1f} cm³. 전후 사진: {file}")


def cmd_compare(name, a="", b="", *_):
    """compare 이름 [v1 v2] — 두 버전을 겹쳐 그린다."""
    from build123d import import_step
    path = kcad.project(name)
    이름들 = [d.name for d in kcad.versions(path)]
    if len(이름들) < 2:
        sys.exit("비교하려면 버전이 2개 이상 있어야 합니다.")
    a, b = (a, b) if a and b else (a, 이름들[-1]) if a else 이름들[-2:]
    if a not in 이름들 or b not in 이름들:
        sys.exit(f"버전을 찾을 수 없습니다. 있는 버전: {', '.join(이름들)}")
    if not all((path / "versions" / v / "model.step").exists() for v in (a, b)):  # 받은 삼각형 모양
        return 그물비교(path, a, b)
    옛, 새 = (import_step(str(path / "versions" / v / "model.step")) for v in (a, b))
    크기 = [" x ".join(f"{v:.1f}" for v in (s.X, s.Y, s.Z)) for s in (옛.bounding_box().size, 새.bounding_box().size)]
    크기글 = f"전체 크기 {크기[0]} → {크기[1]} mm" if 크기[0] != 크기[1] else f"전체 크기 {크기[0]} mm (그대로)"
    file = path / "versions" / b / f"비교_{a}.svg"
    file.write_text(겹친그림(옛, 새, f"{path.name}  {a} → {b}", 크기글), encoding="utf-8")
    try:
        부피 = [abs(getattr(x - y, "volume", 0) or 0) / 1000 for x, y in ((새, 옛), (옛, 새))]
        print(f"{a} → {b}: 살이 붙은 곳 {부피[0]:.2f} cm³, 깎인 곳 {부피[1]:.2f} cm³. {크기글}")
    except Exception:
        print(f"{a} → {b}: {크기글}")
    print(f"겹쳐 본 그림: {file} (회색 그대로, 빨강 없어진 선, 파랑 새 선)")


# ------------------------------------------------------------------ 구멍 고치기
_표시 = "# --- 구멍 고치기: holes 명령이 넣은 줄 ---"


def _구멍넣기(source, 일들):
    """model.py 끝에 구멍 고치는 줄을 넣거나, 이미 있으면 목록에 더한다."""
    m = re.search(re.escape(_표시) + r".*?구멍수정 = (\[.*?\n\])", source, re.S)
    목록 = ast.literal_eval(m[1]) if m else []
    글 = "[\n" + "".join(f"    {한!r},\n" for 한 in 목록 + 일들) + "]"
    if m:
        return source[:m.start(1)] + 글 + source[m.end(1):]
    return (source.rstrip("\n") + f"\n\n\n{_표시}\nfrom 도우미 import 구멍고치기\n\n구멍수정 = {글}\n_고치기전 = build\n\n\n"
            "def build():\n    return 구멍고치기(_고치기전(), 구멍수정)\n")


def cmd_holes(name="", *말들):
    """holes 이름 → 구멍 목록 / holes 이름 2 지름=5 | 막기 | 자리=10,20 — 구멍만 골라 고친다."""
    from 명령_건축 import holes_of
    if not name:
        return print("쓰는 법: holes 이름 [번호|모두|지름3.2] [지름=5 | 막기 | 자리=10,20]")
    path = kcad.project(name)
    source = (path / "model.py").read_text(encoding="utf-8")
    import 명령_그물 as 그물
    받은그물 = 그물.그물인가(path, source)

    def 찾기():
        if 받은그물:  # 속 비우기·글자는 빼고 본다(글자 획·물빠짐을 구멍으로 세지 않게)
            return 그물.구멍찾기(그물.그물모양(path, 고르기=lambda 일: 일["일"] in ("구멍바꾸기", "새구멍", "깎기"))[0])
        return holes_of(runpy.run_path(str(path / "model.py"))["build"]())
    구멍들 = 찾기()
    if not 구멍들:
        return print("고칠 수 있는 둥근 구멍을 찾지 못했습니다(비스듬한 구멍은 찾지 못합니다). 새로 뚫으려면 drill 이름 위 6처럼 하세요.")
    if not 말들:
        for n, h in enumerate(구멍들, 1):
            print(f"{n}. {h[0]} 지름 {h[1]:g}mm, 자리 ({h[2]:.1f}, {h[3]:.1f}), {'관통' if h.관통 else '막힘'} 깊이 {h[4]:.1f}mm")
        return print("고치기: holes 이름 번호 지름=5 / 막기 / 자리=10,20 (여러 개는 1,3 또는 '모두')")
    누구, 할일 = 말들[0], 말들[1:]
    try:
        if 누구 == "모두":
            고른 = 구멍들
        elif 누구.startswith("지름"):  # "지름3.2"인 구멍 전부
            d = 값읽기(누구[2:].lstrip("="))
            고른 = [h for h in 구멍들 if abs(h[1] - d) < 0.06]
        else:
            번호 = [int(x) for x in 누구.split(",")]
            if any(not 1 <= n <= len(구멍들) for n in 번호):
                sys.exit(f"구멍 번호는 1~{len(구멍들)}입니다.")
            고른 = [구멍들[n - 1] for n in 번호]
        if not 고른 or not 할일:
            sys.exit("고를 구멍이 없거나 할 일(지름=5, 막기, 자리=10,20)이 빠졌습니다.")
        일들 = []
        for h in 고른:
            일 = {"면": h[0], "자리": (round(h[2], 3), round(h[3], 3)), "지름": round(h[1], 3)}
            for 말 in 할일:
                k, _, v = 말.partition("=")
                if k == "막기":
                    일["새지름"] = 0
                elif k == "지름" and v:
                    일["새지름"] = round(값읽기(v, h[1]), 3)
                    if not 0 < 일["새지름"] < 10000:
                        raise ValueError("새 지름이 0보다 커야 합니다. 없애려면 '막기'라고 하세요.")
                elif k == "자리" and v.count(",") == 1:
                    if len(고른) > 1:
                        raise ValueError("자리는 구멍 하나씩만 옮길 수 있습니다.")
                    일["새자리"] = tuple(round(값읽기(x, 지금), 3) for x, 지금 in zip(v.split(","), (h[2], h[3])))
                else:
                    raise ValueError(f"'{말}': 지름=5, 막기, 자리=10,20 가운데 하나로 적어 주세요.")
            일들.append(일)
    except ValueError as e:
        sys.exit(str(e))
    path = _작업폴더(name)
    if not kcad.versions(path):
        kcad.cmd_build(path.name)
    if 받은그물:
        import 명령_심화 as 심화
        글 = 그물.그물model(source, path)
        배율 = float(그물._값(글, "PARAMS", {}).get("배율", 1.0))
        새일 = []
        for h, 일 in zip(고른, 일들):
            한 = {"일": "구멍바꾸기", "축": int(h.축), "자리": 일["자리"], "높이": [round(float(x), 3) for x in h.높이], "지름": 일["지름"], "배율": 배율}
            새일.append(한 | {k: 일[k] for k in ("새지름", "새자리") if k in 일})
        새일 = json.loads(json.dumps(새일, default=float))  # numpy 숫자를 보통 숫자로
        _고쳐짓기(path, source, 심화._덧넣기(글, 심화._덧목록(글) + 새일))
    else:
        _고쳐짓기(path, source, _구멍넣기(source, 일들))
    남은 = 찾기()
    print(f"구멍 {len(일들)}개를 고쳤습니다(전 {len(구멍들)}개 → 지금 {len(남은)}개): "
          + ", ".join(f"지름 {h[1]:g} {n}개" for h, n in _세기(남은)))
    cmd_compare(path.name)


def _세기(구멍들):
    표 = {}
    for h in 구멍들:
        표.setdefault(round(h[1], 2), [h, 0])[1] += 1
    return sorted(표.values(), key=lambda t: t[0][1])


# ------------------------------------------------------------------ 레이저용 점검
def _도막(e):
    """자르는 선 하나 → [(시작, 끝, 길이, 열쇠)]. 닫힌 도형은 시작·끝이 None. 글자처럼 자를 수 없는 것은 None."""
    from ezdxf import path as dxfpath
    종류 = e.dxftype()
    둥 = lambda p: (round(p[0], 2) + 0.0, round(p[1], 2) + 0.0)
    if 종류 == "CIRCLE":
        c, r = e.dxf.center, e.dxf.radius
        return [(None, None, 2 * math.pi * r, ("원", 둥(c), round(r, 2)))]
    if 종류 not in ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE"):
        return None
    p = dxfpath.make_path(e)
    if 종류 in ("LWPOLYLINE", "POLYLINE") and len(p) > 1:  # 낱선으로 풀어야 겹친 선이 보인다
        낱 = [조각 for 조각 in e.virtual_entities()]
        결과 = [x for 조각 in 낱 for x in (_도막(조각) or [])]
        return 결과
    점 = [(q.x, q.y) for q in p.flattening(0.01)]
    if len(점) < 2:
        return []
    길이 = sum(math.dist(a, b) for a, b in zip(점, 점[1:]))
    닫힘 = 종류 != "LINE" and math.dist(점[0], 점[-1]) < 0.001 and 길이 > 0.01
    가운데 = ((점[0][0] + 점[-1][0]) / 2, (점[0][1] + 점[-1][1]) / 2)
    if len(점) > 2:  # 방향이 반대라도 같은 열쇠가 나오게 길이 절반 자리를 쓴다
        남은 = 길이 / 2
        for a, b in zip(점, 점[1:]):
            d = math.dist(a, b)
            if d >= 남은 and d > 0:
                가운데 = (a[0] + (b[0] - a[0]) * 남은 / d, a[1] + (b[1] - a[1]) * 남은 / d)
                break
            남은 -= d
    열쇠 = ("선", *sorted((둥(점[0]), 둥(점[-1]))), tuple(round(v, 1) + 0.0 for v in 가운데))
    return [(None if 닫힘 else 점[0], None if 닫힘 else 점[-1], 길이, 열쇠)]


def _속한선(선들, 칸):
    """곧은 선 [(시작, 끝)] 가운데 더 긴 선 위에 통째로 얹힌 것의 번호와, 일부만 겹친 곳의 수."""
    방향별 = {}
    for i, (a, b) in enumerate(선들):
        d = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
        if ux < -1e-6 or (abs(ux) <= 1e-6 and uy < 0):
            ux, uy = -ux, -uy
        t = sorted((a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy))
        방향별.setdefault((round(ux, 4) + 0.0, round(uy, 4) + 0.0), []).append((a[0] * uy - a[1] * ux, t[0], t[1], i))
    속함, 일부 = set(), 0
    for 줄 in 방향별.values():
        줄.sort()
        묶음 = [[줄[0]]]
        for x in 줄[1:]:
            묶음[-1].append(x) if x[0] - 묶음[-1][-1][0] <= 칸 else 묶음.append([x])
        for 한 in 묶음:
            끝 = -math.inf
            for _, t0, t1, i in sorted(한, key=lambda x: (round(x[1] / 칸), -x[2])):
                if t1 <= 끝 + 칸:
                    속함.add(i)
                elif t0 < 끝 - 칸:
                    일부 += 1
                끝 = max(끝, t1)
    return 속함, 일부


def _선위(p, a, b, 칸):
    """점 p가 곧은 선 a-b의 가운데쯤에 닿는지(선의 끝은 빼고). 옆 조각과 변을 같이 쓰는 도면은 열린 것이 아니다."""
    d = math.dist(a, b)
    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / d
    옆 = abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / d
    return 옆 <= 칸 and 칸 < t < d - 칸


def 레이저점검(msp, 배=1.0):
    """자를 선을 모아 문제를 센다. {겹침, 일부겹침, 열림: [자리], 짧음, 못자름: {종류: 수}, 길이_mm, 겹친도형: [entity]}."""
    본, 겹친도형, 못, 끝들, 짧, 곧은 = set(), [], {}, [], 0, []
    길이합 = 겹침 = 0
    for e in msp:
        도막 = _도막(e)
        if 도막 is None:
            못[e.dxftype()] = 못.get(e.dxftype(), 0) + 1
            continue
        새것 = 0
        for a, b, 길이, 열쇠 in 도막:
            if 길이 * 배 < 0.001:
                짧 += 1
                continue
            if 열쇠 in 본:
                겹침 += 1
                continue
            본.add(열쇠)
            새것 += 1
            길이합 += 길이 * 배
            짧 += 길이 * 배 < 0.1
            if a is not None and abs(math.dist(a, b) - 길이) < 1e-6:
                곧은.append((a, b, 길이, e))
            elif a is not None:
                끝들 += [a, b]
        if 도막 and not 새것:
            겹친도형.append(e)
    속함, 일부 = _속한선([x[:2] for x in 곧은], 0.01 / 배)
    for i, (a, b, 길이, e) in enumerate(곧은):
        if i not in 속함:
            끝들 += [a, b]
            continue
        겹침 += 1
        길이합 -= 길이 * 배
        if e.dxftype() == "LINE":  # 이어 그린 선(폴리라인)의 한 도막은 통째로 지울 수 없어 알리기만 한다
            겹친도형.append(e)
    # 0.05mm 안에 있는 끝끼리는 이어진 것으로 본다. 짝이 없는 끝 = 열린 선
    칸 = 0.05 / 배
    자리 = {}
    for p in 끝들:
        자리.setdefault((round(p[0] / 칸), round(p[1] / 칸)), []).append(p)
    열림 = []
    for (i, j), 점들 in 자리.items():
        이웃 = sum(math.dist(점들[0], q) <= 칸 for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in 자리.get((i + di, j + dj), []))
        if 이웃 == 1 and not any(_선위(점들[0], a, b, 칸) for a, b, _, _ in 곧은):
            열림.append(점들[0])
    return {"겹침": 겹침, "일부겹침": 일부, "열림": 열림, "짧음": 짧, "못자름": 못, "길이_mm": 길이합, "겹친도형": 겹친도형, "선": len(본)}


def _붙이기(msp, 열림, 허용):
    """떨어진 끝이 허용 거리 안에 짝이 있으면 LINE 끝을 옮겨 붙인다. 붙인 수를 돌려준다."""
    붙임, 남은 = 0, list(열림)
    while 남은:
        p = 남은.pop()
        q = min(남은, key=lambda t: math.dist(p, t), default=None)
        if q is None or math.dist(p, q) > 허용:
            continue
        for e in msp.query("LINE"):
            for 끝 in ("start", "end"):
                t = getattr(e.dxf, 끝)
                if math.dist((t.x, t.y), p) < 1e-6:
                    setattr(e.dxf, 끝, (*q, t.z))
                    break
            else:
                continue
            붙임 += 1
            남은.remove(q)
            break
    return 붙임


def cmd_laser(file="", *말들):
    """laser 도면.dxf [고치기] [단위] — 레이저·CNC 업체가 되돌려 보내는 까닭을 미리 찾는다."""
    if not file:
        return print("쓰는 법: laser 도면.dxf [고치기] [mm|cm|인치]")
    f = Path(file)
    if f.suffix.lower() == ".dwg":
        return print("DWG는 바로 읽지 못합니다. 캐드에서 DXF로 저장해 받아 주세요.")
    if not f.is_file():
        return print(f"파일이 없습니다: {file}")
    import ezdxf
    from 명령_건축 import UNIT_WORDS, UNITS
    try:
        doc = ezdxf.readfile(str(f))
    except Exception as e:
        return print(f"DXF를 읽지 못했습니다(깨졌거나 DXF가 아닐 수 있음): {type(e).__name__}")
    단위, 배 = UNITS.get(doc.header.get("$INSUNITS", 0), (None, 1.0))
    for 말 in 말들:
        if 말.lower() in UNIT_WORDS:
            단위, 배 = UNIT_WORDS[말.lower()]
        elif 말 != "고치기":
            sys.exit(f"못 알아들은 말: {말} (쓰는 법: laser 도면.dxf [고치기] [mm|cm|인치])")
    msp = doc.modelspace()
    봄 = 레이저점검(msp, 배)
    print(f"{f.name}: 자를 선 {봄['선']}개, 자르는 길이 약 {봄['길이_mm'] / 1000:.2f} m (단위 {단위 or '적혀 있지 않아 mm로 가정, 확인 필요'})")
    문제 = []
    if 봄["열림"]:
        곳 = ", ".join(f"({x:.1f}, {y:.1f})" for x, y in 봄["열림"][:4])
        문제.append(f"이어지지 않은 끝 {len(봄['열림'])}곳: {곳}{' …' if len(봄['열림']) > 4 else ''}. 모양이 닫히지 않아 떨어져 나오지 않습니다(일부러 넣은 칼집이면 괜찮습니다).")
    if 봄["겹침"]:
        문제.append(f"다른 선 위에 겹친 선 {봄['겹침']}개: 같은 곳을 두 번 태우고 견적도 늘어납니다.")
    if 봄["일부겹침"]:
        문제.append(f"일부만 겹친 선 {봄['일부겹침']}곳: 겹친 만큼 두 번 탑니다. 캐드에서 한쪽 선을 줄여 주세요(고치기로는 손대지 않습니다).")
    if 봄["짧음"]:
        문제.append(f"0.1mm보다 짧은 부스러기 선 {봄['짧음']}개")
    if 봄["못자름"]:
        말 = {"TEXT": "글자", "MTEXT": "글자", "INSERT": "블록", "HATCH": "해칭", "DIMENSION": "치수선", "IMAGE": "그림", "POINT": "점"}
        센 = {}
        for k, n in 봄["못자름"].items():
            센[말.get(k, k)] = 센.get(말.get(k, k), 0) + n
        문제.append("바로 자를 수 없는 것: " + ", ".join(f"{k} {n}개" for k, n in 센.items())
                  + ". 치수선·해칭은 지우고, 글자·블록은 캐드에서 선으로 풀어(분해) 주세요.")
    print("\n".join("- " + t for t in 문제) or "- 열린 선·겹친 선·부스러기를 찾지 못했습니다.")
    if "고치기" in 말들:
        for e in 봄["겹친도형"]:
            msp.delete_entity(e)
        붙임 = _붙이기(msp, 봄["열림"], 0.5 / 배)
        뒤 = 레이저점검(msp, 배)
        새 = f.with_name(f.stem + "_정리.dxf")
        doc.saveas(str(새))
        print(f"고친 사본: {새} (겹친 선 {봄['겹침'] - 뒤['겹침']}개 지움, 0.5mm 안쪽 틈 {붙임}곳 붙임, 남은 열린 끝 {len(뒤['열림'])}곳). 원본은 그대로입니다.")
    elif 봄["겹친도형"] or 봄["열림"]:
        print("'laser 파일 고치기'로 겹친 선을 지우고 0.5mm 안쪽 틈을 붙인 사본을 만들 수 있습니다.")
    print("업체마다 받는 선 색·레이어 약속이 다르니 맡기기 전에 물어보세요.")


def cmd_lasercut(name="", *말들):
    """lasercut 이름 [높이 Z] [커프 0.1] — 3D를 Z 높이에서 자른 단면을 레이저용 DXF(실제 크기, mm)로."""
    if not name:
        return print("쓰는 법: lasercut 이름 [높이 2] [커프 0.1]")
    from build123d import ExportDXF, Kind, Plane, Pos, Unit, import_step, offset, section
    path = kcad.project(name)
    본 = kcad.versions(path)
    if not 본:
        sys.exit("먼저 build로 물건을 만들어 주세요.")
    shape = import_step(str(본[-1] / "model.step"))
    b = shape.bounding_box()
    줄 = " ".join(말들).replace("=", " ")  # '커프 0.2', '커프=0.2', '커프0.2' 모두 받는다
    값 = dict(re.findall(r"(높이|커프)\s*([\d.]+)(?:mm)?(?=\s|$)", 줄))
    남은 = re.sub(r"(높이|커프)\s*[\d.]+(?:mm)?(?=\s|$)", "", 줄).strip()
    if 남은:
        sys.exit(f"못 알아들은 말: {남은} (예: lasercut {name} 높이 2 커프 0.1)")
    try:
        z = b.min.Z + float(값["높이"]) if "높이" in 값 else (b.min.Z + b.max.Z) / 2
        커프 = float(값.get("커프", 0))
    except ValueError:
        sys.exit("높이·커프 뒤에 숫자를 적어 주세요.")
    if 커프 > 1:
        sys.exit(f"레이저가 태우는 폭은 보통 0.1~0.3mm입니다. {커프:g}mm가 맞는지 확인해 주세요.")
    면 = section(shape, Plane.XY.offset(z)).moved(Pos(0, 0, -z)).faces() if b.min.Z < z < b.max.Z else []
    if not 면:
        sys.exit(f"그 높이에는 자를 모양이 없습니다(높이 0~{b.size.Z:g}mm 안에서).")
    파일 = 본[-1] / "레이저.dxf"
    쓰기 = ExportDXF(unit=Unit.MM)
    for 한 in 면:
        쓰기.add_shape(offset(한, 커프 / 2, kind=Kind.INTERSECTION).edges() if 커프 else 한.edges())
    with tempfile.TemporaryDirectory() as tmp:
        쓰기.write(str(Path(tmp) / "x.dxf"))
        shutil.move(str(Path(tmp) / "x.dxf"), str(파일))
    print(f"레이저용 단면: {파일} (바닥에서 {z - b.min.Z:g}mm 높이, 조각 {len(면)}개"
          + (f", 레이저가 태우는 폭 {커프:g}mm 보정" if 커프 else ", 레이저가 태우는 폭은 보정하지 않음") + ")")
    위아래 = [section(shape, Plane.XY.offset(b.min.Z + b.size.Z * t)).area for t in (0.1, 0.9)]
    if max(위아래) - min(위아래) > max(위아래) * 0.02:
        print("주의: 높이마다 단면이 달라 판 한 장을 자르는 것으로는 이 물건이 되지 않습니다(고른 높이의 모양만 나옵니다).")
    cmd_laser(str(파일))


# ------------------------------------------------------------------ 돌아가는 나사, 틈 시험판
def _새작업(이름, 말, 코드):
    path = kcad.PROJECTS / kcad.safe(이름)
    if path.exists():
        sys.exit(f"'{이름}' 작업이 이미 있습니다. 치수는 'set {이름} …'으로 바꾸세요.")
    path.mkdir(parents=True)
    (path / "model.py").write_text(코드, encoding="utf-8", newline="\n")
    kcad.note(path, f"요청: {말}")
    try:
        kcad.cmd_build(path.name)
    except BaseException:
        if not kcad.versions(path):
            shutil.rmtree(path)  # 방금 만든 폴더
        raise


SCREW = '''from build123d import *
from 도우미 import *

# {규격} {무엇}: 나사산이 실제로 돌아간다. 세워서(머리·너트 바닥을 아래로) 출력한다 (mm).
PARAMS = {{"나사지름": {지름}, "나사간격": {피치}, "나사길이": {길이}, "머리맞변": {맞변}, "머리높이": {머리}, "너트두께": {두께}, "틈": 0.2}}
중요 = ["나사지름", "나사간격"]
무엇 = {무엇!r}


def _육각(p, 높이):
    몸 = extrude(RegularPolygon(p["머리맞변"] / 2, 6, major_radius=False), 높이)
    둘레 = Cylinder(p["머리맞변"] * 0.56, 높이, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return 몸 & 둘레  # 뾰족한 모서리를 살짝 둥글린다


def parts():
    p = PARAMS
    if p["너트두께"] > p["나사길이"]:
        raise ValueError("너트두께가 나사길이보다 깁니다")
    볼트 = _육각(p, p["머리높이"]) + Pos(0, 0, p["머리높이"]) * 나사산(p["나사지름"], p["나사길이"], p["나사간격"])
    너트 = 나사구멍(_육각(p, p["너트두께"]), p["나사지름"], 피치=p["나사간격"], 틈=p["틈"])
    너트 = Pos(p["머리맞변"] * 1.4, 0, 0) * 너트
    return {{k: v for k, v in (("볼트", 볼트), ("너트", 너트)) if 무엇 in (k, "볼트너트")}}


def build():
    나온 = list(parts().values())
    return 나온[0] if len(나온) == 1 else Compound(children=나온)
'''


def cmd_screw(규격="", 길이="30", 무엇="볼트너트", *_):
    """screw M10 30 [볼트|너트] — 실제로 돌아가는 볼트·너트를 만든다."""
    from 도우미 import _나사치수, _사전
    if not re.fullmatch(r"[Mm]?\d+(\.\d+)?([xX×]\d+(\.\d+)?)?", 규격):
        return print("쓰는 법: screw M10 30 [볼트|너트]  (가는 나사는 M10x1.25)")
    if 무엇 not in ("볼트", "너트", "볼트너트"):
        무엇 = "볼트너트"
    지름, 피치 = _나사치수(규격, None)
    if not 3 <= 지름 <= 60:
        sys.exit("나사 지름은 3~60mm만 만듭니다.")
    try:
        길 = 값읽기(길이)
    except ValueError as e:
        sys.exit(str(e))
    if not 2 * 피치 <= 길 <= 200:
        sys.exit(f"나사 길이는 {2 * 피치:g}~200mm로 해 주세요.")
    칸 = next((v for k, v in _사전().items() if k == f"M{지름:g} 나사"), {})
    맞변, 두께, 가정 = 칸.get("너트 맞변"), 칸.get("너트 두께"), []
    if not 맞변:  # M10은 제품마다 16 또는 17이라 규격 사전에 값이 없다
        맞변 = round(지름 * 1.6)
        가정.append(f"맞변(마주 보는 면 사이) {맞변}mm")
    if not 두께:
        두께 = round(지름 * 0.8, 1)
        가정.append(f"두께 {두께}mm")
    if 가정:
        print(f"M{지름:g} 너트는 규격 사전에 값이 없어 {', '.join(가정)}로 가정했습니다.")
    _새작업(f"나사_{규격.upper().replace('X', 'x')}x{길:g}", f"{규격} {길:g}mm {무엇}",
          SCREW.format(규격=규격.upper(), 무엇=무엇, 지름=지름, 피치=피치, 길이=길, 맞변=맞변, 머리=round(지름 * 0.65, 1), 두께=min(두께, 길)))
    print("세워서 뽑고, 처음엔 짧은 것 하나로 돌려 보세요. 빡빡하면 '틈=0.3', 헐거우면 '틈=0.15'로 바꿉니다. "
          "플라스틱 나사라 무거운 것을 매달거나 세게 조이는 곳에는 쓰지 마세요. " + kcad.REFERENCE_ONLY)


FITTEST = '''from build123d import *
from 도우미 import *

# 틈 시험판: 같은 핀을 틈이 다른 구멍 6개에 끼워 보고 내 프린터에 맞는 틈을 찾는다 (mm). 숫자는 한쪽 면 틈.
PARAMS = {{"핀지름": {지름}, "판두께": 6, "가장작은틈": 0.05, "틈간격": 0.1}}


def parts():
    p = PARAMS
    d, 칸 = p["핀지름"], max(p["핀지름"] + 6, 14)
    폭 = d + 18
    자리 = (Align.CENTER, Align.CENTER, Align.MIN)
    판 = Box(칸 * 6, 폭, p["판두께"], align=자리)
    for i in range(6):
        틈 = p["가장작은틈"] + i * p["틈간격"]
        x = (i - 2.5) * 칸
        판 = 판 - Pos(x, 4, 0) * Cylinder(d / 2 + 틈, p["판두께"], align=자리)
        판 = 글자(판, f"{{틈:.2f}}", 크기=5, 깊이=0.6, 위치=(x, -폭 / 2 + 5))
    핀 = Pos(0, 폭 / 2 + d + 6, 0) * (Cylinder(d / 2, p["판두께"] + 12, align=자리) + Cylinder(d / 2 + 3, 3, align=자리))
    return {{"시험판": 판, "핀": 핀}}


def build():
    return Compound(children=list(parts().values()))
'''


def cmd_fittest(지름="8", *_):
    """fittest 8 — 내 프린터에 맞는 틈을 찾는 시험판."""
    try:
        d = 값읽기(지름)
    except ValueError as e:
        sys.exit(str(e))
    if not 3 <= d <= 30:
        sys.exit("핀 지름은 3~30mm로 해 주세요.")
    _새작업(f"틈시험판_{d:g}", f"틈 시험판, 핀 지름 {d:g}mm", FITTEST.format(지름=f"{d:g}"))
    print("한 번 뽑아 핀을 끼워 보고, 원하는 느낌의 구멍에 적힌 숫자를 알려 주세요. 그 숫자가 이 프린터·재료의 틈입니다(예: set 이름 틈=0.25).")


# ------------------------------------------------------------------ 분해도
def 벌리기(상자들):
    """부품 상자 [(최소xyz, 최대xyz)] → 부품마다 옮길 (x, y, z). 가운데가 가장 멀리 흩어진 방향으로 겹치지 않게 벌린다."""
    가운데 = [[(a + b) / 2 for a, b in zip(*상자)] for 상자 in 상자들]
    크기 = max(max(b - a for a, b in zip(*상자)) for 상자 in 상자들)
    폭 = [max(c[i] for c in 가운데) - min(c[i] for c in 가운데) for i in range(3)]
    축 = 2 if 폭[2] >= max(폭) * 0.5 else 폭.index(max(폭))  # 위로 벌린 그림이 가장 알아보기 쉽다
    순서 = sorted(range(len(상자들)), key=lambda i: (가운데[i][축], 상자들[i][0][축]))
    옮김, 끝 = [None] * len(상자들), None
    for i in 순서:
        낮, 높 = 상자들[i][0][축], 상자들[i][1][축]
        d = 0.0 if 끝 is None else max(0.0, 끝 + 크기 * 0.18 - 낮)
        옮김[i] = tuple(d if j == 축 else 0.0 for j in range(3))
        끝 = 높 + d
    return 옮김


def cmd_explode(name="", 색="", *_):
    """explode 이름 [색] — 부품을 벌려 놓은 분해도와 부품표."""
    if not name:
        return print("쓰는 법: explode 이름 [색]")
    import numpy as np
    from PIL import Image, ImageDraw
    from build123d import export_stl
    from 명령_그림 import COLORS, _읽기, _축, 찍기
    from 명령_사진묶음 import _글꼴
    path = kcad.project(name)
    module = runpy.run_path(str(path / "model.py"))
    if not callable(module.get("parts")):
        return print("부품이 하나인 물건입니다. 분해도는 model.py에 parts()로 부품을 나눠 둔 물건에서 나옵니다.")
    부품 = dict((module.get("조립") or module["parts"])())
    V, 상자 = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        for n, (이름, 한) in enumerate(부품.items()):
            export_stl(한, str(Path(tmp) / f"{n}.stl"))
            V[이름] = _읽기(Path(tmp) / f"{n}.stl")
            점 = V[이름].reshape(-1, 3)
            상자.append((점.min(0).tolist(), 점.max(0).tolist()))
    옮김 = 벌리기(상자)
    for 이름, d in zip(V, 옮김):
        V[이름] = V[이름] + np.array(d)
    전체 = np.concatenate(list(V.values()))
    본 = kcad.versions(path)
    out = (본[-1] if 본 else path) / "분해도.png"
    보는, 크기 = (35, 22), 1200
    찍기(전체, out, 보는, COLORS.get(색, COLORS["민트"]), 크기, 크기)
    # 찍기()와 같은 셈으로 부품 가운데가 그림의 어디인지 찾는다
    M = _축(*보는)
    점들 = 전체.reshape(-1, 3)
    Q = (점들 - (점들.min(0) + 점들.max(0)) / 2) @ M.T
    낮, 높 = Q.min(0), Q.max(0)
    배 = min(크기 * 0.76 / max(높[0] - 낮[0], 1e-6), 크기 * 0.76 / max(높[1] - 낮[1], 1e-6))
    cx, cy = (낮[:2] + 높[:2]) / 2
    기준 = (점들.min(0) + 점들.max(0)) / 2
    그림 = Image.open(out).convert("RGB")
    줄수 = len(V)
    새 = Image.new("RGB", (크기, 크기 + 40 + 줄수 * 40), "white")
    새.paste(그림, (0, 0))
    d = ImageDraw.Draw(새)
    글꼴 = _글꼴(26)
    표 = []
    for n, (이름, 삼각) in enumerate(V.items(), 1):
        q = (삼각.reshape(-1, 3) - 기준) @ M.T
        높이 = (q[:, 1].min() + q[:, 1].max()) / 2
        변 = q.reshape(-1, 3, 3)
        a, b = 변.reshape(-1, 3), 변[:, [1, 2, 0]].reshape(-1, 3)
        걸침 = (a[:, 1] - 높이) * (b[:, 1] - 높이) < 0  # 그 높이에서 실제로 보이는 오른쪽 끝에 선을 댄다
        a, b = a[걸침], b[걸침]
        끝 = (a[:, 0] + (b[:, 0] - a[:, 0]) * (높이 - a[:, 1]) / (b[:, 1] - a[:, 1])).max() if len(a) else q[:, 0].max()
        끝x = (끝 - cx) * 배 + 크기 / 2
        y = 크기 / 2 - (높이 - cy) * 배
        x = min(max(끝x, (q[:, 0].max() - cx) * 배 + 크기 / 2) + 60, 크기 - 30)
        d.line([(끝x - 6, y), (x - 20, y)], fill=(30, 41, 59), width=2)
        d.ellipse([x - 20, y - 20, x + 20, y + 20], fill="white", outline=(30, 41, 59), width=3)
        d.text((x, y), str(n), font=글꼴, fill=(30, 41, 59), anchor="mm")
        a, b = 상자[n - 1]
        글 = f"{n}. {이름}   {b[0]-a[0]:.1f} × {b[1]-a[1]:.1f} × {b[2]-a[2]:.1f} mm"
        d.text((40, 크기 + 10 + (n - 1) * 40), 글, font=글꼴, fill=(30, 41, 59))
        표.append(글)
    새.save(out)
    print("\n".join(표))
    print(f"분해도: {out}")


def 자체시험():
    """계산이 틀리면 오류를 낸다(selftest가 부른다)."""
    import ezdxf
    from build123d import Box, Compound, Cylinder, Pos
    from 도우미 import 구멍고치기, 나사산
    from 명령_건축 import holes_of

    def 같다(본, 바른, 무엇, 허용=1e-6):
        if abs(본 - 바른) > 허용:
            raise RuntimeError(f"{무엇}: {본} (바른 값 {바른})")

    for 글, 지금, 바른 in [("5", 3, 5), ("+10", 40, 50), ("-2mm", 40, 38), ("80%", 50, 40), ("+10%", 50, 55), ("3인치", 1, 76.2), ("=-5", 3, -5), ("1.5cm", 3, 15)]:
        같다(값읽기(글, 지금), 바른, f"값읽기 {글}")
    글 = 'PARAMS = {"벽 두께": 2.0, "안 두께": 1.0, "가로": 80, "뚜껑틈": 0.3}\n'
    새, _ = 바꿀값(글, ["벽두께=3", "가로=+10", "틈=빡빡하게"])
    if 새 != {"벽 두께": 3, "가로": 90, "뚜껑틈": 0.15}:
        raise RuntimeError(f"치수 바꾸기: {새}")
    for 나쁜 in ("두께=3", "높이=3", "가로=-200", "가로=빡빡하게", "가로"):
        try:
            바꿀값(글, [나쁜])
        except ValueError:
            continue
        raise RuntimeError(f"받으면 안 되는 말을 받았습니다: {나쁜}")

    같다(_찾기(lambda x: x * x, 10, 225), 15, "목표 찾기", 0.1)
    if _찾기(lambda x: 7.0, 10, 225) is not None:
        raise RuntimeError("닿을 수 없는 목표인데 값을 냈습니다")

    옮김 = 벌리기([((0, 0, 0), (10, 10, 5)), ((0, 0, 4), (10, 10, 8))])
    if 옮김[0] != (0, 0, 0) or 옮김[1][2] < 1:
        raise RuntimeError(f"분해도에서 부품이 겹칩니다: {옮김}")

    msp = ezdxf.new().modelspace()
    for a, b in [((0, 0), (10, 0)), ((10, 0), (10, 10)), ((10, 10), (0, 10)), ((0, 10), (0, 0.3)), ((10, 0), (0, 0))]:
        msp.add_line(a, b)
    msp.add_circle((5, 5), 2)
    봄 = 레이저점검(msp)
    if (봄["겹침"], len(봄["열림"])) != (1, 2):
        raise RuntimeError(f"레이저 점검: 겹침 {봄['겹침']}, 열린 끝 {len(봄['열림'])}")
    같다(봄["길이_mm"], 39.7 + 4 * math.pi, "자르는 길이", 0.01)
    if _붙이기(msp, 봄["열림"], 0.5) != 1 or 레이저점검(msp)["열림"]:
        raise RuntimeError("레이저 점검: 0.3mm 틈을 못 붙였습니다")

    msp = ezdxf.new().modelspace()
    for a, b in [((0, 0), (50, 0)), ((10, 0), (30, 0)), ((40, 0), (70, 0))]:  # 하나는 긴 선 안에, 하나는 일부만 겹친다
        msp.add_line(a, b)
    봄 = 레이저점검(msp)
    if (봄["겹침"], 봄["일부겹침"]) != (1, 1):
        raise RuntimeError(f"레이저 점검: 안에 겹침 {봄['겹침']}, 일부 겹침 {봄['일부겹침']}")

    둘 = Compound([Pos(30, -12, 7) * Box(20, 10, 14), Pos(60, 5, 20) * Cylinder(4, 40)])  # 원점에서 떨어진 물건
    가운데 = 둘.bounding_box().center()
    for 이름, 눈, 위 in [("정면", (0, -500, 0), (0, 0, 1)), ("우측면", (500, 0, 0), (0, 0, 1)), ("윗면", (0, 0, 500), (0, 1, 0))]:
        선들, 가로, 세로 = kcad.views_of(둘)[이름]
        for 방식, 줄들 in [("빠른", sum(kcad._빠른투영(둘, 눈, 위, 가운데), [])), ("정확한", [p for _, p in 선들])]:
            for i, 폭 in enumerate((가로, 세로)):
                값 = [q[i] for p in 줄들 for q in p]
                같다(min(값), -폭 / 2, f"도면 {이름} {방식} 그림 자리", 0.05)
                같다(max(값), 폭 / 2, f"도면 {이름} {방식} 그림 자리", 0.05)

    판 = Box(40, 20, 5) - Pos(-10, 0, 0) * Cylinder(2, 5) - Pos(10, 0, 0) * Cylinder(2, 5)
    자리들 = [(h[2], h[3]) for h in holes_of(판)]
    뒤 = 구멍고치기(판, [{"면": holes_of(판)[0][0], "자리": 자리들[0], "지름": 4, "새지름": 6}, {"면": holes_of(판)[0][0], "자리": 자리들[1], "지름": 4, "새지름": 0}])
    같다(뒤.volume, 40 * 20 * 5 - math.pi * 9 * 5, "구멍 고치기 부피", 0.5)

    수, 암 = 나사산("M8", 6), 나사산("M8", 6, 안쪽=True)
    겹 = 수 - 암
    같다(겹.volume if 겹 else 0, 0, "수나사가 암나사 자리 밖으로 나옴", 0.5)
