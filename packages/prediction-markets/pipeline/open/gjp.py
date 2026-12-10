"""pm_gjp: Good Judgment Project (IARPA ACE, 2011 to 2015) question outcomes and crowd forecast summaries.

Source: GJP Data, Harvard Dataverse doi:10.7910/DVN/BPCDH5, CC0 1.0. Files: ifps.csv (questions, options,
outcomes) and survey_fcasts.yr1-4.tab (every individual forecast). The survey files (about 310 MB) were deleted
after this table was written; download them again from the Dataverse (file ids 2917351 to 2917354, ?format=original)
into data-local/raw/open/gjp/ to rebuild.

Grain: question x answer option x horizon x crowd. Horizons follow the app's scoring rules: 30, 7 and 1 days
before the scheduled close (date_to_close), one week after the start, and 'last' (the day forecasting was
suspended). A horizon counts only if the question was open then. At each horizon every forecaster's latest
standing forecast (made on or before the horizon day, not withdrawn) is taken; the summary is the mean and
median across forecasters. Crowds: 'all' and 'super' (superforecaster teams, condition codes starting 5).
"""
import csv
import io
import re
import sys
from datetime import datetime
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, db, write_table  # noqa: E402

G = RAW / "gjp"


def d(s):
    s = (s or "").strip()
    if not s or s in ("NA", "NULL"):
        return None
    return datetime.strptime(s.split(" ")[0], "%m/%d/%y").date()


def questions():
    raw = (G / "ifps.csv").read_bytes().decode("cp1252", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    rows = []
    for r in csv.DictReader(io.StringIO(raw)):
        opts = re.findall(r"\(([a-z])\)\s*(.*?)(?=,\s*\([a-z]\)|$)", r["options"] or "")
        for letter, label in opts or [("a", None)]:
            rows.append(dict(ifp_id=r["ifp_id"], q_type=int(r["q_type"]), question=r["q_text"], short_title=r["short_title"],
                             q_status=r["q_status"], date_start=d(r["date_start"]), date_suspend=d(r["date_suspend"]),
                             date_to_close=d(r["date_to_close"]), date_closed=d(r["date_closed"]),
                             outcome_option=(r["outcome"] or "").strip() or None, n_opts=int(r["n_opts"] or 0),
                             answer_option=letter, option_label=(label or "").strip() or None))
    return rows


def main():
    con = db()
    con.register("qpy", pa.Table.from_pylist(questions()))
    con.execute("create table q as select * from qpy")
    files = ", ".join(f"'{G}/survey_fcasts.yr{y}.tab'" for y in range(1, 5))
    con.execute(f"""
    create table f as
    select ifp_id, ctt, user_id, fcast_type::INTEGER fcast_type, answer_option, try_cast(value as DOUBLE) value,
           fcast_date::DATE fcast_date, try_cast("timestamp" as TIMESTAMP) ts, year::INTEGER yr
    from read_csv([{files}], header=true, all_varchar=true, nullstr='NA', union_by_name=true)""")
    print(con.execute("select count(*), count(distinct ifp_id), count(distinct user_id) from f").fetchone())
    con.execute("""
    create table hz as
    select distinct ifp_id, h, hd from q, lateral (values
        ('h30', date_to_close - 30), ('h7', date_to_close - 7), ('h1', date_to_close - 1),
        ('open_plus_7', date_start + 7), ('last', coalesce(date_suspend, date_closed))) t(h, hd)
    where hd is not null and hd >= date_start and hd <= coalesce(date_suspend, date_closed, date_to_close)""")
    # each forecaster's latest record per question and option at each horizon; withdrawals drop the forecaster
    con.execute("""
    create table standing as
    select hz.ifp_id, hz.h, hz.hd, f.answer_option, f.user_id, f.ctt,
           arg_max(f.value, (f.ts, f.fcast_date)) value, arg_max(f.fcast_type, (f.ts, f.fcast_date)) last_type
    from hz join f on f.ifp_id = hz.ifp_id and f.fcast_date <= hz.hd
    group by all""")
    con.execute("""
    create table summ as
    select ifp_id, h, hd, answer_option, crowd, count(*) n_forecasters, avg(value) mean_prob, median(value) median_prob
    from (select *, 'all' crowd from standing where last_type <> 4 and value is not null
          union all select *, 'super' from standing where last_type <> 4 and value is not null and ctt like '5%')
    group by all""")
    write_table(con, """
    select q.ifp_id, q.answer_option, s.h as horizon, s.crowd, s.hd as horizon_date, q.question, q.short_title,
           q.option_label, q.q_type, q.n_opts, q.q_status, q.date_start, q.date_to_close, q.date_suspend,
           q.date_closed, q.outcome_option,
           case when q.q_status = 'voided' or q.outcome_option is null then null
                else (q.answer_option = q.outcome_option) end as is_outcome,
           s.n_forecasters, s.mean_prob, s.median_prob,
           'Good Judgment Project, Harvard Dataverse doi:10.7910/DVN/BPCDH5 (CC0)' source
    from q join summ s on s.ifp_id = q.ifp_id and s.answer_option = q.answer_option""",
                "pm_gjp", ["ifp_id", "answer_option", "horizon", "crowd"])
    print(con.execute("""select q_status, count(distinct ifp_id) from q group by 1""").fetchall())


if __name__ == "__main__":
    main()
