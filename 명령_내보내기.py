"""내보내기: export 이름 [3mf]  — 최신(확정했으면 확정본) 모양을 3MF로도 저장한다.
3MF는 단위(mm)가 파일에 적혀 있어 슬라이서·업체에서 크기가 어긋나는 일이 적다. 색·재질은 넣지 않는다.
kcad.py가 cmd_*를 명령으로 등록한다. kcad는 함수 안에서 늦게 불러온다."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

REF = "※ 참고용이며 안전을 보증하지 않습니다."

CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                 '</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')


def _kcad():
    import kcad  # 늦게 불러온다(순환 방지)
    return kcad


def _점과면(V):
    """삼각형 배열 (N,3,3) → 겹친 점을 합친 점 목록과 면 번호. 찌그러진(점이 겹치는) 삼각형은 뺀다."""
    import numpy as np
    P = np.round(np.asarray(V, dtype=np.float64).reshape(-1, 3), 5)
    점, 번호 = np.unique(P, axis=0, return_inverse=True)
    면 = 번호.reshape(-1).reshape(-1, 3)
    좋음 = (면[:, 0] != 면[:, 1]) & (면[:, 1] != 면[:, 2]) & (면[:, 0] != 면[:, 2])
    return 점, 면[좋음], int((~좋음).sum())


def 삼mf쓰기(V, 파일):
    """삼각형 배열을 3MF(mm)로 쓴다. (점 수, 면 수, 뺀 면 수)를 돌려준다."""
    점, 면, 뺌 = _점과면(V)
    if len(면) == 0:
        raise ValueError("면이 없습니다")
    줄 = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
         '<resources><object id="1" type="model"><mesh><vertices>']
    줄.extend(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in 점.tolist())
    줄.append('</vertices><triangles>')
    줄.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in 면.tolist())
    줄.append('</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    with tempfile.TemporaryDirectory() as tmp:  # 영문 임시 폴더에 쓰고 옮긴다
        t = Path(tmp) / "m.3mf"
        with zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", CONTENT_TYPES)
            z.writestr("_rels/.rels", RELS)
            z.writestr("3D/3dmodel.model", "".join(줄).encode("utf-8"))
        Path(파일).write_bytes(t.read_bytes())
    return len(점), len(면), 뺌


def cmd_export(이름="", 형식="3mf", *_):
    """export 이름 [3mf] — 최신(확정했으면 확정본) model.stl을 model.3mf로도 저장"""
    if not 이름:
        print("쓰는 법: export 이름 [3mf]   (확정한 버전이 있으면 그것을, 없으면 최신 버전을 3MF로 저장합니다)")
        return
    if str(형식).lower() != "3mf":
        print("지금은 3mf만 내보냅니다. STL·STEP은 build·take 때 versions 폴더에 이미 만들어집니다.")
        return
    k = _kcad()
    path = k.project(이름)
    done = k.versions(path)
    if not done:
        sys.exit("먼저 build(또는 take)를 실행하세요.")
    out = done[-1]
    mark = path / "확정.txt"
    if mark.exists():
        확정 = path / "versions" / k.safe(mark.read_text(encoding="utf-8").strip())
        if (확정 / "model.stl").exists():
            out = 확정
    stl = out / "model.stl"
    if not stl.exists():
        sys.exit(f"{out.name}에 model.stl이 없습니다.")
    import 명령_그림 as g
    try:
        V = g._읽기(stl)
        점, 면, 뺌 = 삼mf쓰기(V, out / "model.3mf")
    except SystemExit:
        raise
    except Exception as e:
        sys.exit(f"3MF로 저장하지 못했습니다({type(e).__name__}: {e}). model.stl이 깨졌을 수 있습니다.")
    k.note(path, f"{out.name} 3MF 내보내기: 점 {점}, 면 {면}")
    print(f"저장했습니다: {out / 'model.3mf'}")
    print(f"- 단위는 mm로 적혀 있고, 점 {점:,}개·면 {면:,}개입니다" + (f"(찌그러진 면 {뺌}개는 뺐습니다)." if 뺌 else "."))
    print("- 색·재질은 들어가지 않습니다(모양만). 주문 묶음(order)에도 이 파일이 함께 들어갑니다.")
    print(REF)


def 자체시험():
    import contextlib
    import io
    import os
    import numpy as np
    import 명령_받기 as r
    os.environ["KCAD_NO_LOG"] = "1"
    k = _kcad()
    old = k.PROJECTS
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        k.PROJECTS = tmp / "projects"
        (k.PROJECTS / "상자" / "versions" / "v1").mkdir(parents=True)
        P, F = r._상자(np, (10.0, 20.0, 30.0))
        import 명령_그림 as g
        g._쓰기(P[F], k.PROJECTS / "상자" / "versions" / "v1" / "model.stl")
        (k.PROJECTS / "상자" / "versions" / "v1" / "info.json").write_text(json.dumps({"버전": "v1"}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_export("상자")
        f = k.PROJECTS / "상자" / "versions" / "v1" / "model.3mf"
        if not f.exists():
            raise RuntimeError("model.3mf가 안 만들어짐")
        알림 = []
        V, 단 = r.읽기_3mf(f.read_bytes(), 알림)
        if len(V) != 12 or 단 != 1.0:
            raise RuntimeError(f"3MF 다시 읽기 이상: 면 {len(V)}, 단위 {단}")
        크기 = V.reshape(-1, 3).max(0) - V.reshape(-1, 3).min(0)
        if np.abs(크기 - [10, 20, 30]).max() > 1e-3:
            raise RuntimeError(f"3MF 크기 이상 {크기}")
        with zipfile.ZipFile(f) as z:
            if sorted(z.namelist()) != ["3D/3dmodel.model", "[Content_Types].xml", "_rels/.rels"]:
                raise RuntimeError(f"3MF 구성 이상 {z.namelist()}")
        # 없는 작업·모르는 형식은 친절히
        try:
            cmd_export("없는작업")
            raise RuntimeError("없는 작업인데 통과")
        except SystemExit:
            pass
        with contextlib.redirect_stdout(buf):
            cmd_export("상자", "step")
    k.PROJECTS = old
