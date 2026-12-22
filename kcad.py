"""한국형 text-to-cad: 만들기 → 의견 → 수정 → 확정 → 주문서.

  python kcad.py new 이름 "원하는 물건 설명"
  python kcad.py open 이름 파일.step        # 기존 캐드 파일(STEP·STL) 열기
  python kcad.py serve 이름                 # 전문가형: 화면에서 값 넣고 다시 만들기
  python kcad.py check 이름                 # 출력하기 전 자동 점검
  python kcad.py build 이름                 # 새 버전(v1, v2 …) 생성
  python kcad.py feedback 이름 "의견"       # 최신 버전에 의견 기록
  python kcad.py approve 이름 [버전]        # 확정
  python kcad.py order 이름                 # 확정본으로 주문 묶음(zip)
"""
import ast
import base64
import datetime
import html
import json
import math
import re
import runpy
import shutil
import struct
import sys
import tempfile
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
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


# 가져온 캐드 파일용. 3D 엔진이 한글 경로를 못 읽어 임시 폴더에 복사해 연다.
OPEN_TEMPLATE = '''import shutil
import tempfile
from pathlib import Path

from build123d import *

# 배율: 1이면 원본 크기. 구멍 추가·자르기 같은 수정은 build() 안에 덧붙인다.
PARAMS = {"배율": 1.0}
SOURCE = Path(__file__).resolve().parent / "원본__EXT__"


def load():
    with tempfile.TemporaryDirectory() as tmp:
        copy = shutil.copy(SOURCE, Path(tmp) / "source__EXT__")
        if copy.suffix == ".stl":
            shapes = Mesher().read(copy)
            return shapes[0] if len(shapes) == 1 else Compound(children=shapes)
        return import_step(copy)


def build():
    return scale(load(), PARAMS["배율"])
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


def cmd_open(name, source="", *_):
    source = Path(source)
    ext = {".step": ".step", ".stp": ".step", ".stl": ".stl"}.get(source.suffix.lower())
    if not ext or not source.is_file():
        sys.exit("STEP(.step .stp) 또는 STL 파일을 지정하세요. DWG·DXF는 아직 안 됩니다.")
    path = PROJECTS / safe(name)
    if path.exists():
        sys.exit(f"이미 있음: {name}")
    path.mkdir(parents=True)
    shutil.copy(source, path / f"원본{ext}")
    (path / "model.py").write_text(OPEN_TEMPLATE.replace("__EXT__", ext), encoding="utf-8")
    note(path, f"가져온 파일: {source.name}")
    cmd_build(name)


def set_params(source, changes):
    """model.py의 PARAMS에서 바뀐 값만 갈아 끼운다(주석·줄 모양은 그대로)."""
    node = next((n.value for n in ast.parse(source).body if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", "") == "PARAMS" for t in n.targets)), None)
    if not isinstance(node, ast.Dict):
        raise ValueError("model.py에 PARAMS = {...} 가 없습니다.")
    lines = source.encode("utf-8").splitlines(keepends=True)
    start = [0]
    for line in lines:
        start.append(start[-1] + len(line))
    data, edits = b"".join(lines), []
    for key, value in zip(node.keys, node.values):
        name = ast.literal_eval(key)
        if name not in changes:
            continue
        old, new = ast.literal_eval(value), changes[name]
        if isinstance(old, str):
            ok = isinstance(new, str) and len(new) <= 100
        else:
            ok = type(new) in (int, float) and math.isfinite(new) and abs(new) <= 100000
        if not ok:
            raise ValueError(f"{name}: 넣을 수 없는 값")
        if new != old:
            edits.append((start[value.lineno - 1] + value.col_offset,
                          start[value.end_lineno - 1] + value.end_col_offset, repr(new).encode("utf-8")))
    for a, b, text in sorted(edits, reverse=True):
        data = data[:a] + text + data[b:]
    return data.decode("utf-8")


def cmd_serve(name, port="8770", *_):
    path, port = project(name), int(port)
    if not versions(path):
        cmd_build(name)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="text/plain"):
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in hosts or self.path != "/":
                return self.reply(404, b"")
            self.reply(200, (versions(path)[-1] / "preview.html").read_bytes(), "text/html")

        def do_POST(self):
            # 다른 웹사이트가 몰래 값을 바꾸지 못하게 주소·형식을 확인한다.
            origin = self.headers.get("Origin")
            if (self.headers.get("Host") not in hosts or self.path != "/build"
                    or self.headers.get("Content-Type") != "application/json"
                    or (origin and origin.removeprefix("http://") not in hosts)):
                return self.reply(403, b"")
            model = path / "model.py"
            before = model.read_text(encoding="utf-8")
            try:
                changes = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 10000)))
                model.write_text(set_params(before, changes), encoding="utf-8")
                cmd_build(name)
                (path / "확정.txt").unlink(missing_ok=True)
                self.reply(200, b"ok")
            except (Exception, SystemExit) as error:
                model.write_text(before, encoding="utf-8")  # 실패하면 원래대로
                self.reply(400, f"이 값으로는 만들 수 없습니다. {error}".encode("utf-8"))

    print(f"전문가형 화면: http://127.0.0.1:{port}  (끝내려면 Ctrl+C)", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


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
        "__SUMMARY__": html.escape(f"최대 {info['최대무게_g']} g(PLA 꽉 채움 기준)"),
        "__INFO_JS__": json.dumps(info, ensure_ascii=False).replace("<", "\\u003c"),
        "__STL__": base64.b64encode((out / "model.stl").read_bytes()).decode(),
    }
    viewer = (ROOT / "viewer.html").read_text(encoding="utf-8")
    page = re.sub("|".join(sorted(fill, key=len, reverse=True)), lambda m: fill[m.group()], viewer)  # 한 번에 치환
    (out / "preview.html").write_text(page, encoding="utf-8")

    note(path, f"v{number} 생성 {info['크기_mm']}")
    if info["조각수"] > 1:
        print(f"주의: 조각이 {info['조각수']}개로 떨어져 있습니다.")
    print(f"v{number}: {out / 'preview.html'}")


def overhang(stl):
    """받침 없이 뽑기 어려운 면(수직에서 45도 넘게 매달림, 바닥 면 제외)의 넓이 mm2."""
    data = stl.read_bytes()
    faces = [struct.unpack_from("<12f", data, 84 + i * 50) for i in range(struct.unpack_from("<I", data, 80)[0])]
    floor = min(z for f in faces for z in f[5::3])
    total = 0.0
    for f in faces:
        a, b, c = f[3:6], f[6:9], f[9:12]
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.hypot(*n)
        if length and n[2] / length < -0.72 and max(a[2], b[2], c[2]) > floor + 0.1:
            total += length / 2
    return total


def cmd_check(name, *_):
    path = project(name)
    done = versions(path)
    if not done:
        sys.exit("build 먼저.")
    info = json.loads((done[-1] / "info.json").read_text(encoding="utf-8"))
    size, area = info["크기_mm"], overhang(done[-1] / "model.stl")
    found = []
    if info["조각수"] > 1:
        found.append(f"조각이 {info['조각수']}개로 떨어져 있습니다.")
    if sorted(size)[0] < 1.2:
        found.append("가장 얇은 방향이 1.2mm보다 작습니다.")
    if any(s > limit for s, limit in zip(sorted(size), (220, 220, 250))):
        found.append("흔한 가정용 프린터(220×220×250mm)보다 큽니다. 나눠 뽑거나 업체에 확인하세요.")
    if area > 100:
        found.append(f"받침이 필요할 수 있는 면이 약 {area / 100:.1f} cm2 있습니다.")
    print(f"{done[-1].name} 점검 ({' x '.join(map(str, size))} mm)")
    print("\n".join("- " + t for t in found) or "- 자동 점검에서 걸린 것 없음")
    print("벽 두께·틈·힘 받는 방향은 자동으로 못 봅니다. 설계지침.md 기준으로 AI가 확인하세요.")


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
