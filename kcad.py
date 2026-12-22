"""한국형 text-to-cad: 만들기 → 의견 → 수정 → 확정 → 주문서.

  python kcad.py new 이름 "원하는 물건 설명"
  python kcad.py build 이름                 # 새 버전(v1, v2 …) 생성
  python kcad.py feedback 이름 "의견"       # 최신 버전에 의견 기록
  python kcad.py approve 이름 [버전]        # 확정
  python kcad.py order 이름                 # 확정본으로 주문 묶음(zip)
"""
import base64
import datetime
import html
import json
import re
import runpy
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT / "projects"
PLA_DENSITY = 1.24  # g/cm3

TEMPLATE = '''from build123d import *

# 바꿀 수 있는 치수(mm). 의견이 오면 여기부터 고친다.
PARAMS = {"가로": 60, "세로": 40, "높이": 10}


def build():
    p = PARAMS
    return Box(p["가로"], p["세로"], p["높이"])
'''


def safe(name):
    # 이름에 / \ .. C: 같은 게 있으면 폴더 밖에 쓸 수 있으니 막는다.
    if not name or name in (".", "..") or Path(name).name != name or ":" in name:
        sys.exit(f"쓸 수 없는 이름: {name!r} (글자·숫자·_ 만)")
    return name


def project(name):
    for base in (PROJECTS, ROOT / "examples"):
        path = base / safe(name)
        if path.is_dir():
            return path
    sys.exit(f"없는 작업: {name} (먼저 new)")


def versions(path):
    found = [d for d in (path / "versions").glob("v*") if (d / "info.json").exists()]
    return sorted(found, key=lambda d: int(d.name[1:]))


def note(path, text):
    stamp = datetime.datetime.now().strftime("%m-%d %H:%M")
    with open(path / "기록.md", "a", encoding="utf-8") as f:
        f.write(f"- {stamp} {text}\n")


def cmd_new(name, request="", *_):
    path = PROJECTS / safe(name)
    if path.exists():
        sys.exit(f"이미 있음: {name}")
    path.mkdir(parents=True)
    (path / "model.py").write_text(TEMPLATE, encoding="utf-8")
    note(path, f"요청: {request}")
    print(f"만듦: {path / 'model.py'}")


def cmd_build(name, *_):
    try:
        from build123d import export_step, export_stl
    except ImportError:
        sys.exit("build123d가 없습니다. README의 '설치'를 먼저 하고 .venv\\Scripts\\python 으로 실행하세요.")

    path = project(name)
    module = runpy.run_path(str(path / "model.py"))
    shape = module["build"]()
    valid = shape.is_valid() if callable(shape.is_valid) else shape.is_valid  # 버전마다 다름
    if not valid or shape.volume <= 0:
        sys.exit("모양이 깨졌습니다. model.py를 고치세요.")

    done = versions(path)
    number = int(done[-1].name[1:]) + 1 if done else 1
    out = path / "versions" / f"v{number}"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(path / "model.py", out / "model.py")
    # 3D 엔진이 한글 경로에 저장하지 못해 임시 폴더에 만든 뒤 옮긴다.
    with tempfile.TemporaryDirectory() as tmp:
        for filename, export in (("model.stl", export_stl), ("model.step", export_step)):
            export(shape, str(Path(tmp) / filename))
            shutil.move(str(Path(tmp) / filename), str(out / filename))

    size = shape.bounding_box().size
    info = {
        "버전": f"v{number}",
        "크기_mm": [round(size.X, 1), round(size.Y, 1), round(size.Z, 1)],
        "부피_cm3": round(shape.volume / 1000, 1),
        "최대무게_g": round(shape.volume / 1000 * PLA_DENSITY, 1),
        "조각수": len(shape.solids()),
        "치수": module.get("PARAMS", {}),
    }
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    title = f"{name} v{number}"
    fill = {  # HTML 자리는 html.escape, 스크립트 자리는 JSON(</script> 끊김 방지)
        "__TITLE__": html.escape(title),
        "__TITLE_JS__": json.dumps(title).replace("<", "\\u003c"),
        "__SUMMARY__": html.escape(f"크기 {' × '.join(map(str, info['크기_mm']))} mm · 최대 {info['최대무게_g']} g(PLA 꽉 채움 기준)"
                                   f" · 인치 {' × '.join(f'{v / 25.4:.2f}' for v in info['크기_mm'])}"),
        "__STL__": base64.b64encode((out / "model.stl").read_bytes()).decode(),
    }
    viewer = (ROOT / "viewer.html").read_text(encoding="utf-8")
    page = re.sub("|".join(sorted(fill, key=len, reverse=True)), lambda m: fill[m.group()], viewer)  # 한 번에 치환
    (out / "preview.html").write_text(page, encoding="utf-8")

    note(path, f"v{number} 생성 {info['크기_mm']}")
    if info["조각수"] > 1:
        print(f"주의: 조각이 {info['조각수']}개로 떨어져 있습니다.")
    print(f"v{number}: {out / 'preview.html'}")


def cmd_feedback(name, text="", *_):
    path = project(name)
    done = versions(path)
    if not done or not text:
        sys.exit("버전이 있어야 하고 의견이 비면 안 됩니다.")
    note(path, f"{done[-1].name} 의견: {text}")
    (path / "확정.txt").unlink(missing_ok=True)  # 새 의견이 오면 확정 해제
    print(f"{done[-1].name}에 의견 기록. model.py를 고친 뒤 build 하세요.")


def cmd_approve(name, version="", *_):
    path = project(name)
    names = [d.name for d in versions(path)]
    version = version or (names[-1] if names else "")
    if version not in names:
        sys.exit(f"없는 버전: {version}")
    (path / "확정.txt").write_text(version, encoding="utf-8")
    note(path, f"{version} 확정")
    print(f"{version} 확정")


def cmd_order(name, *_):
    path = project(name)
    mark = path / "확정.txt"
    if not mark.exists():
        sys.exit("확정 전입니다. approve 먼저.")
    out = path / "versions" / safe(mark.read_text(encoding="utf-8").strip())
    info = json.loads((out / "info.json").read_text(encoding="utf-8"))
    sheet = (
        f"[3D 프린트 견적 요청]\n물건: {name} ({info['버전']})\n"
        f"크기: {' x '.join(map(str, info['크기_mm']))} mm ({' x '.join(f'{v / 25.4:.2f}' for v in info['크기_mm'])} inch)\n부피: {info['부피_cm3']} cm3\n"
        "재질: (PLA / PETG / ABS)\n색상:\n수량:\n납기:\n첨부: model.stl, model.step\n"
    )
    target = path / f"주문_{name}_{info['버전']}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(out / "model.stl", "model.stl")
        z.write(out / "model.step", "model.step")
        z.writestr("견적요청서.txt", sheet)
    note(path, f"{info['버전']} 주문 묶음 생성")
    print(f"{target}\n업체에 직접 보내세요(자동 발송 없음). 업체 목록: vendors.json")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    commands = {k[4:]: v for k, v in globals().items() if k.startswith("cmd_")}
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
