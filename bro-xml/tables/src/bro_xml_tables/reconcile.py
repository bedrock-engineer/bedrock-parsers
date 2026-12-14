"""The loaded database against BRO's own summary of each object.

BRO's characteristics service (`/characteristics/searches`) returns, per object, a
summary BRO computes itself: its quality regime, locations, depths, dates and main
codes. The corpus sampling saved it for every corpus object
(`corpus/<type>.characteristics.json`). Each field is
compared with what the database holds for the same BRO-ID; any difference is a bug
or a documented decision.
"""

from __future__ import annotations

import json

import adbc_driver_postgresql.dbapi as adbc

from .paths import CORPUS

# characteristic → SQL over cpt.cpt and the tables, and how to compare
CPT = {
    "qualityRegime": ("s.quality_regime", "text"),
    "deliveryAccountableParty": ("s.delivery_accountable_party", "text"),
    "objectRegistrationTime": ("rh.object_registration_time", "text"),
    "underReview": ("case when rh.under_review then 'ja' else 'nee' end", "text"),
    "localVerticalReferencePoint": ("vp.local_vertical_reference_point", "text"),
    "verticalDatum": ("vp.vertical_datum", "text"),
    "cptStandard": ("s.cpt_standard", "text"),
    "offset": ("vp.vertical_offset", "number"),
    "qualityClass": ("cs.quality_class", "text"),
    "researchReportDate": ("s.research_report_date", "date"),
    "startTime": ("t.phenomenon_time", "text"),
    "predrilledDepth": ("tr.predrilled_depth", "number"),
    "finalDepth": ("tr.final_depth", "number"),
    "surveyPurpose": ("s.survey_purpose", "text"),
    "dissipationTestPerformed": (
        "case when cs.dissipation_test_performed then 'ja' else 'nee' end",
        "text",
    ),
    "stopCriterion": ("cs.stop_criterion", "text"),
    "standardizedLocation": (
        "st_y(sl.location) || ' ' || st_x(sl.location)",
        "point",
    ),
    "deliveredLocation": (
        "st_x(dl.location) || ' ' || st_y(dl.location)",
        "point",
    ),
}
CPT_FROM = """from cpt.geotechnical_cpt_survey s
join cpt.registration_history rh using (bro_id)
join cpt.delivered_location dl using (bro_id)
join cpt.standardized_location sl using (bro_id)
join cpt.delivered_vertical_position vp using (bro_id)
join cpt.cone_penetrometer_survey cs using (bro_id)
join cpt.trajectory tr using (bro_id)
join cpt.cone_penetration_test t using (bro_id)"""


def characteristics(name: str) -> dict[str, dict[str, str]]:
    """BRO's summaries of the corpus objects, by BRO-ID, as the sampling saved them."""
    path = CORPUS / f"{name}.characteristics.json"
    return json.loads(path.read_text(encoding="utf-8"))


def same(kind: str, ours, theirs: str) -> bool:
    if ours is None:
        return theirs in ("", None)
    if kind == "number":
        return abs(float(ours) - float(theirs)) < 5e-4
    if kind == "point":
        a, b = (list(map(float, v.split())) for v in (ours, theirs))
        return all(abs(x - y) < 1e-6 for x, y in zip(a, b, strict=True))
    if kind == "date":
        return ours == theirs or (ours == "onbekend" and theirs == "")
    return str(ours) == theirs


def reconcile(uri: str, name: str = "cpt") -> dict:
    summaries = characteristics(name)
    columns = ", ".join(f"{sql} as {key}" for key, (sql, _) in CPT.items())
    with adbc.connect(uri) as connection, connection.cursor() as cursor:
        cursor.execute(f"select s.bro_id, {columns} {CPT_FROM}")
        rows = cursor.fetchall()
        names = [d[0] for d in cursor.description]
    compared, differences, missing = 0, [], []
    for row in rows:
        ours = dict(zip(names, row, strict=True))
        theirs = summaries.get(ours["bro_id"])
        if theirs is None:
            missing.append(ours["bro_id"])
            continue
        for key, (_, kind) in CPT.items():
            if key not in theirs and ours[key.lower()] is None:
                continue
            compared += 1
            if not same(kind, ours[key.lower()], theirs.get(key, "")):
                differences.append(
                    {
                        "broId": ours["bro_id"],
                        "field": key,
                        "ours": ours[key.lower()],
                        "bro": theirs.get(key),
                    }
                )
    return {
        "objects": len(rows) - len(missing),
        "notInSummaries": missing,
        "fieldsCompared": compared,
        "differences": differences,
    }
