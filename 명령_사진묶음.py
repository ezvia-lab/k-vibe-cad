"""여러 방향 사진을 한 장으로(sheet), 빙 도는 움직이는 사진(spin).
말로: "여러 각도로 한 장에 보여줘", "돌아가는 영상(GIF) 만들어줘"."""
import sys
import tempfile
from pathlib import Path

기본방향 = ("비스듬히", "앞", "오른쪽", "위")


def _글꼴(크기):
    from PIL import ImageFont
    for f in ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/NanumGothic.ttf",
              "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"):
        try:
            return ImageFont.truetype(f, 크기)
        except OSError:
            continue
    return ImageFont.load_default()


def _대상(대상):
    """이름 또는 .stl 파일 → (STL 경로, 저장 폴더, 제목, 크기글)"""
    import 명령_그림 as g
    if 대상.lower().endswith(".stl"):
        src = Path(대상)
        if not src.exists():
            sys.exit(f"파일이 없습니다: {대상}")
        out, 제목 = src.parent, src.stem
    else:
        from 명령_출력 import _최신
        r = _최신(대상)
        if r is None:
            sys.exit(1)
        src, out, 제목 = r[1] / "model.stl", r[1], 대상
    V = g._읽기(src)
    mn, mx = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
    d = mx - mn
    return V, out, 제목, f"가로 {d[0]:.1f} x 세로 {d[1]:.1f} x 높이 {d[2]:.1f} mm"


def _옵션(옵션, g, 기본):
    보는, 색말 = [], "민트"
    for o in 옵션:
        if o in g.VIEWS:
            보는.append(o)
        elif o in g.COLORS:
            색말 = o
        else:
            sys.exit(f"'{o}'를 모르겠습니다. 방향: {' '.join(g.VIEWS)} / 색: {' '.join(g.COLORS)}")
    return (보는 or list(기본)), 색말


def 모으기(V, 방향, 색, 칸=480):
    """V(삼각형)를 방향마다 찍어 가로로 2열 격자 한 장으로. PIL 그림 반환."""
    import 명령_그림 as g
    from PIL import Image, ImageDraw
    장 = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, 말 in enumerate(방향):
            p = Path(tmp) / f"{i}.png"
            g.찍기(V, p, g.VIEWS[말], g.COLORS[색], 칸, 칸)
            장.append((말, Image.open(p).convert("RGB")))
    열 = 2 if len(장) > 1 else 1
    줄 = (len(장) + 열 - 1) // 열
    위 = 46
    판 = Image.new("RGB", (열 * 칸, 줄 * 칸 + 위 + 40), (250, 250, 248))
    붓, 글 = ImageDraw.Draw(판), _글꼴(22)
    for i, (말, im) in enumerate(장):
        x, y = (i % 열) * 칸, (i // 열) * 칸 + 위
        판.paste(im, (x, y))
        붓.text((x + 12, y + 8), 말, fill=(90, 96, 100), font=글)
    return 판, 위, 글, 붓


def cmd_sheet(대상="", *옵션):
    """sheet 이름|파일.stl [방향 …] [색]  → 여러 방향을 한 장(PNG)으로, 크기 글 포함"""
    import 명령_그림 as g
    if not 대상:
        sys.exit("예: python kcad.py sheet 이름   또는   sheet 이름 앞 뒤 위 비스듬히 흰색\n"
                 f"방향: {' '.join(g.VIEWS)} / 색: {' '.join(g.COLORS)}")
    방향, 색 = _옵션(옵션, g, 기본방향)
    V, 폴더, 제목, 크기글 = _대상(대상)
    판, 위, 글, 붓 = 모으기(V, 방향, 색)
    붓.text((12, 10), f"{제목}   {크기글}", fill=(40, 44, 48), font=_글꼴(24))
    붓.text((12, 판.size[1] - 32), "실제 3D 파일을 찍은 사진입니다(AI 그림 아님). 색은 보기용, 치수는 참고용.",
            fill=(120, 124, 128), font=_글꼴(18))
    out = 폴더 / f"사진모음_{제목}.png"
    판.save(out)
    print(f"사진 모음: {out}\n방향 {len(방향)}개: {' '.join(방향)}  ({크기글})")
    return out


def cmd_spin(대상="", *옵션):
    """spin 이름|파일.stl [장수 12] [색]  → 한 바퀴 도는 움직이는 사진(GIF)"""
    import 명령_그림 as g
    if not 대상:
        sys.exit("예: python kcad.py spin 이름   또는   spin 이름 18 흰색  (장수는 6~36)")
    장수, 나머지 = 12, []
    for o in 옵션:
        if o.isdigit():
            장수 = max(6, min(36, int(o)))
        else:
            나머지.append(o)
    _, 색 = _옵션(나머지, g, ())
    V, 폴더, 제목, _ = _대상(대상)
    from PIL import Image
    프레임 = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(장수):
            p = Path(tmp) / f"{i}.png"
            g.찍기(V, p, (35 + 360.0 * i / 장수, 25), g.COLORS[색], 420, 420)
            프레임.append(Image.open(p).convert("P", palette=Image.ADAPTIVE))
    out = 폴더 / f"회전_{제목}.gif"
    프레임[0].save(out, save_all=True, append_images=프레임[1:], duration=120, loop=0)
    print(f"회전 사진(GIF): {out}\n{장수}장, 한 바퀴. 실제 3D 파일을 찍은 것입니다(AI 그림 아님).")
    return out


def 자체시험():
    """작은 상자로 모음·회전이 파일로 나오는지 본다."""
    import numpy as np
    import 명령_그림 as g
    from PIL import Image
    a, b = np.zeros(3), np.array([30.0, 20.0, 10.0])
    X = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    P = np.array(X, float) * (b - a)
    면 = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
          (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    V = P[np.array(면)]
    with tempfile.TemporaryDirectory() as tmp:
        stl = Path(tmp) / "상자.stl"
        g._쓰기(V, stl)
        s = cmd_sheet(str(stl), "앞", "위", "흰색")
        with Image.open(s) as im:
            if im.size[0] != 960 or im.size[1] < 480:
                raise RuntimeError("사진 모음 크기가 이상함")
        try:
            cmd_sheet(str(stl), "하늘")
            raise RuntimeError("모르는 방향을 걸러내지 못함")
        except SystemExit:
            pass
        gif = cmd_spin(str(stl), "6")
        with Image.open(gif) as im:
            if getattr(im, "n_frames", 1) != 6:
                raise RuntimeError("회전 사진 장수가 다름")
    print("OK 사진 모음·회전: 통과")


if __name__ == "__main__":
    자체시험()
