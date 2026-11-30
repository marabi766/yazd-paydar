"""Build web/data.json for the «رادار یزد پایدار» dashboard from the worksheets read out of the report.

Input (source/, read from the page images of the 284-page PDF report «گزارش تحلیلی وضعیت تحقق خروجی‌ها و اهداف
کمی مورد انتظار برنامه راهبردی توسعه پایدار استان یزد (یزد پایدار) در سال ۱۴۰۴», version 1405/07/30):
  t1.json, t2.json   the 29 target worksheets (section 6)
  s1.json … s6.json  the 131 sectoral and cross-sectoral worksheets (section 9)
  index.json         section 5 (13 sectors), section 8 (131 rows with scope and chapter), annexes 13-1 and 13-2
  narrative.json     summary, method, section 7 (analysis of the 29 targets), sections 10–12

Run: python3 -I build/build_data.py   (writes web/data.json)
Every number shown by the dashboard is the printed one; this script only parses, classifies and links.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source"
OUT = ROOT / "web" / "data.json"
YEARS = ["1402", "1403", "1404", "1405", "1406", "1407"]

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")


def norm(s: str | None) -> str:
    """Comparison key: no spaces or ZWNJ, Persian letters unified, digits Latin."""
    s = (s or "").translate(FA_DIGITS)
    s = s.replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ه").replace("ة", "ه").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = re.sub(r"\(?\s*واحد\s*سنجش.*$", "", s)
    return re.sub(r"[\s‌‎‏«»()\-–—:،,.؛]+", "", s)


def num(v) -> float | None:
    """A printed cell as a number, or None for text, dashes and blanks."""
    if v is None:
        return None
    s = str(v).translate(FA_DIGITS).replace(",", "").replace("٬", "").replace("%", "").replace("٪", "").strip()
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return float(s)


AGENCY = {  # one name per agency (spelling variants in the worksheet headers)
    "اتاق بازرگانی صنایع، معادن و کشاورزی یزد": "اتاق بازرگانی، صنایع، معادن و کشاورزی یزد",
    "اتاق بازرگانی صنایع، معادن و کشاورزی یزد با همکاری شرکت شهرک‌های صنعتی": "اتاق بازرگانی، صنایع، معادن و کشاورزی یزد",
    "اداره کل ارتباطات و فناوری اطلاعات استان یزد": "اداره کل ارتباطات و فناوری اطلاعات",
    "اداره کل راه آهن یزد": "اداره کل راه‌آهن یزد",
    "شرکت ساخت و توسعه زیربناهای حمل‌ونقل (تفویض شده به اداره کل راه و شهرسازی)": "شرکت ساخت و توسعه زیربناهای حمل و نقل",
    "راهداری و حمل و نقل جاده‌ای": "اداره کل راهداری و حمل و نقل جاده‌ای",
    "شورای برنامه‌ریزی و توسعه": "شورای برنامه‌ریزی و توسعهٔ استان",
}

# Machine themes of the risk and obstacle sentences: keyword stems (compared on norm()).
THEMES = [
    ("sanction", "تحریم و روابط بین‌المللی", ["تحریم", "بینالملل", "روابطخارجی", "ایرانهراسی", "فیلترینگ", "اینترنتبینالملل"]),
    ("finance", "کمبود اعتبار و تأمین مالی", ["اعتبار", "بودجه", "تامینمالی", "تأمینمالی", "منابعمالی", "تخصیص", "تسهیلات", "محدودیتمالی", "مشکلاتمالی", "کمبودمنابع", "هزینه", "نقدینگی"]),
    ("inflation", "تورم و نوسان ارز و قیمت", ["تورم", "نوسان", "ارز", "قیمت", "گرانی", "افزایشهزینه"]),
    ("staff", "کمبود نیروی انسانی متخصص", ["نیرویانسانی", "نیرویمتخصص", "نیروهای", "کارشناس", "متخصص", "مهاجرتنخبگان", "کمبودنیرو", "پزشک"]),
    ("coord", "ضعف هماهنگی و همکاری دستگاه‌ها", ["هماهنگی", "همکاری", "همراهی", "تعامل", "متولیواحد", "بیندستگاهی", "همسویی"]),
    ("admin", "فرایند اداری، مجوز و قانون", ["مجوز", "اداری", "بروکراسی", "بوروکراسی", "قانون", "مقررات", "استعلام", "طولانی", "زمانبر", "تشریفات", "دستورالعمل", "آییننامه", "تغییرمدیر", "تغییراتمدیریت"]),
    ("energy", "ناترازی انرژی و آب", ["انرژی", "برق", "گاز", "ناترازی", "خاموشی", "کمآبی", "خشکسالی", "بارندگی", "منابعآب"]),
    ("tech", "فناوری، تجهیزات و زیرساخت", ["فناوری", "تجهیزات", "سختافزار", "نرمافزار", "زیرساخت", "اینترنت", "تکنولوژی", "دستگاه"]),
    ("security", "جنگ، امنیت و بی‌ثباتی", ["جنگ", "امنیت", "بیثباتی", "سیاسی", "بحران", "ناامنی"]),
    ("private", "انگیزه و مشارکت سرمایه‌گذار و بخش خصوصی", ["سرمایهگذار", "بخشخصوصی", "غیردولتی", "مشارکتعمومی", "مشارکتبخش", "پیمانکار"]),
    ("social", "فرهنگ، آگاهی و پذیرش اجتماعی", ["فرهنگ", "آگاهی", "پذیرش", "اعتماد", "مقاومت", "نگرش", "مشارکتمردم", "اجتماعی"]),
    ("land", "زمین، تملک و معارضان", ["زمین", "تملک", "معارض", "معارضین", "اراضی"]),
    ("data", "کمبود داده و آمار", ["داده", "آمار", "اطلاعات", "سامانه"]),
]
THEME_KEYS = [(k, [norm(w) for w in ws]) for k, _, ws in THEMES]


def themes_of(text: str) -> list[str]:
    t = norm(text)
    return [k for k, ws in THEME_KEYS if any(w in t for w in ws)]


def split_sections(sec: dict[str, list[str]]) -> dict:
    out = {"done": [], "remaining": [], "risks": [], "obstacles": [], "success": [], "notes": [], "other": []}
    for label, items in sec.items():
        items = [i.strip() for i in (items or []) if i and i.strip() and i.strip() not in {"-", "–"}]
        # An unbulleted group heading («دانشگاه یزد:», «سال ۱۴۰۳:») is kept in place but marked «§», so the dashboard
        # shows it as a subheading and does not count it as an action.
        items = ["§" + i if re.search(r"[:：]$", i) and len(i) < 60 else i for i in items]
        n = norm(label)
        if n.startswith("اقداماتانجامشده"):
            out["done"] += items
        elif n.startswith("اقداماتباقی"):
            out["remaining"] += items
        elif n == "ریسکها" or n == "ریسکهاوموانع":
            out["risks"] += items
        elif n == "موانع":
            out["obstacles"] += items
        elif n.startswith("عللموفقیت"):
            out["success"] += items
        elif n in {"ملاحظه", "ملاحظات", "توضیحات"}:
            out["notes"] += items
        elif items:
            out["other"].append({"label": label, "items": items})
    return out


def ach_num(v) -> float | None:
    """An achievement cell. A signed cell («+103», «-75») is a rate of change (page 43's «درصد تغییرات»), not
    achievement, and a negative achievement means nothing, so both are left out."""
    n = num(v)
    return None if n is None or n < 0 or str(v).strip().startswith("+") else n


def first_ach(w: dict, year: str) -> tuple[float | None, str | None]:
    """Printed «درصد تحقق» for a year (or 'program'): the worksheet's own cell, else its first sub-indicator's."""
    v = (w.get("ach") or {}).get(year)
    if ach_num(v) is not None:
        return ach_num(v), str(v)
    for ind, a in (w.get("ach_by_indicator") or {}).items():
        if isinstance(a, dict) and ach_num(a.get(year)) is not None:
            return ach_num(a.get(year)), str(a.get(year))
    return None, (str(v) if v not in (None, "") else None)


def status_of(a: float | None) -> str:
    if a is None:
        return "na"
    if a >= 100:
        return "done"
    if a >= 70:
        return "near"
    if a >= 30:
        return "mid"
    return "low"


def main() -> int:
    parts = {n: json.loads((SRC / f"{n}.json").read_text(encoding="utf-8")) for n in ["t1", "t2", "s1", "s2", "s3", "s4", "s5", "s6", "index"]}
    narr_p = SRC / "narrative.json"
    narrative = json.loads(narr_p.read_text(encoding="utf-8")) if narr_p.exists() else {}
    idx = parts["index"]
    targets = sorted(parts["t1"] + parts["t2"], key=lambda w: w["page"])
    sectoral = sorted(sum((parts[f"s{i}"] for i in range(1, 7)), []), key=lambda w: w["page"])
    assert len(targets) == 29, len(targets)
    assert len(sectoral) == 131, len(sectoral)
    assert len(idx["sectoral131"]) == 131

    # sector of each target: best match of its title among the items of section 5
    items = [(c["sector"], it) for c in idx["categories29"] for it in c["items"]]
    county_by_page = {r["page"]: r["counties"] for r in idx["by_county"]}
    sector_of: dict[int, str] = {}
    free = list(items)
    for w in targets:
        best = max(free, key=lambda x: difflib.SequenceMatcher(None, norm(w["title"]), norm(x[1])).ratio())
        sector_of[w["page"]] = best[0]
        free.remove(best)

    # target analysis paragraphs (section 7) to their worksheet
    ta = narrative.get("target_analysis") or []
    ana_by_page: dict[int, dict] = {}
    for a in ta:
        best = max(targets, key=lambda w: difflib.SequenceMatcher(None, norm(a["heading"]), norm(w["title"])).ratio())
        r = difflib.SequenceMatcher(None, norm(a["heading"]), norm(best["title"])).ratio()
        if r > 0.45 and best["page"] not in ana_by_page:
            ana_by_page[best["page"]] = a
            a["ws"] = f"ws-{best['page']}"

    # section 8 row of each sectoral worksheet: the table's order differs a little from section 9's, so pair them by
    # title (greedy on the best similarity); the chapter is the worksheet's own heading in section 9.
    pairs = sorted(((difflib.SequenceMatcher(None, norm(w["title"]), norm(r["title"])).ratio(), i, j)
                    for i, w in enumerate(sectoral) for j, r in enumerate(idx["sectoral131"])), reverse=True)
    row_of: dict[int, dict] = {}
    used: set[int] = set()
    for score, i, j in pairs:
        if i in row_of or j in used:
            continue
        row_of[i] = idx["sectoral131"][j]
        used.add(j)
        if score < 0.6:
            print(f"warn: p{sectoral[i]['page']} paired with section 8 row {idx['sectoral131'][j]['row']} at {score:.2f}", file=sys.stderr)

    sheets = []
    for kind, lst in (("t", targets), ("s", sectoral)):
        for i, w in enumerate(lst):
            if kind == "t":
                area, scope = sector_of[w["page"]], "هدف کمی"
            else:
                row = row_of[i]
                area = re.sub(r"^[\d\-–۰-۹\s]+", "", w.get("chapter") or "").strip() or row["chapter"]
                scope = row["scope"]
                if norm(area) != norm(row["chapter"]):
                    print(f"warn: p{w['page']} chapter {area!r} vs section 8 {row['chapter']!r}", file=sys.stderr)
            a04, r04 = first_ach(w, "1404")
            ap, rp = first_ach(w, "program")
            # The report's headline measure is the cumulative one («درصد تحقق هدف برنامه»: performance of the plan's
            # years so far over their targets); the 1404 year cell stands in only where that is missing.
            ach = ap if ap is not None else a04
            rows = []
            for r in w["rows"]:
                raw = {y: r.get("y" + y) for y in ["1400"] + YEARS + ["1408"] if y in YEARS or ("y" + y) in r}
                rows.append({"indicator": r.get("indicator"), "kind": r["kind"], "raw": raw,
                             "num": {y: num(v) for y, v in raw.items()}, "cum": r.get("cum")})
            # Printed achievement cells, per sub-indicator where the worksheet has several. The plain «درصد» column
            # beside 1402 is not an achievement cell (base-year share or growth), so key 1402 is dropped.
            def cells(a):
                return {k: v for k, v in (a or {}).items() if v not in (None, "") and k != "1402"}
            by_ind = {ind: cells(a) for ind, a in (w.get("ach_by_indicator") or {}).items() if isinstance(a, dict) and cells(a)}
            sec = split_sections(w.get("sections") or {})
            risk_th = [themes_of(x) for x in sec["risks"]]
            obs_th = [themes_of(x) for x in sec["obstacles"]]
            fp, fv = bool(w.get("fund_public")), bool(w.get("fund_private"))
            agency = AGENCY.get(w["agency"].strip(), w["agency"].strip())
            achraw = cells(w.get("ach"))
            if not achraw and by_ind:
                achraw = next(iter(by_ind.values()))
            an = ana_by_page.get(w["page"])
            flags = []
            # A printed 1404 achievement far from the same year's performance over target (either way round, for
            # «reduce» targets) is flagged, not corrected: the dashboard shows the print and says it does not add up.
            p04 = next((r for r in rows if r["kind"] == "perf"), None)
            t04 = next((r for r in rows if r["kind"] == "target" and r["indicator"] == (p04 or {}).get("indicator")), None)
            if a04 is not None and p04 and t04 and p04["num"]["1404"] is not None and t04["num"]["1404"]:
                calc = p04["num"]["1404"] / t04["num"]["1404"] * 100
                inv = t04["num"]["1404"] / p04["num"]["1404"] * 100 if p04["num"]["1404"] else None
                if abs(calc - a04) > 15 and (inv is None or abs(inv - a04) > 15):
                    flags.append({"k": "ach1404", "calc": round(calc, 1)})
            if not county_by_page.get(w["page"]):
                flags.append({"k": "counties"})
            sheets.append({
                "id": f"ws-{w['page']}", "page": w["page"], "set": kind, "area": area, "scope": scope,
                "title": w["title"].strip(), "unit": w.get("unit"), "agency": agency,
                "quant": bool(w.get("quant")), "qual": bool(w.get("qual")), "project": bool(w.get("project")), "activity": bool(w.get("activity")),
                "fund": "both" if fp and fv else "public" if fp else "private" if fv else "none",
                "counties": county_by_page.get(w["page"], []),
                "rows": rows, "achRaw": achraw, "achByInd": by_ind, "ach1404": a04, "achProg": ap, "ach": ach,
                "achBasis": "program" if ap is not None else ("1404" if a04 is not None else None),
                "status": status_of(ach),
                **{k: sec[k] for k in ("done", "remaining", "risks", "obstacles", "success", "notes", "other")},
                "riskTh": risk_th, "obsTh": obs_th,
                "riskThemes": sorted({t for x in risk_th for t in x}), "obsThemes": sorted({t for x in obs_th for t in x}),
                "themes": sorted({t for x in risk_th + obs_th for t in x}),
                "footnotes": w.get("footnotes") or [],
                "analysis": {"heading": an["heading"], "text": an["text"]} if an else None,
                "flags": flags,
            })
    missing_c = [s["page"] for s in sheets if not s["counties"]]
    if missing_c:
        print("warn: no counties for pages", missing_c, file=sys.stderr)
    data = {
        "meta": {"source": "گزارش تحلیلی وضعیت تحقق خروجی‌ها و اهداف کمی برنامهٔ یزد پایدار در سال ۱۴۰۴",
                 "publisher": "سازمان مدیریت و برنامه‌ریزی استان یزد، دبیرخانهٔ پیگیری اجرا و پایش برنامه",
                 "date": "نسخهٔ ۱۴۰۵/۰۷/۳۰، نشر مهر ۱۴۰۵", "pages": 284},
        "themes": [{"k": k, "label": l} for k, l, _ in THEMES],
        "sectors29": [{"sector": c["sector"], "count": c["count"]} for c in idx["categories29"]],
        "agencies_annex": idx["by_agency"],
        "narrative": narrative,
        "sheets": sheets,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    st = {k: sum(1 for s in sheets if s["status"] == k) for k in ("done", "near", "mid", "low", "na")}
    print(f"{len(sheets)} worksheets, {len({s['agency'] for s in sheets})} agencies, status {st}, "
          f"analysis linked {len(ana_by_page)}/{len(ta)}, {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
