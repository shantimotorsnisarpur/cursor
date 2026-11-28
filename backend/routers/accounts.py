from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import require_form_access
from backend.config import COMPANY_ID
from backend.db import IS_SQLITE, fetch_all, fetch_one, fetch_scalar

router = APIRouter(prefix="/api/accounts", tags=["accounts"])

VCHR_FROM_LABELS = {
    "PB": "P.Purchase",
    "PR": "P.Purchase Return",
    "VB": "V.Purchase",
    "VR": "V.Purchase Return",
    "SB": "P.Sale Invoice",
    "SR": "P.Sale Return",
    "VSB": "Vehicle Sale",
    "VSR": "V.Sale Return",
    "JB": "Job Bill",
    "BK": "Vehicle Booking",
    "FR": "Financier Receipt",
    "WL": "Financier Advance",
    "SRP": "Sale Receipt",
    "VRP": "V.Sale Receipt",
    "EX": "Exchange Purchase",
    "REG": "RC Update",
    "INS": "Ins. Update",
    "GP": "Gate Pass",
    "": "Voucher",
}

VCHR_TYPE_LABELS = {
    0: "Payment",
    1: "Receipt",
    2: "Contra",
    3: "Journal",
    4: "Debit Note",
    5: "Credit Note",
}


@router.get("/groups")
def list_account_groups(user: dict[str, Any] = Depends(require_form_access(7, 101, 102))) -> dict[str, Any]:
    main_heads = fetch_all('SELECT "iAcMainHeadID", "vAcMainHeadName" FROM "tblAcMainHead" ORDER BY "iAcMainHeadID"')
    sub_heads = fetch_all('SELECT "iAcSubHeadID", "iAcHeadID", "vAcSubHeadName" FROM "tblAcSubHeadMast" ORDER BY "vAcSubHeadName"')
    return {"main_heads": main_heads, "sub_heads": sub_heads}


@router.get("/ledgers")
def list_ledgers(
    year_id: int = Query(8),
    q: str = Query(""),
    scope: str = Query("parties"),  # parties | cash_bank | all | non_zero
    sub_head_id: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(7, 76, 101, 102)),
) -> dict[str, Any]:
    """Mirrors uspVchrEntry @Action='GetAllAcBalance' with Dr/Cr balances."""
    clauses = ['l."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID, "yid": year_id}

    if scope == "parties":
        clauses.append('COALESCE(l."iAcType", 0) NOT IN (2, 3, 4)')
    elif scope == "cash_bank":
        clauses.append('l."iAcSubHeadID" IN (5, 22, 26)')

    if sub_head_id:
        clauses.append('l."iAcSubHeadID" = :shid')
        params["shid"] = sub_head_id

    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(l."vAcName" LIKE :q OR l."vMobileNo" LIKE :q OR l."vAcCode" LIKE :q '
            'OR l."vGSTIN" LIKE :q OR l."vAddress" LIKE :q)'
        )

    where_sql = " AND ".join(clauses)
    having_sql = ""
    if scope == "non_zero":
        having_sql = 'AND ABS(COALESCE(op."open_dr",0)-COALESCE(op."open_cr",0)+COALESCE(tx."tx_dr",0)-COALESCE(tx."tx_cr",0)) > 0.01'

    total = fetch_scalar(
        f"""
        SELECT COUNT(*)
        FROM "tblLedgerMast" l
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
        WHERE {where_sql} {having_sql}
        """,
        params,
        default=0,
    )

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size

    rows = fetch_all(
        f"""
        SELECT l."iLedgerID", l."vAcName", l."vAcCode", l."vMobileNo", l."vAddress", l."vGSTIN",
               l."iAcType", sh."vAcSubHeadName", mh."vAcMainHeadName",
               ROUND(CAST(COALESCE(op."open_dr",0)-COALESCE(op."open_cr",0)+COALESCE(tx."tx_dr",0)-COALESCE(tx."tx_cr",0) AS NUMERIC), 2) AS net_balance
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
        WHERE {where_sql} {having_sql}
        ORDER BY ABS(COALESCE(op."open_dr",0)-COALESCE(op."open_cr",0)+COALESCE(tx."tx_dr",0)-COALESCE(tx."tx_cr",0)) DESC, l."vAcName" ASC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        nb = float(r.get("net_balance") or 0)
        r["abs_balance"] = round(abs(nb), 2)
        r["dr_cr"] = "Dr" if nb > 0.005 else ("Cr" if nb < -0.005 else "")

    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/ledgers/{ledger_id}/statement")
def ledger_statement(
    ledger_id: int,
    year_id: int = Query(8),
    user: dict[str, Any] = Depends(require_form_access(7, 101, 102)),
) -> dict[str, Any]:
    """Mirrors uspVchrEntry @Action='GetOneYearLedger' + Opening Balance."""
    ledger = fetch_one(
        """
        SELECT l.*, sh."vAcSubHeadName", mh."vAcMainHeadName"
        FROM "tblLedgerMast" l
        LEFT JOIN "tblAcSubHeadMast" sh ON l."iAcSubHeadID" = sh."iAcSubHeadID"
        LEFT JOIN "tblAcHeadMast" ah ON l."iAcHeadID" = ah."iAcHeadID"
        LEFT JOIN "tblAcMainHead" mh ON ah."iAcMainHeadID" = mh."iAcMainHeadID"
        WHERE l."iLedgerID" = :lid
        """,
        {"lid": ledger_id},
    )
    if not ledger:
        raise HTTPException(status_code=404, detail="Ledger account not found")

    # Opening balance for this year (including prior year carry forward when bYearWiseAc=0)
    op_row = fetch_one(
        """
        SELECT
            COALESCE((SELECT SUM(CASE WHEN "iOpenType"=2 THEN COALESCE("fOpenBal",0) ELSE -COALESCE("fOpenBal",0) END)
                      FROM "tblAcOpen" WHERE "iLedgerID" = :lid AND "iYearID" <= :yid AND "iCompID" = :cid), 0)
            +
            COALESCE((SELECT SUM(CASE WHEN vd."iAmntType"=2 THEN COALESCE(vd."fAmnt",0) ELSE -COALESCE(vd."fAmnt",0) END)
                      FROM "tblVchrDetl" vd
                      INNER JOIN "tblVchrHead" vh ON vd."iVchrID" = vh."iVchrID"
                      WHERE vd."iLedgerID" = :lid AND vh."iYearID" < :yid AND vh."iCompID" = :cid), 0)
            AS opening_net
        """,
        {"lid": ledger_id, "yid": year_id, "cid": COMPANY_ID},
    )
    opening_net = round(float((op_row or {}).get("opening_net") or 0), 2)

    # Counterparty lines just like GetOneYearLedger
    tx_rows = fetch_all(
        """
        SELECT vh."iVchrID", vh."vVchrNo", vh."vVchrDate", vh."vVchrDateIso",
               vh."iVchrType", vh."vVchrFrom", vh."iBillID", vh."vRemarks",
               cp."iAmntType" AS cp_amnt_type,
               CASE WHEN cp."iAmntType" = 1 THEN 'To ' || COALESCE(lm."vAcName", '')
                    ELSE 'By ' || COALESCE(lm."vAcName", '') END AS particulars,
               CASE WHEN cp."iAmntType" = 1 THEN ROUND(CAST(COALESCE(cp."fAmnt", 0) AS NUMERIC), 2) ELSE 0 END AS debit,
               CASE WHEN cp."iAmntType" = 2 THEN ROUND(CAST(COALESCE(cp."fAmnt", 0) AS NUMERIC), 2) ELSE 0 END AS credit,
               cp."vNarration"
        FROM "tblVchrHead" vh
        INNER JOIN "tblVchrDetl" self_vd ON vh."iVchrID" = self_vd."iVchrID" AND self_vd."iLedgerID" = :lid
        INNER JOIN "tblVchrDetl" cp ON vh."iVchrID" = cp."iVchrID" AND cp."iLedgerID" <> :lid
        LEFT JOIN "tblLedgerMast" lm ON cp."iLedgerID" = lm."iLedgerID"
        WHERE vh."iYearID" = :yid AND vh."iCompID" = :cid
        ORDER BY vh."vVchrDateIso" ASC, vh."iVchrID" ASC
        """,
        {"lid": ledger_id, "yid": year_id, "cid": COMPANY_ID},
    )

    running = opening_net
    total_dr = 0.0
    total_cr = 0.0
    for r in tx_rows:
        dr = float(r["debit"] or 0)
        cr = float(r["credit"] or 0)
        total_dr += dr
        total_cr += cr
        running = round(running + dr - cr, 2)
        r["running_balance"] = abs(running)
        r["running_dr_cr"] = "Dr" if running > 0.005 else ("Cr" if running < -0.005 else "")
        r["vchr_from_label"] = VCHR_FROM_LABELS.get((r.get("vVchrFrom") or "").strip(), r.get("vVchrFrom") or "Voucher")
        r["vchr_type_label"] = VCHR_TYPE_LABELS.get(r.get("iVchrType"), "Voucher")

    return {
        "ledger": ledger,
        "opening_balance": abs(opening_net),
        "opening_dr_cr": "Dr" if opening_net > 0.005 else ("Cr" if opening_net < -0.005 else ""),
        "closing_balance": abs(running),
        "closing_dr_cr": "Dr" if running > 0.005 else ("Cr" if running < -0.005 else ""),
        "total_debit": round(total_dr, 2),
        "total_credit": round(total_cr, 2),
        "entries": tx_rows,
    }


@router.get("/vouchers")
def list_vouchers(
    year_id: int | None = Query(None),
    vchr_type: int | None = Query(None),
    vchr_from: str = Query(""),
    q: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(43, 103, 135)),
) -> dict[str, Any]:
    clauses = ['vh."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}
    if year_id:
        clauses.append('vh."iYearID" = :yid')
        params["yid"] = year_id
    if vchr_type is not None:
        clauses.append('vh."iVchrType" = :vt')
        params["vt"] = vchr_type
    if vchr_from:
        clauses.append('vh."vVchrFrom" = :vf')
        params["vf"] = vchr_from
    if date_from:
        clauses.append('vh."vVchrDateIso" >= :df')
        params["df"] = date_from
    if date_to:
        clauses.append('vh."vVchrDateIso" <= :dt')
        params["dt"] = date_to
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(vh."vVchrNo" LIKE :q OR vh."vRemarks" LIKE :q OR vh."vBillNo" LIKE :q '
            'OR EXISTS (SELECT 1 FROM "tblVchrDetl" vd JOIN "tblLedgerMast" lm ON vd."iLedgerID"=lm."iLedgerID" '
            'WHERE vd."iVchrID"=vh."iVchrID" AND lm."vAcName" LIKE :q))'
        )
    where_sql = " AND ".join(clauses)
    total = fetch_scalar(f'SELECT COUNT(*) FROM "tblVchrHead" vh WHERE {where_sql}', params, default=0)
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    agg_expr = (
        "GROUP_CONCAT(lm.\"vAcName\", ' / ')"
        if IS_SQLITE
        else "STRING_AGG(lm.\"vAcName\", ' / ')"
    )
    rows = fetch_all(
        f"""
        SELECT vh."iVchrID", vh."iVchrType", vh."vVchrNo", vh."vVchrDate", vh."vVchrFrom",
               vh."vBillNo", vh."vRemarks",
               (SELECT COALESCE(SUM(CASE WHEN vd."iAmntType"=2 THEN vd."fAmnt" ELSE 0 END), 0)
                FROM "tblVchrDetl" vd WHERE vd."iVchrID" = vh."iVchrID") AS amount,
               (SELECT {agg_expr}
                FROM "tblVchrDetl" vd
                LEFT JOIN "tblLedgerMast" lm ON vd."iLedgerID" = lm."iLedgerID"
                WHERE vd."iVchrID" = vh."iVchrID") AS ledgers_summary
        FROM "tblVchrHead" vh
        WHERE {where_sql}
        ORDER BY vh."vVchrDateIso" DESC, vh."iVchrID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["vchr_type_label"] = VCHR_TYPE_LABELS.get(r.get("iVchrType"), "Voucher")
        r["vchr_from_label"] = VCHR_FROM_LABELS.get((r.get("vVchrFrom") or "").strip(), r.get("vVchrFrom") or "Voucher")
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/vouchers/{vchr_id}")
def get_voucher_detail(
    vchr_id: int,
    user: dict[str, Any] = Depends(require_form_access(43, 103, 135)),
) -> dict[str, Any]:
    head = fetch_one('SELECT * FROM "tblVchrHead" WHERE "iVchrID" = :vid', {"vid": vchr_id})
    if not head:
        raise HTTPException(status_code=404, detail="Voucher not found")
    head["vchr_type_label"] = VCHR_TYPE_LABELS.get(head.get("iVchrType"), "Voucher")
    head["vchr_from_label"] = VCHR_FROM_LABELS.get((head.get("vVchrFrom") or "").strip(), head.get("vVchrFrom") or "Voucher")
    lines = fetch_all(
        """
        SELECT vd.*, lm."vAcName", lm."vAcCode"
        FROM "tblVchrDetl" vd
        LEFT JOIN "tblLedgerMast" lm ON vd."iLedgerID" = lm."iLedgerID"
        WHERE vd."iVchrID" = :vid
        """,
        {"vid": vchr_id},
    )
    for ln in lines:
        ln["dr_cr"] = "Dr" if ln.get("iAmntType") == 2 else "Cr"
    return {"head": head, "lines": lines}
