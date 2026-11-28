from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Query

from backend.auth import get_current_user, require_form_access
from backend.config import COMPANY_ID
from backend.db import fetch_all, fetch_one
from backend.utils import full_bill_no

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/forms")
def list_autowheel_forms(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return all 174 active AutoWheel forms/reports tagged with user's permission and web-app phase status."""
    forms = fetch_all(
        'SELECT "iFormID", "vFormName", "iFormType", "iUsedIn", "bActive" FROM "tblFormMast" WHERE COALESCE("bActive",1)=1 ORDER BY "iFormType", "iFormID"'
    )
    web_routes = {
        2: "parts-catalog",
        7: "accounts-ledgers",
        12: "showroom-chassis",
        35: "workshop-estimates",
        36: "workshop-jobs",
        38: "parts-sales",
        39: "parts-sales",
        40: "showroom-quotations",
        42: "showroom-sales",
        43: "accounts-vouchers",
        45: "parts-purchases",
        46: "parts-purchases",
        49: "showroom-enquiries",
        76: "reports-outstanding",
        101: "accounts-ledgers",
        102: "accounts-ledgers",
        103: "accounts-vouchers",
        104: "reports-trial-balance",
        108: "parts-catalog",
        112: "workshop-history",
        113: "showroom-chassis",
        115: "parts-sales",
        117: "showroom-sales",
        118: "parts-purchases",
        120: "reports-gst",
        122: "reports-gst",
        124: "reports-gst",
        128: "reports-gst",
        129: "reports-gst",
        130: "reports-gst",
        131: "reports-gst",
        132: "reports-gst",
        133: "reports-job-register",
        135: "accounts-vouchers",
        136: "showroom-enquiries",
        143: "showroom-chassis",
        148: "parts-catalog",
    }
    rights = user.get("rights", {})
    full = user.get("is_full_access", False)
    out = []
    for f in forms:
        fid = int(f["iFormID"])
        can_view = full or bool(rights.get(fid, {}).get("view", False))
        out.append(
            {
                "form_id": fid,
                "name": f["vFormName"],
                "kind": "Report" if f["iFormType"] == 1 else "Form / Master",
                "module": {0: "Common / Accounts", 1: "Showroom", 2: "Workshop"}.get(f["iUsedIn"], "Common"),
                "can_view": can_view,
                "web_view": web_routes.get(fid),
            }
        )
    return {"forms": out}


@router.get("/gst-summary")
def gst_summary(
    year_id: int = Query(8),
    date_from: str = Query(""),
    date_to: str = Query(""),
    user: dict[str, Any] = Depends(require_form_access(120, 122, 124, 128, 129, 130, 131, 132)),
) -> dict[str, Any]:
    params: dict[str, Any] = {"yid": year_id, "cid": COMPANY_ID}
    date_clause_vs = ""
    date_clause_ps = ""
    date_clause_pu = ""
    if date_from:
        params["df"] = date_from
        date_clause_vs += ' AND "vSaleDateIso" >= :df'
        date_clause_ps += ' AND "vSaleDateIso" >= :df'
        date_clause_pu += ' AND "vPurDateIso" >= :df'
    if date_to:
        params["dt"] = date_to
        date_clause_vs += ' AND "vSaleDateIso" <= :dt'
        date_clause_ps += ' AND "vSaleDateIso" <= :dt'
        date_clause_pu += ' AND "vPurDateIso" <= :dt'

    vsale = fetch_one(
        f"""
        SELECT COUNT(*) AS bills,
               COALESCE(SUM("fGrossAmnt"),0) AS taxable,
               COALESCE(SUM("fTSGSTAmnt"),0) AS sgst,
               COALESCE(SUM("fTCGSTAmnt"),0) AS cgst,
               COALESCE(SUM("fTIGSTAmnt"),0) AS igst,
               COALESCE(SUM("fNetAmnt"),0) AS net
        FROM "tblVSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND COALESCE("bIsCancelled",0)=0 {date_clause_vs}
        """,
        params,
    ) or {}

    parts_job = fetch_one(
        f"""
        SELECT COUNT(*) AS bills,
               COALESCE(SUM("fGrossAmnt"),0) AS taxable,
               COALESCE(SUM("fTSGSTAmnt"),0) AS sgst,
               COALESCE(SUM("fTCGSTAmnt"),0) AS cgst,
               COALESCE(SUM("fTIGSTAmnt"),0) AS igst,
               COALESCE(SUM("fNetAmnt"),0) AS net
        FROM "tblSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND COALESCE("bIsCancelled",0)=0 {date_clause_ps}
        """,
        params,
    ) or {}

    purchase = fetch_one(
        f"""
        SELECT COUNT(*) AS bills,
               COALESCE(SUM("fGrossAmnt"),0) AS taxable,
               COALESCE(SUM("fTSGSTAmnt"),0) AS sgst,
               COALESCE(SUM("fTCGSTAmnt"),0) AS cgst,
               COALESCE(SUM("fTIGSTAmnt"),0) AS igst,
               COALESCE(SUM("fNetAmnt"),0) AS net
        FROM "tblPurHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid {date_clause_pu}
        """,
        params,
    ) or {}

    # GSTR-1 B2B vs B2C breakdown (B2B = party has non-empty GSTIN)
    b2b_parts = fetch_all(
        f"""
        SELECT l."vGSTIN", l."vAcName", COUNT(*) AS invoices,
               ROUND(CAST(SUM(s."fGrossAmnt") AS NUMERIC), 2) AS taxable,
               ROUND(CAST(SUM(s."fTSGSTAmnt") AS NUMERIC), 2) AS sgst,
               ROUND(CAST(SUM(s."fTCGSTAmnt") AS NUMERIC), 2) AS cgst,
               ROUND(CAST(SUM(s."fTIGSTAmnt") AS NUMERIC), 2) AS igst,
               ROUND(CAST(SUM(s."fNetAmnt") AS NUMERIC), 2) AS net
        FROM "tblSaleHead" s
        INNER JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
        WHERE s."iYearID" = :yid AND s."iCompID" = :cid AND COALESCE(s."bIsCancelled",0)=0
          AND TRIM(COALESCE(l."vGSTIN", '')) <> '' {date_clause_ps.replace('"vSaleDateIso"', 's."vSaleDateIso"')}
        GROUP BY l."vGSTIN", l."vAcName"
        ORDER BY net DESC
        LIMIT 50
        """,
        params,
    )

    hsn_summary = fetch_all(
        f"""
        SELECT COALESCE(NULLIF(TRIM(p."vHSNCode"), ''), 'N/A') AS hsn,
               ROUND(CAST(SUM(sd."fQty") AS NUMERIC), 2) AS qty,
               ROUND(CAST(SUM(sd."fTaxableAmnt") AS NUMERIC), 2) AS taxable,
               ROUND(CAST(SUM(sd."fSGSTAmnt") AS NUMERIC), 2) AS sgst,
               ROUND(CAST(SUM(sd."fCGSTAmnt") AS NUMERIC), 2) AS cgst,
               ROUND(CAST(SUM(sd."fIGSTAmnt") AS NUMERIC), 2) AS igst,
               ROUND(CAST(SUM(sd."fAmnt") AS NUMERIC), 2) AS total
        FROM "tblSaleDetl" sd
        INNER JOIN "tblSaleHead" s ON sd."iSaleID" = s."iSaleID"
        LEFT JOIN "tblProductMast" p ON sd."iProductID" = p."iProductID"
        WHERE s."iYearID" = :yid AND s."iCompID" = :cid AND COALESCE(s."bIsCancelled",0)=0
              {date_clause_ps.replace('"vSaleDateIso"', 's."vSaleDateIso"')}
        GROUP BY COALESCE(NULLIF(TRIM(p."vHSNCode"), ''), 'N/A')
        ORDER BY total DESC
        LIMIT 50
        """,
        params,
    )

    return {
        "vehicle_sales": vsale,
        "parts_and_job_sales": parts_job,
        "purchases": purchase,
        "b2b_parties": b2b_parts,
        "hsn_summary": hsn_summary,
    }


@router.get("/job-register")
def job_register(
    year_id: int = Query(8),
    date_from: str = Query(""),
    date_to: str = Query(""),
    limit: int = Query(200, ge=1, le=1000),
    user: dict[str, Any] = Depends(require_form_access(133)),
) -> dict[str, Any]:
    """Mirrors uspJobService @Action='GetJobRegister' with Oil / Labour / Parts breakdown."""
    clauses = ['j."iYearID" = :yid', 'j."iCompID" = :cid']
    params: dict[str, Any] = {"yid": year_id, "cid": COMPANY_ID, "lim": limit}
    if date_from:
        clauses.append('j."vJobDateIso" >= :df')
        params["df"] = date_from
    if date_to:
        clauses.append('j."vJobDateIso" <= :dt')
        params["dt"] = date_to
    where_sql = " AND ".join(clauses)

    rows = fetch_all(
        f"""
        SELECT j."iJobServiceID", j."vJobServicePrefix", j."vJobNo", j."vJobDate",
               pm."vProductName", am."vAcName", am."vMobileNo",
               sh."vServiceHeadName", st."vServiceTypeName",
               j."vRegistrationNo", j."vChassisNo", j."iKMs", j."bIsOilChange",
               mech."vEmpName" AS mechanic_name, sup."vEmpName" AS supervisor_name,
               jb."vSaleNoPrefix" AS bill_prefix, jb."vSaleNo" AS bill_no, jb."vSaleDate" AS bill_date,
               ROUND(CAST(COALESCE(jb."fNetAmnt", 0) AS NUMERIC), 2) AS net_amount,
               ROUND(CAST(COALESCE((
                   SELECT SUM(sd."fAmnt") FROM "tblSaleDetl" sd
                   INNER JOIN "tblProductMast" p2 ON sd."iProductID" = p2."iProductID"
                   WHERE sd."iSaleID" = jb."iSaleID" AND p2."iCategoryID" = 3
               ), 0) AS NUMERIC), 2) AS oil_amount,
               ROUND(CAST(COALESCE((
                   SELECT SUM(sd."fAmnt") FROM "tblSaleDetl" sd
                   INNER JOIN "tblProductMast" p2 ON sd."iProductID" = p2."iProductID"
                   WHERE sd."iSaleID" = jb."iSaleID" AND p2."iCategoryID" IN (4, 5)
               ), 0) AS NUMERIC), 2) AS labour_amount,
               ROUND(CAST(COALESCE((
                   SELECT SUM(sd."fAmnt") FROM "tblSaleDetl" sd
                   INNER JOIN "tblProductMast" p2 ON sd."iProductID" = p2."iProductID"
                   WHERE sd."iSaleID" = jb."iSaleID" AND p2."iCategoryID" IN (1, 2, 6, 7, 10, 12, 13, 14, 15)
               ), 0) AS NUMERIC), 2) AS parts_amount
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" am ON j."iLedgerID" = am."iLedgerID"
        LEFT JOIN "tblProductMast" pm ON j."iProductID" = pm."iProductID"
        LEFT JOIN "tblServiceHead" sh ON j."iServiceHeadID" = sh."iServiceHeadID"
        LEFT JOIN "tblServiceType" st ON j."iServiceTypeID" = st."iServiceTypeID"
        LEFT JOIN "tblEmpMast" mech ON j."iMechanicID" = mech."iEmpID"
        LEFT JOIN "tblEmpMast" sup ON j."iSupervisorID" = sup."iEmpID"
        LEFT JOIN "tblSaleHead" jb ON j."iJobServiceID" = jb."iJobServiceID" AND COALESCE(jb."bIsCancelled",0)=0
        WHERE {where_sql}
        ORDER BY j."vJobDateIso" DESC, j."iJobServiceID" DESC
        LIMIT :lim
        """,
        params,
    )
    for r in rows:
        r["job_no_full"] = full_bill_no(r.get("vJobServicePrefix"), r.get("vJobNo"))
        r["bill_no_full"] = full_bill_no(r.get("bill_prefix"), r.get("bill_no")) if r.get("bill_no") else ""
    return {"items": rows}


@router.get("/trial-balance")
def trial_balance(
    year_id: int = Query(8),
    user: dict[str, Any] = Depends(require_form_access(104, 105, 106, 107)),
) -> dict[str, Any]:
    """Group-wise account summary across all tblAcMainHead & tblAcSubHeadMast."""
    rows = fetch_all(
        """
        SELECT mh."iAcMainHeadID", mh."vAcMainHeadName",
               sh."iAcSubHeadID", sh."vAcSubHeadName",
               COUNT(DISTINCT l."iLedgerID") AS ledger_count,
               ROUND(CAST(SUM(COALESCE(op."open_dr",0)-COALESCE(op."open_cr",0)+COALESCE(tx."tx_dr",0)-COALESCE(tx."tx_cr",0)) AS NUMERIC), 2) AS net_balance
        FROM "tblLedgerMast" l
        LEFT JOIN "tblAcSubHeadMast" sh ON l."iAcSubHeadID" = sh."iAcSubHeadID"
        LEFT JOIN "tblAcHeadMast" ah ON l."iAcHeadID" = ah."iAcHeadID"
        LEFT JOIN "tblAcMainHead" mh ON ah."iAcMainHeadID" = mh."iAcMainHeadID"
        LEFT JOIN (
            SELECT "iLedgerID",
                   SUM(CASE WHEN "iOpenType"=2 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_dr,
                   SUM(CASE WHEN "iOpenType"=1 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_cr
            FROM "tblAcOpen" WHERE "iYearID" <= :yid AND "iCompID" = :cid GROUP BY "iLedgerID"
        ) op ON l."iLedgerID" = op."iLedgerID"
        LEFT JOIN (
            SELECT vd."iLedgerID",
                   SUM(CASE WHEN vd."iAmntType"=2 THEN COALESCE(vd."fAmnt",0) ELSE 0 END) AS tx_dr,
                   SUM(CASE WHEN vd."iAmntType"=1 THEN COALESCE(vd."fAmnt",0) ELSE 0 END) AS tx_cr
            FROM "tblVchrDetl" vd
            INNER JOIN "tblVchrHead" vh ON vd."iVchrID" = vh."iVchrID"
            WHERE vh."iYearID" <= :yid AND vh."iCompID" = :cid
            GROUP BY vd."iLedgerID"
        ) tx ON l."iLedgerID" = tx."iLedgerID"
        WHERE l."iCompID" = :cid
        GROUP BY mh."iAcMainHeadID", mh."vAcMainHeadName", sh."iAcSubHeadID", sh."vAcSubHeadName"
        ORDER BY mh."iAcMainHeadID", sh."vAcSubHeadName"
        """,
        {"yid": year_id, "cid": COMPANY_ID},
    )
    total_dr = 0.0
    total_cr = 0.0
    for r in rows:
        nb = float(r.get("net_balance") or 0)
        if nb > 0:
            r["debit"] = round(nb, 2)
            r["credit"] = 0.0
            total_dr += nb
        else:
            r["debit"] = 0.0
            r["credit"] = round(abs(nb), 2)
            total_cr += abs(nb)

    return {
        "groups": rows,
        "total_debit": round(total_dr, 2),
        "total_credit": round(total_cr, 2),
    }


@router.get("/outstanding")
def party_outstanding(
    year_id: int = Query(8),
    side: str = Query("receivable"),  # receivable (Dr) | payable (Cr)
    q: str = Query(""),
    limit: int = Query(100, ge=1, le=500),
    user: dict[str, Any] = Depends(require_form_access(76, 102)),
) -> dict[str, Any]:
    params: dict[str, Any] = {"yid": year_id, "cid": COMPANY_ID, "lim": limit}
    q_clause = ""
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        q_clause = 'AND (l."vAcName" LIKE :q OR l."vMobileNo" LIKE :q OR l."vAddress" LIKE :q)'

    cmp_sql = "net_bal > 0.01" if side == "receivable" else "net_bal < -0.01"
    order_sql = "net_bal DESC" if side == "receivable" else "net_bal ASC"

    rows = fetch_all(
        f"""
        SELECT * FROM (
            SELECT l."iLedgerID", l."vAcName", l."vMobileNo", l."vAddress",
                   sh."vAcSubHeadName",
                   ROUND(CAST(COALESCE(op."open_dr",0)-COALESCE(op."open_cr",0)+COALESCE(tx."tx_dr",0)-COALESCE(tx."tx_cr",0) AS NUMERIC), 2) AS net_bal
            FROM "tblLedgerMast" l
            LEFT JOIN "tblAcSubHeadMast" sh ON l."iAcSubHeadID" = sh."iAcSubHeadID"
            LEFT JOIN (
                SELECT "iLedgerID",
                       SUM(CASE WHEN "iOpenType"=2 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_dr,
                       SUM(CASE WHEN "iOpenType"=1 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_cr
                FROM "tblAcOpen" WHERE "iYearID" <= :yid AND "iCompID" = :cid GROUP BY "iLedgerID"
            ) op ON l."iLedgerID" = op."iLedgerID"
            LEFT JOIN (
                SELECT vd."iLedgerID",
                       SUM(CASE WHEN vd."iAmntType"=2 THEN COALESCE(vd."fAmnt",0) ELSE 0 END) AS tx_dr,
                       SUM(CASE WHEN vd."iAmntType"=1 THEN COALESCE(vd."fAmnt",0) ELSE 0 END) AS tx_cr
                FROM "tblVchrDetl" vd
                INNER JOIN "tblVchrHead" vh ON vd."iVchrID" = vh."iVchrID"
                WHERE vh."iYearID" <= :yid AND vh."iCompID" = :cid
                GROUP BY vd."iLedgerID"
            ) tx ON l."iLedgerID" = tx."iLedgerID"
            WHERE l."iCompID" = :cid AND COALESCE(l."iAcType", 0) NOT IN (2, 3, 4) {q_clause}
        ) t
        WHERE {cmp_sql}
        ORDER BY {order_sql}
        LIMIT :lim
        """,
        params,
    )
    total_amt = 0.0
    for r in rows:
        amt = round(abs(float(r["net_bal"] or 0)), 2)
        r["amount"] = amt
        r["dr_cr"] = "Dr" if side == "receivable" else "Cr"
        total_amt += amt

    return {"items": rows, "total_amount": round(total_amt, 2)}
