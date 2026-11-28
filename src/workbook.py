"""Excel workbook: scenario sheet with dropdowns, candidate table, regions, zones, calibration.

Formulas use named cells, INDEX/MATCH, SUMIFS and LINEST so a reader can change the inputs
and see the logic, not just the results.
"""
import pathlib

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.workbook.properties import CalcProperties
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

BOLD = Font(bold=True)
INPUT = PatternFill("solid", fgColor="FFF4CC")
HEAD = Font(bold=True, size=13)


def _table(ws, name, header, rows, start_row=1):
    ws.append(header) if start_row == 1 else None
    for r in rows:
        ws.append(r)
    end = ws.max_row
    ref = f"A{start_row}:{get_column_letter(len(header))}{end}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(42, len(str(h)) + 4))
    ws.freeze_panes = f"A{start_row + 1}"
    return end


def _name(wb, name, ref):
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def write_workbook(out, cal_rows, path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    T = out["threshold_min"]
    a, b = out["calibration"]["a"], out["calibration"]["b"]

    # ---- Read me
    ws = wb.active
    ws.title = "Read me"
    lines = [
        ("Same-day beyond the Randstad: where Amazon's next origin reaches most people", HEAD),
        ("Independent analysis by Julius Petersen (MSc student, Nova SBE). Not affiliated with or endorsed by Amazon.", None),
        (f"Data as of {out['as_of']}. Residents: CBS 100 m grid, 1 Jan 2025. Zones: NDW emission zones (CC0).", None),
        ("", None),
        ("How it works", BOLD),
        ("1. Drive time = a + b x straight-line km, fitted on 594 free-flow car routes (sheet Calibration).", None),
        (f"2. The threshold is the smallest one that reaches Amsterdam, Rotterdam, The Hague, Utrecht and Haarlem from Amazon's two Randstad origins: {T} min.", None),
        ("3. Each candidate site adds the residents within the threshold who are not already reached today.", None),
        ("4. Zone exposure: residents inside a zero-emission zone, and residents in 2 km squares that touch a zone (a stand-in for van routes that enter one).", None),
        ("", None),
        ("Sheets", BOLD),
        ("Scenario: pick a threshold and a site; the fleet block is a what-if with your own inputs.", None),
        ("Candidates: 17 named towns at three thresholds. Greedy picks: the best sequence of new sites.", None),
        ("Regions: all 40 COROP regions, reach today and after one and two new sites. Zones: every zero-emission zone with its start date.", None),
        ("", None),
        ("Limits", BOLD),
        ("Residents stand in for orders. Free-flow times, no traffic. Municipality label points, not plots. Grid capacity for charging is not modelled.", None),
        ("Yellow cells are inputs. Everything else is a formula or data.", None),
    ]
    for text, font in lines:
        ws.append([text])
        if font:
            ws.cell(ws.max_row, 1).font = font
    ws.column_dimensions["A"].width = 120

    # ---- Candidates
    wc = wb.create_sheet("Candidates")
    head = ["Key", "Threshold (min)", "Place", "Municipality", "COROP region", "Province",
            "Residents added", "Share of NL added", "Residents in full catchment",
            "New area: share inside a zone", "New area: share in route areas touching a zone"]
    rows = []
    for r in out["named"]:
        rows.append([f"{r['place']}|{r['threshold']}", r["threshold"], r["place"], r["gemeente"],
                     r["corop"], r["province"], round(r["added_pop"]), r["added_share"],
                     round(r["full_pop"]), r["new_ze"], r["new_route"]])
    for tk, tv in out["thresholds"].items():
        p = tv["picks"][0]
        rows.append([f"Best grid point|{tk}", int(tk), "Best grid point", p["gemeente"], p["corop"],
                     p["province"], round(p["added_pop"]), p["added_pop"] / out["total_pop"],
                     round(p["full_catchment"]["pop"]), p["new_area"]["ze_share"],
                     p["new_area"]["route_share"]])
    end_c = _table(wc, "Candidates", head, rows)
    for row in wc.iter_rows(min_row=2, max_row=end_c):
        row[6].number_format = "#,##0"
        row[8].number_format = "#,##0"
        for c in (row[7], row[9], row[10]):
            c.number_format = "0.0%"

    # ---- Today per threshold (hidden helper table, visible for transparency)
    wt = wb.create_sheet("Today")
    _table(wt, "Today", ["Threshold (min)", "Straight-line radius (km)", "Residents reached today",
                         "Share of NL", "Share inside a zone", "Share in route areas touching a zone"],
           [[int(k), round(v["radius_km"], 1), round(v["today"]["pop"]), v["today_share"],
             v["today"]["ze_share"], v["today"]["route_share"]]
            for k, v in sorted(out["thresholds"].items(), key=lambda kv: int(kv[0]))])

    # ---- Scenario
    sc = wb.create_sheet("Scenario", 1)
    sc["A1"] = "Scenario"
    sc["A1"].font = HEAD
    sc["A3"], sc["B3"] = "Threshold (min)", T
    sc["A4"], sc["B4"] = "Second same-day origin", "'s-Hertogenbosch"
    for c in ("B3", "B4"):
        sc[c].fill = INPUT
    places = sorted({r["place"] for r in out["named"]}) + ["Best grid point"]
    sc["H1"] = "Places"
    for i, p in enumerate(places, 2):
        sc[f"H{i}"] = p
    dv_t = DataValidation(type="list", formula1='"' + ",".join(sorted(out["thresholds"], key=int)) + '"')
    dv_p = DataValidation(type="list", formula1=f"=$H$2:$H${len(places) + 1}")
    sc.add_data_validation(dv_t)
    sc.add_data_validation(dv_p)
    dv_t.add("B3")
    dv_p.add("B4")
    _name(wb, "Threshold", "Scenario!$B$3")
    _name(wb, "Site", "Scenario!$B$4")
    _name(wb, "TotalNL", "Scenario!$B$20")
    sc["A6"] = "Result"
    sc["A6"].font = BOLD
    key = 'Site&"|"&Threshold'
    nt = len(out["thresholds"]) + 1

    def C(col):
        return f"Candidates!${col}$2:${col}${end_c}"
    res = [
        ("Reached today (Randstad origins)", f"=INDEX(Today!$C$2:$C${nt},MATCH(Threshold,Today!$A$2:$A${nt},0))", "#,##0"),
        ("Share of NL today", "=B7/TotalNL", "0.0%"),
        ("Municipality of the site", f"=INDEX({C('D')},MATCH({key},{C('A')},0))", None),
        ("Residents added by the site", f"=INDEX({C('G')},MATCH({key},{C('A')},0))", "#,##0"),
        ("Share of NL after the site", "=(B7+B10)/TotalNL", "0.0%"),
        ("New area: share inside a zone", f"=INDEX({C('J')},MATCH({key},{C('A')},0))", "0.0%"),
        ("New area: share in route areas touching a zone", f"=INDEX({C('K')},MATCH({key},{C('A')},0))", "0.0%"),
        ("Rank of this site among the named places", "=COUNTIFS(" + C("B") + ",Threshold," + C("G") + ',">"&B10,' + C("C") + ',"<>Best grid point")+1', None),
    ]
    for i, (label, f, fmt) in enumerate(res, 7):
        sc[f"A{i}"], sc[f"B{i}"] = label, f
        if fmt:
            sc[f"B{i}"].number_format = fmt
    sc["A16"] = "Fleet what-if: a rough proxy with illustrative inputs, not Amazon data"
    sc["A16"].font = BOLD
    fleet = [
        ("Same-day orders per 1,000 residents per day", 1.0, "0.0"),
        ("Stops per evening route", 90, "0"),
        ("Local driving per route (km)", 60, "0"),
    ]
    for i, (label, v, fmt) in enumerate(fleet, 17):
        sc[f"A{i}"], sc[f"B{i}"] = label, v
        sc[f"B{i}"].fill = INPUT
        sc[f"B{i}"].number_format = fmt
    sc["A20"], sc["B20"] = "Residents in the Netherlands (CBS grid)", round(out["total_pop"])
    sc["B20"].number_format = "#,##0"
    sc["A21"], sc["B21"] = "Routes per day in the new area", "=ROUNDUP(B10*B17/1000/B18,0)"
    sc["A22"], sc["B22"] = "Routes that touch a zone (need a zero-emission van)", "=ROUNDUP(B21*B13,0)"
    sc["A23"], sc["B23"] = "Average stem drive to the area and back (km)", f"=ROUND(2*(Threshold-{a:.2f})/{b:.4f}*0.6*1.3,0)"
    sc["A24"], sc["B24"] = "Daily km of the zero-emission vans", "=B22*(B23+B19)"
    sc["A26"] = ("Stem: 60% of the straight-line radius on average, times 1.3 for roads. "
                 "Change the yellow cells; nothing else needs editing.")
    sc["A26"].alignment = Alignment(wrap_text=True)
    sc.column_dimensions["A"].width = 52
    sc.column_dimensions["B"].width = 22

    # ---- Greedy picks
    wg = wb.create_sheet("Greedy picks")
    gr = []
    for tk, tv in sorted(out["thresholds"].items(), key=lambda kv: int(kv[0])):
        for p in tv["picks"]:
            gr.append([int(tk), p["rank"], p["gemeente"], p["corop"], p["province"], p["x"], p["y"],
                       round(p["added_pop"]), p["cum_share"], p["new_area"]["ze_share"],
                       p["new_area"]["route_share"], ", ".join(p["new_area"]["ze_cities"])])
    _table(wg, "Picks", ["Threshold (min)", "Rank", "Municipality", "COROP region", "Province",
                         "RD x", "RD y", "Residents added", "Cumulative share of NL",
                         "New area: inside a zone", "New area: route areas touching a zone",
                         "Zones in the new area"], gr)

    # ---- Regions
    wr = wb.create_sheet("Regions")
    rr = [[r["province"], r["corop"], round(r["pop"]), round(r["today"]), round(r["after1"]),
           round(r["after2"]), round(r["ze"])] for r in out["regions"]]
    end_r = _table(wr, "Regions", ["Province", "COROP region", "Residents", "Reached today",
                                   "After site 1", "After site 2", "Inside a zone"], rr)
    wr["I1"], wr["J1"] = "Province", "Share reached today"
    wr["I1"].font = wr["J1"].font = BOLD
    provs = sorted({r["province"] for r in out["regions"]})
    for i, p in enumerate(provs, 2):
        wr[f"I{i}"] = p
        wr[f"J{i}"] = f'=SUMIFS($D$2:$D${end_r},$A$2:$A${end_r},I{i})/SUMIFS($C$2:$C${end_r},$A$2:$A${end_r},I{i})'
        wr[f"J{i}"].number_format = "0%"
    wr.column_dimensions["I"].width = 18
    wr.column_dimensions["J"].width = 20

    # ---- Zones
    wz = wb.create_sheet("Zones")
    _table(wz, "Zones", ["Zone", "Municipality", "Start", "Status", "Residents inside"],
           [[z["name"], z["municipality"], z["start"], z["status"], round(z["residents"])]
            for z in sorted(out["zones"], key=lambda z: z["start"])])
    base = wz.max_row + 2
    rules = [("Van access rules (national)", None),
             ("Vans first registered from 1 Jan 2025", "only zero-emission"),
             ("Euro 5 vans", "until 1 Jan 2027"),
             ("Euro 6 vans registered before 2025", "until 1 Jan 2028; 1 Jan 2029 if the draft decree of 22 Oct 2026 passes"),
             ("Exemption", "up to 12 days a year per vehicle (RDW)")]
    for i, (k, v) in enumerate(rules):
        wz.cell(base + i, 1, k).font = BOLD if v is None else Font()
        if v:
            wz.cell(base + i, 2, v)

    # ---- Calibration
    wk = wb.create_sheet("Calibration")
    head = ["Origin", "Straight-line km", "Road km (OSRM)", "Minutes (OSRM)", "Model minutes", "Error (min)"]
    wk.append(head)
    for r in cal_rows:
        i = wk.max_row + 1
        wk.append([r[0], round(r[5] / 1000, 2), round(r[6] / 1000, 2), round(r[7] / 60, 1),
                   f"=FitA+FitB*B{i}", f"=E{i}-D{i}"])
    n = wk.max_row
    t = Table(displayName="Calibration", ref=f"A1:F{n}")
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    wk.add_table(t)
    wk["H1"], wk["I1"] = "Fitted in Excel", ""
    wk["H1"].font = BOLD
    wk["H2"], wk["I2"] = "a (minutes)", f"=INDEX(LINEST(D2:D{n},B2:B{n}),2)"
    wk["H3"], wk["I3"] = "b (minutes per km)", f"=INDEX(LINEST(D2:D{n},B2:B{n}),1)"
    wk["H4"], wk["I4"] = "Mean absolute error (min)", f"=SUMPRODUCT(ABS(F2:F{n}))/COUNT(F2:F{n})"
    wk["H5"], wk["I5"] = "Python fit, for comparison", f"a={a:.2f}, b={b:.4f}"
    _name(wb, "FitA", "Calibration!$I$2")
    _name(wb, "FitB", "Calibration!$I$3")
    for col, w in zip("ABCDEFHI", (18, 16, 16, 16, 15, 12, 26, 22)):
        wk.column_dimensions[col].width = w
    wk.freeze_panes = "A2"

    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    wb.save(path)
    return path
