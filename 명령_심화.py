"""만든 물건을 더 깊이 고치는 명령: 글자·둥글게·속 비우기·나누기·짝 만들기·맞는 나사·프린터 보정·한 판에 놓기·STEP을 치수로."""
import ast
import contextlib
import datetime
import difflib
import json
import math
import re
import runpy
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import kcad
import 명령_그물 as 그물
import 명령_수정 as 수정

_덧표시 = "# --- 덧붙인 일: text·round·hollow 명령이 넣은 줄 ---"
_덧찾기 = re.compile(re.escape(_덧표시) + r".*?덧붙인일 = (\[.*?\n\]|\[\])", re.S)
_순서 = {"구멍바꾸기": 0, "새구멍": 0, "깎기": 0, "속비우기": 1, "둥글게": 2, "글자": 3}  # 글자를 먼저 새기면 둥글리기·속 비우기가 글자 모서리에서 깨진다


# ---------------------------------------------------------------- 쉬운 오류
def _한글(글):
    return bool(re.search("[가-힣]", str(글)))


def _비슷한(말, 이름들):
    가까운 = difflib.get_close_matches(str(말), [str(n) for n in 이름들 if not str(n).startswith("_")], 1, 0.55)
    return f" 혹시 '{가까운[0]}'인가요?" if 가까운 else ""


def 쉬운오류(e, path):
    """model.py가 멈춘 까닭을 비개발자 말로: 몇째 줄·그 줄·까닭·고치는 법."""
    파일 = Path(path) / "model.py"
    본문 = 파일.read_text(encoding="utf-8")
    줄들 = 본문.splitlines()
    원래 = f"{type(e).__name__}: {e}".strip().splitlines()[0][:200]
    칸, 줄 = None, None
    if isinstance(e, SyntaxError):
        줄 = e.lineno if Path(e.filename or "").name == "model.py" else None
    else:
        for f, n in traceback.walk_tb(e.__traceback__):
            if Path(f.f_code.co_filename).name == "model.py":
                칸, 줄 = f, n
    이름들 = [*칸.f_locals, *칸.f_globals] if 칸 else []
    내용 = 줄들[줄 - 1].strip() if 줄 and 줄 <= len(줄들) else ""
    글 = str(e)
    if isinstance(e, ValueError) and _한글(글):  # 도우미가 이미 쉬운 말로 알려 준 것
        return 글
    if isinstance(e, KeyError) and not 줄 and e.args == ("build",):
        return "model.py에 모양을 만드는 def build(): 가 없습니다. def build(): 를 넣고 마지막에 return 모양 으로 끝내세요."
    if isinstance(e, (IndentationError, TabError)):
        까닭 = "줄 앞 빈칸(들여쓰기)이 위아래 줄과 맞지 않습니다. 같은 묶음의 줄은 빈칸 수를 똑같이 맞추세요."
    elif isinstance(e, SyntaxError):
        까닭 = "글자가 빠지거나 잘못 적혔습니다. 이 줄이나 바로 윗줄의 괄호·따옴표·쉼표·쌍점(:) 짝을 보세요."
    elif isinstance(e, KeyError):
        치수 = 칸.f_globals.get("PARAMS") if 칸 else None
        if isinstance(치수, dict) and "PARAMS" in 내용:
            까닭 = f"PARAMS에 '{e.args[0]}' 치수가 없습니다.{_비슷한(e.args[0], 치수)} 있는 치수: {', '.join(map(str, 치수))}"
        else:
            까닭 = f"'{e.args[0]}'(이)라는 이름을 표에서 찾지 못했습니다. 이름을 다시 보세요."
    elif isinstance(e, NameError):
        까닭 = (f"'{e.name}'(이)라는 이름을 아직 정하지 않았습니다.{_비슷한(e.name, 이름들)} "
              "맨 위에 from build123d import * 와 from 도우미 import * 가 있는지도 보세요.")
    elif isinstance(e, ModuleNotFoundError):
        까닭 = f"'{e.name}' 부품(파이썬 모듈)이 이 PC에 없습니다. build123d와 도우미만으로 고쳐 쓰는 것을 권합니다."
    elif isinstance(e, FileNotFoundError):
        까닭 = f"파일을 찾지 못했습니다: {Path(e.filename or '').name}. 작업 폴더 안에 있는지 보세요."
    elif isinstance(e, AttributeError):
        까닭 = (f"여기서는 '.{e.name}'(을)를 쓸 수 없습니다.{_비슷한(e.name, dir(e.obj)) if e.obj is not None else ''}"
              + (" 앞 단계에서 모양이 비어 버렸을 수 있습니다(다 깎였거나 return을 빠뜨림)." if e.obj is None else ""))
    elif isinstance(e, ZeroDivisionError):
        까닭 = "0으로 나누었습니다. 개수나 간격 치수가 0이 아닌지 보세요."
    elif isinstance(e, RecursionError):
        까닭 = "같은 일을 끝없이 되풀이합니다. build()가 자기 자신을 다시 부르는지 보세요."
    elif re.search(r"fillet|chamfer", 글 + 내용, re.I):
        까닭 = ("모서리 둥글리기(또는 깎기)를 할 자리가 모자랍니다. 반지름을 가장 얇은 벽의 절반보다 작게 하거나, "
              "실패하면 알아서 줄여 주는 도우미 둥글게(모양, 모서리, 반지름)를 쓰세요.")
    elif isinstance(e, TypeError):
        까닭 = "값의 개수나 종류가 맞지 않습니다. 숫자 자리에 글자를 넣었거나, 괄호 안 값이 빠졌거나 많지 않은지 보세요."
    elif type(e).__module__.startswith(("nanocct", "OCP", "build123d")) or re.search(r"Std|BRep|Geom|null|empty", 글, re.I):
        까닭 = "모양을 계산하지 못했습니다. 크기가 0이거나 음수인 치수, 서로 딱 맞닿기만 한 덩어리(0.01mm라도 겹치게)를 보세요."
    else:
        까닭 = "이 줄을 계산하지 못했습니다. 바로 앞에 바꾼 값부터 되돌려 보세요."
    자리 = f"model.py {줄}번째 줄에서 멈췄습니다: {내용[:120]}\n" if 줄 else "model.py를 만들다 멈췄습니다.\n"
    return f"{자리}까닭: {까닭}\n(원래 오류: {원래})"


# ---------------------------------------------------------------- 덧붙이기(글자·둥글게·속 비우기)
def _덧목록(source):
    m = _덧찾기.search(source)
    return ast.literal_eval(m[1]) if m else []


def _덧넣기(source, 목록):
    목록 = sorted(목록, key=lambda 일: _순서[일["일"]])
    글 = "[\n" + "".join(f"    {한!r},\n" for 한 in 목록) + "]"
    m = _덧찾기.search(source)
    if m:
        return source[:m.start(1)] + 글 + source[m.end(1):]
    return (source.rstrip("\n") + f"\n\n\n{_덧표시}\nfrom 도우미 import 덧붙이기\n\n덧붙인일 = {글}\n_덧붙이기전 = build\n\n\n"
            "def build():\n    return 덧붙이기(_덧붙이기전(), 덧붙인일)\n")


def _함수있나(source, 이름):
    return any(isinstance(n, ast.FunctionDef) and n.name == 이름 for n in ast.parse(source).body)


def _덧붙여짓기(name, 일=None, 뺄=None, 바꿀=lambda 옛: False):
    """목록에 일을 더하거나(바꿀 것은 갈아 끼움) 마지막 '뺄' 일을 빼고 다시 만든다."""
    source = (kcad.project(name) / "model.py").read_text(encoding="utf-8")
    if _함수있나(source, "parts"):
        sys.exit("부품이 여러 개인 물건입니다. 어느 부품인지 정해 model.py의 parts() 안에서 글자·둥글게를 써야 합니다.")
    path = 수정._작업폴더(name)
    글, 일 = source, 일 and dict(일)
    if 그물.그물인가(path, source):  # 받은 삼각형 모양: 지금 크기를 같이 적어 두면 나중에 크기를 바꿔도 자리가 따라간다
        글 = 그물.그물model(source, path)
        if 일:
            일["배율"] = float(그물._값(글, "PARAMS", {}).get("배율", 1.0))
    목록 = _덧목록(글)
    if 뺄:
        번호 = [i for i, 한 in enumerate(목록) if 한["일"] == 뺄]
        if not 번호:
            sys.exit("이 명령으로 덧붙인 것이 없어 뺄 것이 없습니다. 앞 버전으로 가려면 revert를 쓰세요.")
        목록.pop(번호[-1])
    else:
        목록 = [한 for 한 in 목록 if not 바꿀(한)] + [일]
    if not kcad.versions(path):
        kcad.cmd_build(path.name)
    수정._고쳐짓기(path, source, _덧넣기(글, 목록))
    try:
        수정.cmd_compare(path.name)
    except (Exception, SystemExit) as e:
        print(f"(겹쳐 보기 그림은 만들지 못했습니다: {e})")


_면말 = {"위": "위", "윗면": "위", "아래": "아래", "밑": "아래", "밑면": "아래", "아랫면": "아래", "앞": "앞", "앞면": "앞",
       "뒤": "뒤", "뒷면": "뒤", "왼쪽": "왼쪽", "왼쪽면": "왼쪽", "오른쪽": "오른쪽", "오른쪽면": "오른쪽"}


def _길이값(말, 무엇):
    try:
        값 = round(수정.값읽기(말), 3)
    except ValueError as e:
        sys.exit(f"{무엇}: {e}")
    if not 0 <= 값 < 10000:
        sys.exit(f"{무엇}은(는) 0보다 큰 숫자로 적어 주세요.")
    return 값


def cmd_text(name="", 문구="", *말들):
    """text 이름 "문구" [면=앞] [크기=8] [깊이=0.6] [돋움] [자리=x,y] | 빼기 — 만든 물건에 글자를 새긴다."""
    if not name or not 문구:
        return print('쓰는 법: text 이름 "문구" [면=앞|뒤|위|아래|왼쪽|오른쪽] [크기=8] [깊이=0.6] [돋움] [자리=0,5] / text 이름 빼기')
    if 문구 == "빼기" and not 말들:
        return _덧붙여짓기(name, 뺄="글자")
    모르는 = [말 for 말 in 말들 if "=" not in 말 and 말 not in _면말 and 말 not in ("돋움", "볼록", "양각", "음각", "오목")]
    if 문구 in _면말 and len(모르는) == 1:  # text 이름 앞 "문구"처럼 순서를 바꿔 적어도 알아듣는다
        말들 = tuple(문구 if 말 == 모르는[0] else 말 for 말 in 말들)
        문구 = 모르는[0]
    일 = {"일": "글자", "문구": 문구, "면": "앞"}
    for 말 in 말들:
        k, _, v = 말.partition("=")
        if 말 in ("돋움", "볼록", "양각"):
            일["돋움"] = True
        elif 말 in ("음각", "오목"):
            일.pop("돋움", None)
        elif (v or k) in _면말 and k in ("면", *_면말):
            일["면"] = _면말[v or k]
        elif k in ("크기", "깊이") and v:
            일[k] = _길이값(v, k)
        elif k == "자리" and v.count(",") == 1:
            try:
                일["자리"] = tuple(round(수정.값읽기("=" + x), 3) for x in v.split(","))
            except ValueError as e:
                sys.exit(str(e))
        else:
            sys.exit(f"'{말}': 면=앞, 크기=8, 깊이=0.6, 돋움, 자리=0,5 가운데 하나로 적어 주세요. 문구에 빈칸이 있으면 따옴표로 묶습니다.")
    _덧붙여짓기(name, 일)
    print(f"'{문구}'를 {일['면'].removesuffix('쪽')}쪽 면에 {'도드라지게' if 일.get('돋움') else '파서'} 새겼습니다.")


def cmd_round(name="", *말들):
    """round 이름 [위|아래|세로|모두] 반지름 | 빼기 — 바깥 모서리를 둥글게."""
    if not name or not 말들:
        return print("쓰는 법: round 이름 [위|아래|세로|모두] 2 / round 이름 빼기  (안 적으면 세로 모서리)")
    if 말들 == ("빼기",):
        return _덧붙여짓기(name, 뺄="둥글게")
    어디, 반지름 = "세로", None
    for 말 in 말들:
        if 말 in ("위", "아래", "세로", "모두"):
            어디 = 말
        else:
            반지름 = _길이값(말.removeprefix("반지름").lstrip("="), "반지름")
    if not 반지름:
        sys.exit("반지름을 숫자로 적어 주세요. 예: round 상자 세로 3")
    _덧붙여짓기(name, {"일": "둥글게", "어디": 어디, "반지름": 반지름},
           바꿀=lambda 옛: 옛["일"] == "둥글게" and (어디 == "모두" or 옛["어디"] in (어디, "모두")))


def cmd_hollow(name="", *말들):
    """hollow 이름 두께=2 [물빠짐=3] | 빼기 — 속을 비워 재료를 아낀다."""
    if not name:
        return print("쓰는 법: hollow 이름 두께=2 [물빠짐=3]  (물빠짐=0이면 구멍 없이) / hollow 이름 빼기")
    if 말들 in (("빼기",), ("끄기",)):
        return _덧붙여짓기(name, 뺄="속비우기")
    일 = {"일": "속비우기", "두께": 2, "물빠짐": 3}
    for 말 in 말들:
        k, _, v = 말.rpartition("=")
        if k not in ("", "두께", "물빠짐"):
            sys.exit(f"'{말}': 두께=2, 물빠짐=3으로 적어 주세요.")
        일[k or "두께"] = _길이값(v, k or "두께")
    if 일["두께"] < 1.2:
        sys.exit("벽이 1.2mm보다 얇으면 깨지기 쉽습니다. 두께=1.2 이상으로 적어 주세요.")
    전 = _부피(name)
    _덧붙여짓기(name, 일, 바꿀=lambda 옛: 옛["일"] == "속비우기")
    후 = _부피(name)
    if 전 and 후:
        print(f"꽉 채워 뽑을 때 재료: {전 / 1000:.1f} → {후 / 1000:.1f}cm³ ({(1 - 후 / 전) * 100:.0f}% 줄어듦). "
              "속은 받침 없이 비어 있으니 천장이 넓으면 처질 수 있습니다.")


def cmd_drill(name="", 면="", 지름="", *말들):
    """drill 이름 위 6 [깊이=10] [자리=10,20] | drill 이름 빼기 — 아무 면에나 구멍을 새로 뚫는다(깊이가 없으면 관통)."""
    if not name or not 면:
        return print("쓰는 법: drill 이름 위|아래|앞|뒤|왼쪽|오른쪽 지름 [깊이=10] [자리=오른쪽,위]  (자리는 면 가운데에서 잰 mm, 깊이가 없으면 관통)")
    if 면 == "빼기":
        return _덧붙여짓기(name, 뺄="새구멍")
    if 면 not in _면말:
        sys.exit("어느 면에 뚫을지 위·아래·앞·뒤·왼쪽·오른쪽 가운데 하나로 적어 주세요.")
    일 = {"일": "새구멍", "면": _면말[면], "지름": _길이값(지름.removeprefix("지름").lstrip("="), "지름"), "깊이": 0, "자리": (0, 0)}
    if 일["지름"] <= 0:
        sys.exit("지름은 0보다 커야 합니다.")
    for 말 in 말들:
        k, _, v = 말.partition("=")
        if k == "깊이" and v:
            일["깊이"] = _길이값(v, "깊이")
        elif k == "자리" and v.count(",") == 1:
            try:
                일["자리"] = tuple(round(수정.값읽기(x, 0), 3) for x in v.split(","))
            except ValueError as e:
                sys.exit(str(e))
        elif k != "관통":
            sys.exit(f"'{말}': 깊이=10, 자리=10,20으로 적어 주세요.")
    _깎고알리기(name, 일)


def _깎고알리기(name, 일):
    """구멍·깎기 뒤에 실제로 얼마나 깎였는지 알린다(허공을 깎고 됐다고 하지 않게)."""
    전 = _부피(name)
    _덧붙여짓기(name, 일)
    후 = _부피(name)
    if 전 is None or 후 is None:
        return
    if 전 - 후 < 0.5:
        print("알림: 거의 아무것도 깎이지 않았습니다. 그 자리가 비어 있을 수 있으니 자리나 면을 바꿔 보세요. 되돌리기: revert")
    else:
        print(f"깎아 낸 양: {전 - 후:.0f}mm³")


def cmd_trim(name="", 면="", 두께="", *_):
    """trim 이름 아래 3 | trim 이름 빼기 — 한쪽 면을 평평하게 깎아 낸다(바닥 평평하게 하기에도 쓴다)."""
    if not name or not 면:
        return print("쓰는 법: trim 이름 위|아래|앞|뒤|왼쪽|오른쪽 두께  (예: trim 인형 아래 3 → 바닥을 3mm 깎아 평평하게)")
    if 면 == "빼기":
        return _덧붙여짓기(name, 뺄="깎기")
    if 면 not in _면말:
        sys.exit("어느 쪽을 깎을지 위·아래·앞·뒤·왼쪽·오른쪽 가운데 하나로 적어 주세요.")
    두께 = _길이값(두께.removeprefix("두께").lstrip("="), "두께")
    if 두께 <= 0:
        sys.exit("깎을 두께는 0보다 커야 합니다.")
    _깎고알리기(name, {"일": "깎기", "면": _면말[면], "두께": 두께})


def _부피(name):
    done = kcad.versions(kcad.project(name))
    if not done:
        return None
    from 명령_출력 import 삼각형읽기
    return abs(sum(a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
                   for a, b, c in 삼각형읽기(done[-1] / "model.stl"))) / 6


# ---------------------------------------------------------------- 나누기
def _줄바꾸기(source, 값들):
    """맨 바깥의 이름 = 값 줄을 바꾸거나(None이면 뺌) 없으면 PARAMS 뒤에 넣는다."""
    줄들 = source.splitlines()
    남은, 넣을곳, 바꿈 = dict(값들), None, []
    for n in ast.parse(source).body:
        이름 = getattr(n.targets[0], "id", "") if isinstance(n, ast.Assign) and len(n.targets) == 1 else ""
        if 이름 in 값들:
            v = 남은.pop(이름, None)
            바꿈.append((n.lineno - 1, n.end_lineno, [] if v is None else [f"{이름} = {v!r}"]))
        if 이름 == "PARAMS" or (넣을곳 is None and isinstance(n, (ast.Import, ast.ImportFrom))):
            넣을곳 = n.end_lineno
    새줄 = [f"{k} = {v!r}" for k, v in 남은.items() if v is not None]
    if 새줄:
        바꿈.append((넣을곳 or 0, 넣을곳 or 0, 새줄))
    for a, b, 새 in sorted(바꿈, reverse=True):
        줄들[a:b] = 새
    return "\n".join(줄들) + "\n"


def cmd_split(name="", *말들):
    """split 이름 [프린터 이름|150|150x150x180|끄기] — 큰 물건을 출력판에 맞게 나눈다."""
    if not name:
        return print("쓰는 법: split 이름 [A1 mini | 150 | 150x150x180 | 빼기]")
    말 = " ".join(말들).strip()
    크기말 = re.sub(r"\s*[x×*,]\s*|\s+", "x", 말.lower().removesuffix("mm").strip())  # "150 150 180"도 된다
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:x(\d+(?:\.\d+)?))?(?:x(\d+(?:\.\d+)?))?", 크기말)
    끄기 = 말 in ("끄기", "빼기")
    if 끄기:
        값들 = {"SPLIT": None}
    elif m:
        a = float(m[1])
        판 = tuple(round(v, 1) for v in (a, float(m[2] or a), float(m[3] or (250 if m[2] else a))))
        if min(판) < 30:
            sys.exit("한 조각이 30mm보다 작으면 너무 잘게 나뉩니다. 30 이상으로 적어 주세요.")
        값들 = {"SPLIT": 판}
    elif 말:
        찾은, 알림 = kcad.printer_bed(말)
        if not 찾은:
            sys.exit(알림 or f"'{말}' 프린터를 찾지 못했습니다. 출력판 크기를 150x150x180처럼 적어 주세요.")
        값들 = {"SPLIT": True, "PRINTER": 찾은[0]}
    else:
        값들 = {"SPLIT": True}
    source = (kcad.project(name) / "model.py").read_text(encoding="utf-8")
    받은그물 = 그물.그물인가(kcad.project(name), source)
    글 = 그물.그물model(source, kcad.project(name)) if 받은그물 else source
    새 = _줄바꾸기(글, 값들)
    if 새.strip() == 글.strip():
        return print("이미 그렇게 되어 있습니다. 바뀐 것이 없습니다.")
    if not 끄기:
        import 도우미
        판 = 값들["SPLIT"]
        if 판 is True:
            프린터 = 값들.get("PRINTER") or kcad.model_printer(kcad.project(name) / "model.py")
            찾은 = kcad.printer_bed(str(프린터))[0] if 프린터 else None
            판 = 찾은[1] if 찾은 else 도우미.기본판
        if 받은그물:
            V = 그물.그물모양(kcad.project(name), source)[0].reshape(-1, 3)
            크기 = [float(v) for v in V.max(0) - V.min(0)]
        else:
            s = runpy.run_path(str(kcad.project(name) / "model.py"))["build"]().bounding_box().size
            크기 = [s.X, s.Y, s.Z]
        도우미.알림.clear()
        if all(c <= p + 1e-6 for c, p in zip(크기, 판)):
            return print(f"물건({크기[0]:.0f} x {크기[1]:.0f} x {크기[2]:.0f} mm)이 출력판 {' x '.join(f'{v:g}' for v in 판)} mm에 들어가 "
                         "나눌 필요가 없습니다. 바꾸지 않았습니다.")
    path = 수정._작업폴더(name)
    수정._고쳐짓기(path, source, 새)
    조각 = sorted((kcad.versions(path)[-1]).glob("조각_*.stl"))
    if 끄기:
        print("나누기를 껐습니다. 이제 한 덩어리로 나옵니다.")
    elif 조각:
        print(f"{len(조각)}조각으로 나눴습니다: {', '.join(p.name for p in 조각)}")


# ---------------------------------------------------------------- 짝 만들기
_반대 = {"좌우": {"왼쪽": "오른쪽", "오른쪽": "왼쪽"}, "앞뒤": {"앞": "뒤", "뒤": "앞"}}


def _글자뒤집기(일, 방향):
    """뒤집은 물건에서도 글자는 바로 읽히게 면과 자리만 옮긴다."""
    일 = dict(일, 면=_반대[방향].get(일["면"], 일["면"]))
    if 일.get("자리"):
        x, y = 일["자리"]
        일["자리"] = (x, -y) if 방향 == "앞뒤" and 일["면"] in ("위", "아래") else (-x, y)
    return 일


def cmd_copy(name="", 새이름="", 방향="", *_):
    """copy 이름 새이름 [좌우|앞뒤] — 베끼거나 거울처럼 뒤집은 짝을 만든다."""
    if not name or not 새이름 or 방향 not in ("", *_반대):
        return print("쓰는 법: copy 이름 새이름 [좌우|앞뒤]  (좌우·앞뒤를 붙이면 거울처럼 뒤집은 짝)")
    옛 = kcad.project(name)
    새 = kcad.PROJECTS / kcad.safe(새이름)
    if 새.exists() or (kcad.ROOT / "examples" / 새이름).exists():
        sys.exit(f"'{새이름}' 작업이 이미 있습니다. 다른 이름을 적어 주세요.")
    source = (옛 / "model.py").read_text(encoding="utf-8")
    글자들 = []
    if 방향:
        params = next((ast.get_source_segment(source, n) for n in ast.parse(source).body if isinstance(n, ast.Assign)
                       and any(getattr(t, "id", "") == "PARAMS" for t in n.targets)), "PARAMS = {}")
        목록 = _덧목록(source)
        글자들 = [_글자뒤집기(한, 방향) for 한 in 목록 if 한["일"] == "글자"]
        원래 = _덧넣기(source, [한 for 한 in 목록 if 한["일"] != "글자"]) if 글자들 else source
        부품 = _함수있나(source, "parts")
    shutil.copytree(옛, 새, ignore=shutil.ignore_patterns(
        "versions", "__pycache__", "기록.md", "확정.txt", "*.zip", "크기별", "비교*", "작업지시.md"))
    try:
        if 방향:
            번 = next(n for n in range(1, 1000) if not (새 / f"원래모양{n if n > 1 else ''}.py").exists())
            파일 = f"원래모양{번 if 번 > 1 else ''}.py"
            (새 / 파일).write_text(원래, encoding="utf-8", newline="\n")
            코드 = (f"from pathlib import Path\n\nfrom build123d import *\nfrom 도우미 import *\n\n"
                  f"# '{name}'을(를) {방향}로 뒤집은 짝. 모양은 {파일}에, 치수는 여기 PARAMS에 있다.\n{params}\n"
                  f"_짝 = 뒤집은짝(Path(__file__).resolve().parent / {파일!r}, PARAMS, {방향!r})\n"
                  "globals().update(_짝[\"설정\"])\n\n\ndef build():\n    return _짝[\"build\"]()\n"
                  + ("\n\ndef parts():\n    return _짝[\"parts\"]()\n" if 부품 else ""))
            코드 = _줄바꾸기(코드, {"PRINTER": kcad.model_printer(옛 / "model.py") or None})
            (새 / "model.py").write_text(_덧넣기(코드, 글자들) if 글자들 else 코드, encoding="utf-8", newline="\n")
        kcad.note(새, f"요청: {name} 베끼기{' (' + 방향 + ' 뒤집은 짝)' if 방향 else ''}")
        kcad.cmd_build(새이름)
    except BaseException:
        if not kcad.versions(새):
            shutil.rmtree(새)  # 방금 만든 폴더
        raise
    if not 방향:
        return print(f"'{name}'을(를) '{새이름}'으로 베꼈습니다. 원래 것은 그대로입니다.")
    print(f"'{name}'의 {방향} 짝 '{새이름}'을(를) 만들었습니다. 치수를 바꾸면 두 물건을 따로 바꿔야 짝이 맞습니다.")
    if re.search(r"(?<![가-힣])글자(붙이기)?\(|\bText\(", 원래):
        print("알림: model.py 안에서 직접 쓴 글자는 거울처럼 뒤집혔습니다. 글자를 확인하세요.")
    with contextlib.suppress(Exception):
        from build123d import Pos
        a = runpy.run_path(str(옛 / "model.py"))["build"]()
        b = runpy.run_path(str(새 / "model.py"))["build"]()
        ca, cb = a.bounding_box().center(), b.bounding_box().center()
        다름 = a - Pos(*(ca - cb)) * b
        if (다름.volume if 다름 else 0) < a.volume * 1e-5:
            print(f"알림: 이 물건은 {방향}가 똑같은 모양이라 짝도 같습니다. 같은 것을 두 개 뽑아도 됩니다.")


# ---------------------------------------------------------------- 맞는 나사
def _나사표():
    표 = {}
    for 분야 in kcad.spec_tables()[0].values():
        for 이름, 값 in 분야.items():
            m = re.fullmatch(r"M(\d+(?:\.\d+)?) 나사", 이름)
            if m and isinstance(값, dict) and "통과 구멍" in 값:
                표[f"M{m[1]}"] = {"지름": float(m[1]), "통과": 값["통과 구멍"], "나사산": 값.get("나사산 낼 구멍")}
            if 이름.startswith("열 인서트 너트"):
                for k, v in 값.items():
                    if (n := re.fullmatch(r"(M[\d.]+) 구멍 지름", k)):
                        표.setdefault("_인서트", {})[n[1]] = v
    인서트 = 표.pop("_인서트", {})
    return dict(sorted(표.items(), key=lambda t: t[1]["지름"])), 인서트


def 맞는나사(d):
    """구멍 지름(mm) → (쓸 수 있는 말들, 가장 가까운 규격 말)."""
    표, 인서트 = _나사표()
    말 = [f"{k} 나사가 지나감(통과 구멍 {v['통과']:g})" for k, v in 표.items() if v["지름"] + 0.1 <= d <= v["통과"] + 0.5 + 1e-6]
    말 += [f"{k} 나사산을 냄·직접 돌려 박음(기준 {v['나사산']:g})" for k, v in 표.items() if v["나사산"] and abs(d - v["나사산"]) <= 0.25]
    말 += [f"{k} 열 인서트를 박음(기준 {v:g}, 제품마다 다름)" for k, v in 인서트.items() if abs(d - v) <= 0.15]
    후보 = [(abs(v["통과"] - d), f"{k} 통과 구멍 {v['통과']:g}mm", v["통과"]) for k, v in 표.items()]
    return 말, min(후보)


def cmd_whatfits(무엇="", *_):
    """whatfits 이름|4.2 — 구멍에 맞는 나사 찾기."""
    if not 무엇:
        return print("쓰는 법: whatfits 이름  또는  whatfits 4.2(구멍 지름 mm)")
    나사 = re.fullmatch(r"[mM](\d+(?:\.\d+)?)", 무엇)
    if 나사 and not (kcad.PROJECTS / 무엇).is_dir():
        표, 인서트 = _나사표()
        이름 = f"M{나사[1]}"
        if 이름 not in 표:
            sys.exit(f"{이름} 나사는 규격 사전에 없습니다. 있는 것: {', '.join(표)}")
        print(f"{이름}: 지나가는 구멍 {표[이름]['통과']:g}mm"
              + (f", 나사산을 내거나 직접 돌려 박을 구멍 {표[이름]['나사산']:g}mm" if 표[이름]["나사산"] else "")
              + (f", 열 인서트 구멍 {인서트[이름]:g}mm(제품마다 다름)" if 이름 in 인서트 else ""))
        return print("3D 출력 구멍은 보통 0.1~0.4mm 작게 나옵니다. 꼭 맞아야 하면 시험 조각부터 뽑으세요.")
    try:
        지름들 = [(수정.값읽기(무엇), None)] if re.match(r"[\d.]", 무엇) and not (kcad.PROJECTS / 무엇).is_dir() else None
    except ValueError:
        지름들 = None
    if 지름들 is None:
        from 명령_건축 import holes_of
        path = kcad.project(무엇)
        import 명령_그물 as 그물
        if 그물.그물인가(path):  # 받은 삼각형 파일
            구멍들 = [("받은 모양", h[1]) for h in 그물.구멍찾기(그물.그물모양(path)[0])]
        else:
            구멍들 = holes_of(runpy.run_path(str(path / "model.py"))["build"]())
        if not 구멍들:
            return print("둥근 구멍을 찾지 못했습니다(비스듬한 구멍과 STL 파일의 구멍은 찾지 못합니다).")
        지름들 = 수정._세기(구멍들)
    for h, 개수 in 지름들:
        d = h[1] if 개수 else h
        말, 가까운 = 맞는나사(d)
        print(f"- 지름 {d:g}mm{f' 구멍 {개수}개' if 개수 else ''}: " + (" / ".join(말) if 말 else
              f"꼭 맞는 규격 나사가 없습니다. 가장 가까운 것은 {가까운[1]}"
              + (f" → holes {무엇} 지름{d:g} 지름={가까운[2]:g}" if 개수 and 가까운[0] < 2 else "")))
    print("3D 출력 구멍은 보통 0.1~0.4mm 작게 나옵니다. 꼭 맞아야 하면 시험 조각부터 뽑으세요.")


def 자체시험():
    """구멍 있는 상자를 비우고·뚫고·잘라 부피가 맞는지 본다."""
    import math
    import 도우미
    from build123d import Box, Cylinder
    상자 = Box(60, 40, 30) - Cylinder(4, 30)
    뚫음 = 도우미.새구멍(상자, "위", 5, 10, (15, 0))
    assert abs(상자.volume - 뚫음.volume - math.pi * 6.25 * 10) < 1, "새 구멍 부피가 다릅니다"
    잘림 = 도우미.면깎기(상자, "위", 5)
    assert abs(잘림.volume - 상자.volume * 25 / 30) < 1, "면 깎기 부피가 다릅니다"
    빈것 = 도우미.속비우기(상자, 2, 3)
    assert 빈것.is_valid and 빈것.volume < 상자.volume * 0.5, "구멍 있는 모양의 속이 비지 않습니다"
    assert 도우미.깎기(Box(10, 10, 10), 1).volume < 1000, "모서리 깎기가 안 됩니다"
    assert any("M4" in 말 for 말 in 맞는나사(4.5)[0]), "4.5mm 구멍에 M4를 찾지 못했습니다"
