"""자가 발전 고리: 사용 기록, 의견 창구(idea), 돌아보기(review), 시험(selftest).
개인정보는 남기지 않는다. 외부로 보내는 일은 하지 않는다(내보내기도 파일만 만든다)."""
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

폴더 = Path(__file__).resolve().parent  # 시험할 때는 임시 폴더로 바꿔 쓴다


def _now():
    return datetime.datetime.now()


def _read_jsonl(path):
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return rows


def _clean_error(text):
    """오류 글에서 경로·긴 글을 걷어 낸다(60자 이내)."""
    text = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*", "<경로>", str(text))
    text = re.sub(r"[\w.\-가-힣]*[\\/][^\s'\"]*", "<경로>", text)
    text = re.sub(r"\S+@\S+", "<메일>", text)
    text = re.sub(r"\d[\d\- ]{5,}\d", "#", text)  # 전화번호·긴 숫자
    return text.replace("\n", " ")[:60]


def 기록(명령, 인자=(), 결과="성공", 초=0.0, 오류=""):
    """명령 하나를 사용기록.jsonl에 한 줄 남긴다. 의견 글·경로·이름은 남기지 않는다. 실패해도 조용히 넘어간다."""
    try:
        if os.environ.get("KCAD_NO_LOG"):
            return
        인자 = [str(a) for a in (인자 or ())]
        row = {"시각": _now().isoformat(timespec="seconds"), "명령": str(명령)[:20]}
        if str(명령) in ("idea", "feedback"):
            인자 = 인자[:1] if str(명령) == "feedback" else []  # 의견 글은 남기지 않는다
        if 인자:
            for base in (폴더 / "projects", 폴더 / "examples"):
                if (base / 인자[0]).is_dir() and re.fullmatch(r"[\w가-힣\-]{1,40}", 인자[0]):
                    row["프로젝트"] = 인자[0]
                    break
        missing = isinstance(결과, str) and "사전에 없" in 결과
        failed = (결과 in (False, "실패")) or bool(오류)
        row["결과"] = "실패" if failed else "성공"
        if failed:
            row["오류"] = _clean_error(오류 or "알 수 없음")
        if missing and str(명령) == "spec" and 인자:
            row["못찾음"] = " ".join(인자)[:30]
        row["초"] = round(float(초 or 0), 2)
        with open(폴더 / "사용기록.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _stamp():
    return _now().strftime("%Y-%m-%d %H:%M")


def _summary(rows):
    cmds = Counter(r.get("명령") for r in rows)
    fails = Counter(r.get("명령") for r in rows if r.get("결과") == "실패")
    miss = Counter(r["못찾음"] for r in rows if r.get("못찾음"))
    return cmds, fails, miss


def _ideas():
    path = 폴더 / "의견함.md"
    try:
        return [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("- ")]
    except OSError:
        return []


def cmd_idea(*글):
    """도구에 바라는 점·불편을 적어 둔다. idea 내보내기: 배포자에게 보낼 파일을 만든다."""
    text = " ".join(글).strip()
    if text == "내보내기":
        return _export()
    if text:
        with open(폴더 / "의견함.md", "a", encoding="utf-8") as f:
            f.write(f"- {_stamp()} | {' '.join(text.split())}\n")
        print("적어 두었습니다. 주 1회 돌아볼 때 반영 후보로 올라갑니다.")
        return
    print("도구에 바라는 점은 이렇게 적어 주세요: idea 바라는 점\n모아서 배포자에게 보내려면: idea 내보내기")
    last = _ideas()[-5:]
    print("최근 의견 " + (f"{len(last)}건" if last else "없음"))
    for line in last:
        print(line)


def _export():
    rows = _read_jsonl(폴더 / "사용기록.jsonl")
    cmds, fails, miss = _summary(rows)
    ideas = _ideas()
    lines = [f"[말로캐딩 의견 보내기] {_stamp()}", "", f"== 의견 {len(ideas)}건 =="]
    lines += ideas or ["(없음)"]
    lines += ["", f"== 사용 요약 (기록 {len(rows)}건, 이름·연락처·의견 글 없음) =="]
    lines += [f"- {c}: {n}회" + (f" (실패 {fails[c]}회)" if fails[c] else "") for c, n in cmds.most_common()] or ["(기록 없음)"]
    if miss:
        lines.append("- 사전에 없어 못 찾은 규격: " + ", ".join(f"{k} {n}회" for k, n in miss.most_common(10)))
    (폴더 / "의견_보내기.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        dest = json.loads((폴더 / "창구.json").read_text(encoding="utf-8")).get("보낼곳", "").strip()
    except (OSError, ValueError):
        dest = ""
    print(f"만들었습니다: {폴더 / '의견_보내기.txt'}")
    print(f"이 파일을 {dest}로 보내 주세요. 자동으로 보내지지는 않습니다." if dest
          else "보낼 곳은 아직 정해지지 않았습니다. 파일만 만들어 두었습니다.")


JOSA = ("에서", "으로", "에게", "이", "가", "은", "는", "을", "를", "의", "에", "도", "로", "과", "와", "만", "요")
STOP = {"있는", "하는", "같은", "그리고", "하고", "싶어요", "싶어", "좀", "너무", "조금", "있으면", "합니다", "해주세요", "해줘", "때문"}


def _words(text):
    for w in re.findall(r"[가-힣]{2,}", text):
        for j in JOSA:
            if w.endswith(j) and len(w) - len(j) >= 2:
                w = w[: -len(j)]
                break
        if len(w) >= 2 and w not in STOP:
            yield w


def _log_date(stamp):
    """기록.md의 '12-23 07:58'에 해마다를 붙인다(미래면 작년)."""
    try:
        d = datetime.datetime.strptime(f"{_now().year} {stamp}", "%Y %m-%d %H:%M")
        return d if d <= _now() else d.replace(year=d.year - 1)
    except ValueError:
        return None


def cmd_review(일수="7"):
    """최근 N일의 기록을 돌아보고 개선후보.md를 쓴다."""
    try:
        days = max(1, int(일수))
    except ValueError:
        days = 7
    since = _now() - datetime.timedelta(days=days)
    rows = [r for r in _read_jsonl(폴더 / "사용기록.jsonl") if str(r.get("시각", "")) >= since.isoformat(timespec="seconds")]
    cmds, fails, miss = _summary(rows)
    errs = Counter((r.get("명령"), str(r.get("오류", "")).split(":")[0]) for r in rows if r.get("결과") == "실패")

    versions, opinions, warns, notes = Counter(), Counter(), Counter(), []
    for base in (폴더 / "projects", 폴더 / "examples"):
        for p in sorted(base.glob("*")) if base.is_dir() else []:
            try:
                for line in (p / "기록.md").read_text(encoding="utf-8").splitlines():
                    m = re.match(r"- (\d\d-\d\d \d\d:\d\d) (.*)", line)
                    d = _log_date(m.group(1)) if m else None
                    if not d or d < since:
                        continue
                    if "생성" in m.group(2):
                        versions[p.name] += 1
                    elif "의견:" in m.group(2):
                        opinions[p.name] += 1
                        notes.append(m.group(2).split("의견:", 1)[1])
            except OSError:
                pass
            infos = sorted((p / "versions").glob("v*/info.json"), key=lambda f: int(f.parent.name[1:]) if f.parent.name[1:].isdigit() else 0)
            if infos:
                try:
                    for w in json.loads(infos[-1].read_text(encoding="utf-8")).get("점검", []):
                        if re.search("않았습니다|찾지 못|안정적", w):
                            continue  # 정상 안내문은 경고로 세지 않는다
                        warns[re.sub(r"[\d.]+", "#", w)[:50]] += 1
                except (OSError, ValueError):
                    pass
    ideas = []
    for line in _ideas():
        m = re.match(r"- (\d{4}-\d\d-\d\d) \d\d:\d\d \| (.*)", line)
        if m and m.group(1) >= since.strftime("%Y-%m-%d"):
            ideas.append(m.group(2))
    words = Counter(w for t in ideas + notes for w in _words(t))

    cands = []
    for (c, e), n in errs.most_common():
        if n >= 2:
            cands.append(f"`{c}` 명령의 오류({e or '종류 불명'}) 줄이기 · 실패 {n}회")
    for k, n in miss.most_common():
        if n >= 2:
            cands.append(f"규격 사전에 '{k}' 추가 · 못 찾음 {n}회")
    for name, n in versions.most_common():
        if n >= 4:
            cands.append(f"'{name}'처럼 여러 번 고치는 물건을 한 번에 맞추도록 지침 보강 · 버전 {n}개, 의견 {opinions[name]}건")
    for w, n in warns.most_common():
        if n >= 2:
            cands.append(f"점검 경고 '{w}' 자동 대응 · {n}개 물건에서 뜸")
    for w, n in words.most_common():
        if n >= 3:
            cands.append(f"의견에 자주 나온 '{w}' 관련 기능 검토 · {n}회")
    cands = cands[:5]

    total = len(rows) + sum(versions.values()) + len(ideas)
    out = [f"# 개선 후보", f"작성: {_stamp()} · 기간: 최근 {days}일 ({since:%Y-%m-%d} ~ 오늘)", "",
           f"## 많이 쓴 명령 (기록 {len(rows)}건)"]
    out += [f"- {c}: {n}회" + (f" (실패 {fails[c]}회)" if fails[c] else "") for c, n in cmds.most_common(5)] or ["- 없음"]
    out += ["", "## 자주 실패한 명령·오류"] + ([f"- {c}: {e or '종류 불명'} {n}회" for (c, e), n in errs.most_common(5)] or ["- 없음"])
    out += ["", "## 사전에 없어 못 찾은 규격"] + ([f"- {k}: {n}회" for k, n in miss.most_common(5)] or ["- 없음"])
    out += ["", "## 물건별 버전·의견 (버전이 많으면 한 번에 못 맞춘 물건)"]
    out += [f"- {k}: 버전 {n}개, 의견 {opinions[k]}건" for k, n in versions.most_common(5)] or ["- 없음"]
    out += ["", "## 의견에 자주 나온 낱말"] + ([f"- {w}: {n}회" for w, n in words.most_common(5)] or ["- 없음"])
    out += ["", "## 자주 뜬 점검 경고"] + ([f"- {w}: {n}곳" for w, n in warns.most_common(3)] or ["- 없음"])
    out += ["", "## 개선 후보 (5개 이내)"]
    if cands:
        out += [f"{i}. {c}" for i, c in enumerate(cands, 1)]
    else:
        out += [f"- 자료가 아직 적습니다(기록 {total}건). 억지로 후보를 만들지 않았습니다."]
    (폴더 / "개선후보.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"최근 {days}일 돌아보기 (기록 {len(rows)}건, 물건 버전 {sum(versions.values())}개, 의견 {len(ideas)}건)")
    if cmds:
        print("많이 쓴 명령: " + ", ".join(f"{c} {n}회" for c, n in cmds.most_common(3)))
    if errs:
        print("자주 실패: " + ", ".join(f"{c}({e or '?'}) {n}회" for (c, e), n in errs.most_common(2)))
    if miss:
        print("못 찾은 규격: " + ", ".join(f"{k} {n}회" for k, n in miss.most_common(3)))
    print(f"개선 후보 {len(cands)}개" if cands else f"자료가 아직 적습니다(기록 {total}건)")
    print(f"자세한 내용: {폴더 / '개선후보.md'}")


def _quiet(fn, *args):
    """함수를 조용히 돌려 (성공 여부, 설명)을 돌려준다."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            fn(*args)
        return True, ""
    except SystemExit as stop:
        return (not stop.code), str(stop.code or "")[:50]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"[:50]


시험묶음 = ("물건", "받기", "그림", "나머지")  # 묶음마다 임시 폴더가 따로라 한꺼번에 돌려도 섞이지 않는다
묶음표 = "##묶음결과 "


def cmd_selftest(*말):
    """고친 뒤 안 깨졌는지 시험한다. 네 묶음을 동시에 돌리고 결과를 모은다(selftest 순서대로 = 하나씩)."""
    if "순서대로" in 말:
        return _selftest_묶음(시험묶음)
    if 말:
        return _selftest_묶음(말, 표=True)
    import subprocess
    start = time.time()
    환경 = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "KCAD_NO_LOG": "1"}
    일들 = [(이름, subprocess.Popen([sys.executable, str(폴더 / "kcad.py"), "selftest", 이름], cwd=폴더, env=환경,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace")) for 이름 in 시험묶음]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(len(일들)) as 일꾼:
        글들 = list(일꾼.map(lambda 일: 일[1].communicate()[0], 일들))
    rows = []
    for (이름, _), 글 in zip(일들, 글들):
        표줄 = [줄 for 줄 in 글.splitlines() if 줄.startswith(묶음표)]
        if 표줄:
            rows += [tuple(r) for r in json.loads(표줄[-1][len(묶음표):])]
        else:  # 묶음이 도중에 죽으면 빠뜨리지 않고 실패로 센다
            rows.append((f"묶음 {이름}", "실패 " + (글.strip().splitlines() or ["아무 말 없이 멈춤"])[-1][:80]))
    _결과출력(rows, start)


def _결과출력(rows, start):
    for name, state in rows:
        print(f"{'O' if state == '통과' else '-' if state == '없음' else 'X'} {name}: {state}")
    n = sum(s.startswith("실패") for _, s in rows)
    print(f"걸린 시간 {time.time() - start:.0f}초")
    print(f"실패 {n}건" if n else "모두 통과")


def _selftest_묶음(묶음들, 표=False):
    """고른 묶음만 돈다. examples는 임시 폴더에 복사해 돌려 진짜 projects를 건드리지 않는다."""
    import importlib
    모름 = [m for m in 묶음들 if m not in 시험묶음]
    if 모름:
        sys.exit(f"모르는 묶음: {' '.join(모름)} (있는 묶음: {' '.join(시험묶음)}, 순서대로)")
    start = time.time()
    os.environ["KCAD_NO_LOG"] = "1"
    rows = []
    if str(폴더) not in sys.path:
        sys.path.insert(0, str(폴더))
    try:
        import kcad
    except Exception as e:
        print(f"kcad 불러오기 실패: {e}\n실패 1건")
        return
    old = kcad.PROJECTS
    tmp = Path(tempfile.mkdtemp(prefix="kcad_selftest_"))
    try:
        kcad.PROJECTS = tmp
        for ex in sorted((폴더 / "examples").glob("*")):
            if "물건" not in 묶음들 or not (ex / "model.py").exists():
                continue
            dst = tmp / ex.name
            dst.mkdir()
            shutil.copy(ex / "model.py", dst / "model.py")
            t = time.time()
            ok, why = _quiet(kcad.cmd_build, ex.name)
            if ok:
                ok, why = _quiet(kcad.cmd_check, ex.name)
            rows.append((f"물건 {ex.name} build·check ({time.time() - t:.0f}초)", "통과" if ok else "실패 " + why))
        kcad.PROJECTS = old
        mods = {}
        for m in ("명령_심화", "명령_그물", "명령_시제품", "명령_면수", "명령_되살리기", "명령_기계", "명령_대조",
              "도우미", "명령_출력", "명령_건축", "명령_주차", "명령_도면", "명령_그림", "명령_받기", "명령_내보내기", "명령_물량", "명령_기준", "명령_사진묶음", "명령_인쇄성", "명령_캐드", "명령_수정"):
            try:
                mods[m] = importlib.import_module(m)
            except ImportError:
                mods[m] = None
            except Exception as e:
                mods[m] = e
        calls = [("도우미", "모형치수", (100, 100)), ("명령_건축", "cmd_scale", ("100", "200")),
                 ("명령_건축", "cmd_site", ("330", "165", "495")), ("명령_출력", "cmd_material", ("햇빛",)),
                 ("명령_주차", "cmd_parking", ("60", "40")), ("명령_주차", "cmd_parking", ("500대",)),
                 ("명령_도면", "cmd_read", ("examples/도면판/원본.dxf",)),
                 ("명령_그림", "자체시험", ()),
                 ("명령_받기", "자체시험", ()),
                 ("명령_내보내기", "자체시험", ()),
                 ("명령_물량", "자체시험", ()),
                 ("명령_기준", "자체시험", ()),
                 ("명령_사진묶음", "자체시험", ()),
                 ("명령_인쇄성", "자체시험", ()),
                 ("명령_수정", "자체시험", ()),
                 ("명령_캐드", "자체시험", ()),
                 ("명령_심화", "자체시험", ()),
                 ("명령_그물", "자체시험", ()),
                 ("명령_시제품", "자체시험", ()),
                 ("명령_면수", "자체시험", ()),
                 ("명령_되살리기", "자체시험", ()),
                 ("명령_기계", "자체시험", ()),
                 ("명령_대조", "자체시험", ())]
        for m, fn, args in calls:
            if {"명령_받기": "받기", "명령_그림": "그림", "명령_사진묶음": "그림"}.get(m, "나머지") not in 묶음들:
                continue
            mod = mods[m]
            label = f"{m}.{fn}"
            if isinstance(mod, Exception):
                rows.append((label, f"실패 불러오기 {mod}"[:50]))
            elif mod is None or not hasattr(mod, fn):
                rows.append((label, "없음"))
            else:
                ok, why = _quiet(getattr(mod, fn), *args)
                rows.append((label, "통과" if ok else "실패 " + why))
        if "나머지" in 묶음들:
            ok, why = _quiet(kcad.cmd_spec, "M4")
            rows.append(("spec M4", "통과" if ok else "실패 " + why))
            try:
                찾음, _ = kcad.printer_bed("X1 Carbon")
                rows.append(("프린터 별칭 X1 Carbon", "통과" if 찾음 and 찾음[1] == (256, 256, 256) else f"실패 {찾음}"[:50]))
            except Exception as e:
                rows.append(("프린터 별칭 X1 Carbon", f"실패 {type(e).__name__}: {e}"[:50]))
            try:
                import build123d as bd
                건축 = mods["명령_건축"]
                상자 = bd.Box(60, 40, 30) - bd.Pos(10, 5, 0) * bd.Cylinder(2, 40) \
                    - bd.Pos(-15, 0, 5) * (bd.Rot(90, 0, 0) * bd.Cylinder(3, 50))
                면 = sorted(h[0] for h in 건축.holes_of(상자))
                rows.append(("옆면 구멍 찾기", "통과" if 면 == ["앞면", "윗면"] else f"실패 {면}"[:50]))
            except Exception as e:
                rows.append(("옆면 구멍 찾기", f"실패 {type(e).__name__}: {e}"[:50]))
            try:
                뒤 = bd.Box(60, 40, 30) - bd.Pos(0, 15, 0) * (bd.Rot(90, 0, 0) * bd.Cylinder(3, 10))
                면 = [(h[0], getattr(h, "관통", None)) for h in mods["명령_건축"].holes_of(뒤)]
                rows.append(("뒤에서 뚫은 구멍 = 뒷면", "통과" if 면 == [("뒷면", False)] else f"실패 {면}"[:50]))
            except Exception as e:
                rows.append(("뒤에서 뚫은 구멍 = 뒷면", f"실패 {type(e).__name__}: {e}"[:50]))
            try:
                import re
                그림 = kcad.drawing(bd.Box(37, 20, 10), "시험")[0]
                숫자 = re.findall(r'class="치수"[^>]*>([^<]+)<', 그림)
                rows.append(("도면 전체 치수 글자", "통과" if 숫자.count("37") >= 2 and "20" in 숫자 and "10" in 숫자 else f"실패 {숫자}"[:50]))
            except Exception as e:
                rows.append(("도면 전체 치수 글자", f"실패 {type(e).__name__}: {e}"[:50]))
            try:
                긴것 = bd.Box(400, 20, 20)
                몸, 가로, 세로 = kcad._sheet(kcad.views_of(긴것), (400, 20, 20), "시험", True)
                장수, _, _, _, 쪽 = kcad.paper_tiles(몸, 가로, 세로, "시험")
                rows.append(("400mm 실제크기 A4 나누기", "통과" if 1 < 장수 <= 12 and len(쪽) == 장수 and "1/" in 쪽[0] else f"실패 {장수}장"))
            except Exception as e:
                rows.append(("400mm 실제크기 A4 나누기", f"실패 {type(e).__name__}: {e}"[:50]))
            bad = []
            for f in [*폴더.glob("*.json"), *(폴더 / "규격").glob("*.json")]:
                try:
                    json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    bad.append(f.name)
            rows.append(("규격·설정 JSON 읽기", "통과" if not bad else "실패 " + ", ".join(bad)))
    finally:
        kcad.PROJECTS = old
        shutil.rmtree(tmp, ignore_errors=True)
        os.environ.pop("KCAD_NO_LOG", None)
    if 표:
        print(묶음표 + json.dumps(rows, ensure_ascii=False))
    else:
        _결과출력(rows, start)
