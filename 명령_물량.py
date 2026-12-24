"""물량표 명령: bom 이름 [수량] [재료] — 만든 물건의 부품·구멍·무게·재료비를 한 장으로 뽑는다.
kcad.py가 cmd_*를 명령으로 등록한다. 모두 참고용이며 가정값은 어림기준.json이다."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = "※ 참고용이며 안전을 보증하지 않습니다. 업체 견적 금액이 아닙니다."


def _출력():
    return __import__("명령_출력")


def _나사찾기(지름):
    """구멍 지름이 규격 사전의 나사 통과 구멍·나사산 구멍과 가까우면 이름을 돌려준다."""
    try:
        d = json.loads((HERE / "규격.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    for 이름, v in d.items():
        if not isinstance(v, dict) or "나사" not in 이름:
            continue
        for 칸, 말 in (("통과 구멍", "통과 구멍"), ("나사산 낼 구멍", "나사산 낼 구멍")):
            if 칸 in v and abs(float(v[칸]) - 지름) <= 0.15:
                return f"{이름} {말}"
    return ""


def 물량(이름, 수량=1, 재료="PLA"):
    """(제목 줄들, 표 행들, 알림들). 확정본이 있으면 확정본, 없으면 최신 버전."""
    출력 = _출력()
    g = 출력.기준()
    재료 = str(재료).upper()
    if 재료 not in g["재료"]:
        sys.exit("재료는 " + "·".join(g["재료"]) + " 중에서 말해 주세요.")
    r = 출력._최신(이름)
    if not r:
        sys.exit(1)
    path, out, info = r
    알림 = []
    mark = path / "확정.txt"
    if mark.exists():
        확정 = path / "versions" / mark.read_text(encoding="utf-8").strip()
        if (확정 / "info.json").exists():
            out, info = 확정, json.loads((확정 / "info.json").read_text(encoding="utf-8"))
    else:
        알림.append("아직 확정(approve)하지 않아 가장 최근 버전 기준입니다.")
    수량 = max(1, int(수량))
    a = 출력.어림(출력.삼각형읽기(out / "model.stl"), 재료, 20.0, g)
    행 = [("구분", "항목", "한 개", f"수량 {수량}개", "메모")]
    크기 = " x ".join(f"{v:g}" for v in info["크기_mm"])
    행.append(("물건", f"{이름} {info['버전']}", f"{크기} mm", "", f"부피 {info.get('부피_cm3', '?')}cm³, 조각 {info.get('조각수', '?')}개"))
    행.append(("재료", f"{재료} 채움 20%", f"{a['재료_g']}g", f"{a['재료_g'] * 수량:.1f}g",
               f"1kg 약 {g['재료'][재료]['kg당_원']:,}원 가정"))
    행.append(("재료비", "어림(오차 ±30%)", f"{a['재료비_원'][0]:,.0f}~{a['재료비_원'][1]:,.0f}원",
               f"{a['재료비_원'][0] * 수량:,.0f}~{a['재료비_원'][1] * 수량:,.0f}원", "가정, 확인 필요"))
    행.append(("출력 시간", "어림", f"{a['시간_h'][0]}~{a['시간_h'][1]}시간",
               f"{a['시간_h'][0] * 수량:.1f}~{a['시간_h'][1] * 수량:.1f}시간", "프린터 1대 기준, 가정"))
    조각 = sorted(f.name for f in out.glob("*.stl") if f.name.startswith(("부품_", "조각_", "핀")))
    for f in 조각:
        행.append(("부품 파일", f, "1개", f"{수량}개", ""))
    구멍 = info.get("구멍") or []
    묶음 = {}
    for h in 구멍:
        묶음[(h.get("면", "윗면"), h["지름_mm"])] = 묶음.get((h.get("면", "윗면"), h["지름_mm"]), 0) + 1
    for (면, 지름), n in 묶음.items():
        행.append(("구멍", f"{면} 지름 {지름:g}mm", f"{n}개", f"{n * 수량}개", _나사찾기(지름)))
    if not 구멍:
        행.append(("구멍", "찾은 구멍 없음", "0개", "0개", "구멍을 이 도구가 못 찾은 경우도 있음"))
    중요 = info.get("중요") or {}
    if 중요:
        행.append(("꼭 맞아야 하는 치수", ", ".join(f"{k} {v}" for k, v in 중요.items()), "", "", "시험 출력 권장"))
    if info.get("시험조각"):
        행.append(("시험 조각", "본품 전에 1개", "1개", "1개", ""))
    return 행, 알림


def cmd_bom(이름="", 수량="1", 재료="PLA", *_):
    if not 이름:
        print("쓰는 법: bom 이름 [수량] [재료]   예: bom 선반받침 10 PETG")
        return
    try:
        n = int(수량)
        if n < 1:
            raise ValueError
    except ValueError:
        sys.exit("수량은 1 이상의 정수로 말해 주세요.")
    행, 알림 = 물량(이름, n, 재료)
    k = __import__("kcad")
    path = k.project(이름)
    print(f"물량표: {이름} x {n}개 ({재료})")
    for 줄 in 행[1:]:
        print("- " + " | ".join(x for x in 줄 if x))
    for x in 알림:
        print("알림: " + x)
    print(REF)
    print("공사·시공 인력 어림(품셈)은 수치를 싣지 않았습니다. `spec 품셈`으로 어느 기준을 볼지 확인하세요.")
    with open(path / f"물량표_{이름}.csv", "w", encoding="utf-8-sig", newline="") as f:  # 엑셀에서 한글이 안 깨지게
        w = csv.writer(f)
        w.writerows(행)
        w.writerow(("참고", REF))
    print(f"파일: {path / f'물량표_{이름}.csv'} (엑셀로 열림)")


def 자체시험():
    import shutil
    k = __import__("kcad")
    ex = HERE / "examples" / "벽걸이고리"
    if not (ex / "versions" / "v1" / "info.json").exists():
        return print("물량표 시험: examples/벽걸이고리가 없어 건너뜀")
    이름 = "시험물량표"
    dst = k.ROOT / "projects" / 이름
    shutil.rmtree(dst, ignore_errors=True)
    try:
        shutil.copytree(ex, dst)
        행, 알림 = 물량(이름, 3, "PETG")
        assert any(r[0] == "재료비" for r in 행), "재료비 줄이 없습니다"
        assert any(r[0] == "구멍" for r in 행), "구멍 줄이 없습니다"
        assert any("확정" in x for x in 알림), "확정 안내가 없습니다"
        재료줄 = [r for r in 행 if r[0] == "재료"][0]
        assert float(재료줄[2].rstrip("g")) * 3 - float(재료줄[3].rstrip("g")) < 0.3, "수량 곱이 틀립니다"
        try:
            물량(이름, 1, "금")
        except SystemExit:
            pass
        else:
            raise AssertionError("없는 재료를 거절하지 않았습니다")
        print("OK 물량표(bom): 통과")
    finally:
        shutil.rmtree(dst, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    자체시험()
