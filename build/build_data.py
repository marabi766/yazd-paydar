"""Build web/data.json for the «رادار یزد پایدار» dashboard from the worksheets read out of the report.

Input (source/, read from the page images of the 284-page PDF report «گزارش تحلیلی وضعیت تحقق خروجی‌ها و اهداف
کمی مورد انتظار برنامه راهبردی توسعه پایدار استان یزد (یزد پایدار) در سال ۱۴۰۴», version 1405/07/30):
  t1.json, t2.json   the 29 target worksheets (section 6)
  s1.json … s6.json  the 131 sectoral and cross-sectoral worksheets (section 9)
  index.json         section 5 (13 sectors), section 8 (131 rows with scope and chapter), annexes 13-1 and 13-2
  narrative.json     summary, method, section 7 (analysis of the 29 targets), sections 10–12

Run: python3 -I YazdPaydar/build/build_data.py   (writes YazdPaydar/web/data.json)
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


def gap_to_1407(title: str, rows: list[dict]) -> dict | None:
    """Where a worksheet stands against its 1407 target, from the printed figures of its first indicator.

    Two kinds of target: a level («از ۵۸۹ به ۸۰۰ شرکت», a yearly rate such as «جذب سالانه …») is judged by the latest
    value against the 1407 target; an amount added up year by year («برقراری ۲۶۰ هزار نقطه», the same target every
    year) by the sum done so far against the sum of all yearly targets. Only years up to 1404, the report's year, count
    as done. The pace so far is compared with the pace still needed; ratio ≥ 1 is on track.
    """
    ind = rows[0]["indicator"] if rows else None
    rs = [r for r in rows if r["indicator"] == ind]
    perf = next((r for r in rs if r["kind"] == "perf"), None)
    tgt = next((r for r in rs if r["kind"] == "target"), None)
    if not perf or not tgt:
        return None
    t = {y: tgt["num"].get(y) for y in YEARS}
    # The goal is the 1407 target, or the last year with a non-zero target where 1407 is blank or zero.
    goal_year = next((y for y in ("1407", "1406", "1405") if t.get(y)), None) or next((y for y in ("1407", "1406", "1405") if t.get(y) is not None), None)
    pv = [(int(y), perf["num"][y]) for y in YEARS if y <= "1404" and perf["num"].get(y) is not None]
    if not goal_year or not pv:
        return None
    goal = t[goal_year]
    yearly = [t[y] for y in ("1403", "1404", "1405", "1406", "1407") if t.get(y) is not None]
    tcum = num(tgt.get("cum"))
    sofar = [t[y] for y in ("1403", "1404") if t.get(y) is not None]
    # An amount added up year by year: the yearly targets sum to a number named in the title («۲۶۰ هزار نقطه»،
    # «۵ تفاهمنامه»), or every year has the same target. A yearly rate («جذب سالانه …») is a level, not a sum.
    flow = False
    if "سالانه" not in title and len(yearly) >= 2:
        total = sum(yearly)
        named = []
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(هزار|میلیون|میلیارد)?", title.translate(FA_DIGITS)):
            named.append(float(m.group(1)) * {"هزار": 1e3, "میلیون": 1e6, "میلیارد": 1e9}.get(m.group(2) or "", 1))
        if total > 0 and any(abs(total - n) <= 0.05 * n for n in named if n > 0):
            flow = True
        elif len(yearly) >= 3 and max(yearly) > 0 and (max(yearly) - min(yearly)) <= 0.1 * max(yearly):
            flow = True
        elif "کاهش" not in title and yearly[0] > yearly[-1]:
            flow = True   # yearly targets that fall without a «کاهش» goal are amounts per year (km built, people trained)
    out = {"goalYear": int(goal_year), "goal": goal}
    if flow:
        done = sum(v for y, v in pv if y >= 1403)
        total = sum(yearly)
        if total <= 0:
            return None
        years_done = len([1 for y, _ in pv if y >= 1403]) or 1
        left = max(0, int(goal_year) - 1404)
        need = (total - done) / left if left else None
        pace = done / years_done
        out.update({"type": "flow", "done": done, "total": total, "progress": done / total * 100, "pace": pace, "need": need,
                    "latest": [pv[-1][0], pv[-1][1]]})
        if done >= total:
            st, ratio = "reached", None
        else:
            ratio = pace / need if need else None
            st = "track" if ratio is not None and ratio >= 1 else "push" if ratio is not None and ratio >= 0.5 else "risk"
        out.update({"ratio": ratio, "status": st, "projected": done + pace * left})
        return out
    (by, bv), (ly, lv) = pv[0], pv[-1]
    # Direction from the wording («کاهش» = down), else from the yearly targets, else from the base value.
    first_t = next((t[y] for y in ("1403", "1404", "1405", "1406") if t.get(y) is not None), None)
    if "کاهش" in title:
        sign = -1
    elif any(w in title for w in ("افزایش", "حداقل", "جذب", "برقراری", "تامین", "تأمین", "توسعه", "ارتقا")):
        sign = 1
    elif first_t is not None and first_t > goal:
        sign = -1     # the yearly targets fall towards the goal
    else:
        sign = 1      # most targets of the programme are increases
    reached = (lv - goal) * sign >= 0
    if (goal - bv) * sign > 0:
        progress = (lv - bv) / (goal - bv) * 100     # share of the way from the base value to the goal
    else:   # the base was already past the goal (a yearly rate that fell): judge the latest value against the goal
        progress = (lv / goal * 100) if goal else (100.0 if reached else 0.0)
    left = max(0, int(goal_year) - ly)
    pace = (lv - bv) / (ly - by) if ly > by else None
    need = (goal - lv) / left if left else None
    out.update({"type": "level", "base": [by, bv], "latest": [ly, lv], "progress": progress, "pace": pace, "need": need})
    if reached:
        out.update({"status": "reached", "ratio": None, "projected": lv + (pace or 0) * left, "eta": ly})
        return out
    if pace is None:   # one figure only: judge by the share of the way covered against the share of time passed
        out.update({"status": "unknown", "ratio": None, "projected": None})
        return out
    ratio = (pace / need) if need and need * sign > 0 else (0.0 if pace * sign <= 0 else None)
    eta = None
    if pace * sign > 0:
        eta = ly + (goal - lv) / pace
    out.update({"ratio": ratio, "projected": lv + pace * left, "eta": round(eta, 1) if eta is not None else None,
                "status": "track" if ratio is not None and ratio >= 1 else "push" if ratio is not None and ratio >= 0.5 else "risk"})
    return out


# These worksheets assign a quantity of work to each year. The other numeric
# rows generally describe the level of an indicator (beds, coverage, etc.).
ADDITIVE_PAGES = {
    27, 30, 47, 49, 59, 90, 92, 94, 100, 104, 107, 109, 114, 116, 117, 118,
    120, 121, 122, 123, 124, 125, 126, 128, 129, 130, 132, 134, 135, 136,
    139, 140, 143, 145, 150, 151, 153, 154, 155, 156, 157, 158, 159, 160,
    165, 167, 171, 172, 174, 175, 176, 177, 178, 179, 180, 181, 182,
    183, 184, 185, 186, 201, 209, 212, 213, 215, 217, 218, 219, 220, 221,
    235, 237, 239, 240, 241, 247,
}
# Physical totals that include the work already in place in the base year.
INSTALLED_GOALS = {27: 11, 116: 273, 118: 24, 136: 218, 140: 200, 143: 195,
                   145: 141, 150: 130, 151: 28.5, 153: 27.5, 154: 105,
                   155: 15, 156: 84, 157: 123, 158: 65, 159: 35}
PROGRAM_YEARS = ("1403", "1404", "1405", "1406", "1407")


def total_of(values):
    return sum(values) if all(v is not None for v in values) else None


def comparisons(page, rows):
    result = []
    for perf in (r for r in rows if r["kind"] == "perf"):
        ind = perf["indicator"]
        common_target = (page == 41 and ind == "مجموع عملکرد") or (page == 49 and ind == "صدور گواهینامه")
        target = next((r for r in rows if r["kind"] == "target" and
                       (r["indicator"] == ind or (common_target and not r["indicator"]))), None)
        p = perf["num"]
        if page in {11, 15, 187}:
            p = next((r["num"] for r in rows if r["kind"] == "perf_adj"), p)
        t = target["num"] if target else {}
        actual = final_actual = p.get("1404")
        plan, final = t.get("1404"), t.get("1407")
        basis = "مقدار شاخص در سال ۱۴۰۴"
        if page in ADDITIVE_PAGES or (page == 233 and ind == "تعداد"):
            actual = final_actual = total_of([p.get(y) for y in PROGRAM_YEARS[:2]])
            plan = total_of([t.get(y) for y in PROGRAM_YEARS[:2]])
            final = total_of([t.get(y) for y in PROGRAM_YEARS])
            basis = "مجموع عملکرد سال‌های ۱۴۰۳ و ۱۴۰۴"
            if page in INSTALLED_GOALS:
                final_actual = total_of([p.get("1402"), actual])
                final = INSTALLED_GOALS[page]
                basis += "؛ برای مقایسه با کل طرح، عملکرد سال پایه هم منظور شده است."
            elif page == 117:
                # The 403-km total includes 115 km scheduled for 1408.
                final = num(target["cum"]) - t["1408"]
                final_actual = total_of([p.get("1402"), actual])
                basis += "؛ هدف ۱۴۰۷ با احتساب سال پایه و کسر سهم ۱۴۰۸ از کل مسیر."
            elif page in {134, 135, 186, 239} or (page == 233 and ind == "تعداد"):
                final = sum(v for y in PROGRAM_YEARS if (v := t.get(y)) is not None)
            elif page == 179:
                final = 1
            elif page == 201:
                final = num(target["cum"])
                final_actual = total_of([p.get("1402"), actual])
                basis += "؛ هدف کل مراکز، سال پایه را هم دربر می‌گیرد."
            elif page == 114:
                final = 15000  # title in millions, source figures in thousands of trees
            if page in {94, 100, 145, 150} and actual is None:
                # The report supplies the subtotal despite a missing annual cell.
                subtotal = num(perf.get("cum"))
                if page in {145, 150}:
                    final_actual = subtotal
                    actual = subtotal - p["1402"] if subtotal is not None else None
                else:
                    actual = final_actual = subtotal
        elif page in {17, 20, 25, 112, 168, 173, 236}:
            actual = total_of([p.get(y) for y in PROGRAM_YEARS[:2]])
            plan = total_of([t.get(y) for y in PROGRAM_YEARS[:2]])
            final = {17: 2000000, 112: 200}.get(page, final)
            basis = "برای برنامه تا ۱۴۰۴، مجموع دو سال؛ برای هدف سالانهٔ نهایی، عملکرد سال ۱۴۰۴"
        elif page in {32, 162, 45}:
            actual = final_actual = total_of([p.get(y) for y in ("1402", "1403", "1404")])
            basis = "پوشش تا پایان ۱۴۰۴ با احتساب سال پایه"
            if page == 45:
                final = plan
            else:
                final = round(plan * 0.6) if plan is not None else None
                plan = None  # population is the reference population, not a coverage milestone
                basis += "؛ هدف نهایی پوشش ۶۰٪ جمعیت مبناست."
        elif page in {37, 39, 43, 51, 56}:
            base = p.get("1400" if page == 56 else "1402")
            if page == 43 and base is not None:
                final = base * 0.4
            actual, plan, final = [base - v if v is not None and base is not None else None
                                   for v in (actual, plan, final)]
            final_actual = actual
            basis = "میزان کاهش نسبت به سال پایه"
        elif page == 28:
            actual = final_actual = num(perf.get("cum"))
            final = 0.3 * plan if plan is not None else None
            plan = None
            basis = "میلیون تن بازیافت‌شده؛ هدف نهایی ۳۰٪ از ۳٬۵۰۰ میلیون تن باطله است."
        elif page == 58:
            final_actual = 100 * actual / plan if actual is not None and plan else None
            actual, plan, final = final_actual, None, 30
            basis = "سهم محقق‌شده تا پایان ۱۴۰۴، به درصد؛ هدف نهایی ۳۰٪ است."
        elif page == 35:
            actual = final_actual = num(perf.get("cum"))
            plan = total_of([t.get(y) for y in PROGRAM_YEARS[:2]])
            final = 976016 * 0.5  # area of critical dust sources in the worksheet note
            basis = "سطح تثبیت‌شده با احتساب سال پایه؛ هدف نهایی نصف ۹۷۶٬۰۱۶ هکتار است."
        elif page == 23:
            final = 40
        elif page == 111:
            final = 50
        elif page in {149, 170, 211, 222}:
            final = {149: 100, 170: 1, 211: 4, 222: 1}[page]
        elif page in {147, 223, 224, 226, 227, 228, 229, 230, 231, 233, 242, 243, 244}:
            final = max((t[y] for y in PROGRAM_YEARS if t.get(y) is not None), default=None)
            if page == 242 and ind == "تخت":
                actual = final_actual = num(perf.get("cum"))
        elif page == 246 and ind == "درصد":
            actual = final_actual = num(perf["cum"])
            plan = num(target["cum"])
            final = 100
            basis = "درصد تکمیل مطالعه بر پایهٔ ستون تجمعی عملکرد و هدف"
        if (page in {41, 49} and not common_target) or page == 54:
            basis = "هدف و عملکرد هم‌واحد برای این ردیف ثبت نشده است."
        if page in {11, 15, 187}:
            basis += " به قیمت ثابت"
        result.append(dict(indicator=ind, basis=basis, period=[actual, plan], final=[final_actual, final]))
    if page == 41:
        result.sort(key=lambda c: c["indicator"] != "مجموع عملکرد")
    if page == 49:
        result.sort(key=lambda c: c["indicator"] != "صدور گواهینامه")
    if page in {242, 244, 246}:
        result.sort(key=lambda c: c["indicator"] != "درصد")
        result[0]["indicator"] = "پیشرفت مطالعه" if page == 246 else "پیشرفت فیزیکی"
    return result


def apply_comparison_review(sheets):
    """Evidence from the printed action lists and notes, after all worksheets are loaded."""
    notes = json.loads((SRC / "comparison_review.json").read_text(encoding="utf-8"))
    by_page = {s["page"]: s for s in sheets}
    for page, note in notes.items():
        by_page[int(page)]["comparisonNote"] = note

    def metric(indicator, period, final, basis):
        return dict(indicator=indicator, period=period, final=final, basis=basis)

    # Same agency, project, sites and actions. Keep the two printed tables intact.
    by_page[96]["comparisons"] = [dict(by_page[92]["comparisons"][0],
                                       indicator="تعداد مهمان‌شهرها (جدول صفحهٔ ۹۲)")]
    by_page[54]["comparisons"].insert(0, metric("سهم کاهش محقق‌شده نسبت به خط پایه",
        [None, None], [None, None], "نرخ پایه برای محاسبهٔ مقدار کاهش در گزارش نیامده است."))
    by_page[113]["comparisons"] = [metric("سهم تفکیک در مبدأ توسط مردم و شهرداری (درصد)",
                                             [2.5, None], [2.5, None], "ملاحظات کاربرگ")]
    by_page[131]["comparisons"] = [metric("آبیاری فضای سبز با آب جایگزین (هکتار)",
                                             [30 + 50, None], [30 + 50, 230], "اقدامات انجام‌شده")]
    progress = by_page[137]["achProg"]
    by_page[137]["comparisons"] = [metric("آخرین پیشرفت مستند فاز اول (در ۱۴۰۳)",
                                             [progress, None], [progress, 100], "عملکرد تجمعی چاپ‌شده و شرح بهره‌برداری")]
    by_page[138]["comparisons"].insert(0, metric("تعداد ایستگاه‌های تکمیل‌شده",
                                                    [0, None], [0, 6], "عنوان کاربرگ و شرح وضعیت هر شش ایستگاه"))
    # Count completed milestones. No assumption about their relative cost or duration.
    for page, complete, planned, terminal in [(195, 4, 4, 7), (197, 0, None, 3),
                                               (198, 2, 2, 4), (207, 0, 1, 3)]:
        by_page[page]["comparisons"] = [metric("تعداد فازهای کامل", [complete, planned],
                                                [complete, terminal], "فهرست فازهای انجام‌شده و باقی‌مانده و جدول زمان‌بندی")]
    by_page[208]["comparisons"] = [metric("تحقق فاز اول", [by_page[208]["ach1404"] / 100, 1],
                                           [None, None], "درصد چاپ‌شدهٔ فاز اول؛ وزن این فاز در هدف نهایی معلوم نیست.")]
    by_page[127]["comparisons"].extend([
        metric("طول خط لوله‌گذاری‌شده (کیلومتر)", [91, None], [91, 166], "اقدامات انجام‌شده"),
        metric("حجم مخزن (مترمکعب)", [120000, None], [120000, 160000], "اقدامات انجام‌شده"),
    ])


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


def apply_corrections(sheets: list[dict], path: Path) -> int:
    """Apply source/corrections.json: fixes found by checking every worksheet against the PDF page images.

    Each entry names a worksheet by printed page and a field path such as «rows[1].y1406», «ach.1404»,
    «ach_by_indicator.یزد.program», «fund_public» or «sections.ریسک‌ها[2]», with the value read off the page.
    """
    if not path.exists():
        return 0
    by_page = {w["page"]: w for w in sheets}
    n = 0
    for c in json.loads(path.read_text(encoding="utf-8")):
        w = by_page[c["page"]]
        parts = re.findall(r"[^.\[\]]+|\[\d+\]", c["path"])
        obj = w
        for k in parts[:-1]:
            obj = obj[int(k[1:-1])] if k.startswith("[") else obj.setdefault(k, {})
        last = parts[-1]
        if last.startswith("["):
            obj[int(last[1:-1])] = c["printed"]
        else:
            obj[last] = c["printed"]
        n += 1
    return n


def main() -> int:
    parts = {n: json.loads((SRC / f"{n}.json").read_text(encoding="utf-8")) for n in ["t1", "t2", "s1", "s2", "s3", "s4", "s5", "s6", "index"]}
    narr_p = SRC / "narrative.json"
    narrative = json.loads(narr_p.read_text(encoding="utf-8")) if narr_p.exists() else {}
    idx = parts["index"]
    fixed = apply_corrections(sum((parts[k] for k in ("t1", "t2", "s1", "s2", "s3", "s4", "s5", "s6")), []), SRC / "corrections.json")
    print(f"{fixed} corrections applied from the full check against the PDF")
    targets = sorted(parts["t1"] + parts["t2"], key=lambda w: w["page"])
    sectoral = sorted(sum((parts[f"s{i}"] for i in range(1, 7)), []), key=lambda w: w["page"])
    assert len(targets) == 29, len(targets)
    assert len(sectoral) == 131, len(sectoral)
    assert len(idx["sectoral131"]) == 131

    # sector of each target: best match of its title among the items of section 5
    items = [(c["sector"], it) for c in idx["categories29"] for it in c["items"]]
    county_by_page = {r["page"]: r["counties"] for r in idx["by_county"]}
    sector_of: dict[int, str] = {}
    tno_of: dict[int, int] = {}
    free = list(items)
    for w in targets:
        best = max(free, key=lambda x: difflib.SequenceMatcher(None, norm(w["title"]), norm(x[1])).ratio())
        sector_of[w["page"]] = best[0]
        tno_of[w["page"]] = items.index(best) + 1     # its row in the report's table of the 29 targets (section 5)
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
                # The report's own row number: «هدف ۷» of the 29 (section 5) or «کاربرگ ۴۲» of the 131 (section 8).
                "no": tno_of[w["page"]] if kind == "t" else row_of[i]["row"],
                "title": w["title"].strip(), "unit": w.get("unit"), "agency": agency,
                "quant": bool(w.get("quant")), "qual": bool(w.get("qual")), "project": bool(w.get("project")), "activity": bool(w.get("activity")),
                "fund": "both" if fp and fv else "public" if fp else "private" if fv else "none",
                "counties": county_by_page.get(w["page"], []),
                "rows": rows, "achRaw": achraw, "achByInd": by_ind, "ach1404": a04, "achProg": ap, "ach": ach,
                "comparisons": comparisons(w["page"], rows),
                "achBasis": "program" if ap is not None else ("1404" if a04 is not None else None),
                "status": status_of(ach),
                **{k: sec[k] for k in ("done", "remaining", "risks", "obstacles", "success", "notes", "other")},
                "riskTh": risk_th, "obsTh": obs_th,
                "riskThemes": sorted({t for x in risk_th for t in x}), "obsThemes": sorted({t for x in obs_th for t in x}),
                "themes": sorted({t for x in risk_th + obs_th for t in x}),
                "footnotes": w.get("footnotes") or [],
                "analysis": {"heading": an["heading"], "text": an["text"]} if an else None,
                "flags": flags,
                "gap": gap_to_1407(w["title"], rows),
            })
    apply_comparison_review(sheets)
    # Expert assessment (source/assessment.json): labels for every action, corrective actions, scenarios and weights.
    ap = SRC / "assessment.json"
    if ap.exists():
        A = {a["page"]: a for a in json.loads(ap.read_text(encoding="utf-8"))}
        for s in sheets:
            a = A.get(s["page"])
            if not a:
                continue
            w = a.get("weight") or {}
            s["assess"] = {k: a.get(k) for k in ("summary", "estimateBasis", "done", "remaining", "drop", "recommend", "base", "base_basis", "base_note", "fix")}
            s["assess"]["weight"] = {k: int(w.get(k) or 1) for k in ("econ", "water_env", "social", "reach", "lever", "urgency")}
        raw = {s["page"]: sum(s["assess"]["weight"].values()) for s in sheets if s.get("assess")}
        mean = sum(raw.values()) / len(raw) if raw else 1
        for s in sheets:
            if s.get("assess"):
                s["assess"]["w"] = round(raw[s["page"]] / mean, 3)   # relative weight, 1 = an average worksheet
        # Where the assessment corrected the formula's trend (a yearly amount read as a level, a one-off jump carried
        # forward, a wrong denominator…), the gap page follows the corrected projection, so the two pages agree.
        fixed = 0
        for s in sheets:
            a, g = s.get("assess"), s.get("gap")
            if not a or not g or not (a.get("base_basis") == "judgement" or (a.get("base_note") or "").strip()):
                continue
            b07 = (a.get("base") or {}).get("1407")
            if b07 is None:
                continue
            g["formula_status"] = g["status"]
            g["corrected"] = True
            g["base1407"] = b07
            g["note"] = a.get("base_note") or ""
            if g["status"] == "reached" and b07 >= 100:
                pass
            else:
                g["status"] = "track" if b07 >= 100 else "push" if b07 >= 50 else "risk"
            fixed += 1
        print(f"assessment merged for {len(raw)} worksheets; gap trend corrected on {fixed}")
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
        # County boundaries of Yazd (geoBoundaries 2017, ODbL 1.0, simplified by the economy radar's spatial layer).
        "map": json.loads((SRC / "yazd-counties.json").read_text(encoding="utf-8")),
        "sheets": sheets,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    st = {k: sum(1 for s in sheets if s["status"] == k) for k in ("done", "near", "mid", "low", "na")}
    print(f"{len(sheets)} worksheets, {len({s['agency'] for s in sheets})} agencies, status {st}, "
          f"analysis linked {len(ana_by_page)}/{len(ta)}, {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
