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


@router.get("/daybook")
def get_daybook(
    date: str = Query(""),
    scope: str = Query("all"),  # all | cash | bank | receipts | payments | journal
    user: dict[str, Any] = Depends(require_form_access(43, 103, 135)),
) -> dict[str, Any]:
    params: dict[str, Any] = {"cid": COMPANY_ID}

    # If no date supplied, find latest date with vouchers
    target_date = date.strip()
    if not target_date:
        latest = fetch_scalar(
            'SELECT MAX("vVchrDateIso") FROM "tblVchrHead" WHERE "iCompID" = :cid',
            params,
        )
        target_date = str(latest or "2026-11-28")

    params["dt"] = target_date

    # Prev and Next transaction dates
    prev_date = fetch_scalar(
        'SELECT MAX("vVchrDateIso") FROM "tblVchrHead" WHERE "vVchrDateIso" < :dt AND "iCompID" = :cid',
        params,
    )
    next_date = fetch_scalar(
        'SELECT MIN("vVchrDateIso") FROM "tblVchrHead" WHERE "vVchrDateIso" > :dt AND "iCompID" = :cid',
        params,
    )

    # Opening Cash & Bank (prior to target_date)
    # Cash: subhead 5; Bank: subhead 22, 26
    cash_open = fetch_scalar(
        """
        SELECT COALESCE(SUM(CASE WHEN o."iOpenType"=2 THEN o."fOpenBal" ELSE -o."fOpenBal" END), 0)
        FROM "tblAcOpen" o
        JOIN "tblLedgerMast" l ON o."iLedgerID" = l."iLedgerID"
        WHERE o."iCompID" = :cid AND l."iAcSubHeadID" = 5
        """,
        params,
        default=0.0,
    ) or 0.0

    cash_tx_prior = fetch_scalar(
        """
        SELECT COALESCE(SUM(CASE WHEN vd."iAmntType"=2 THEN vd."fAmnt" ELSE -vd."fAmnt" END), 0)
        FROM "tblVchrDetl" vd
        JOIN "tblVchrHead" vh ON vd."iVchrID" = vh."iVchrID"
        JOIN "tblLedgerMast" l ON vd."iLedgerID" = l."iLedgerID"
        WHERE vh."iCompID" = :cid AND vh."vVchrDateIso" < :dt AND l."iAcSubHeadID" = 5
        """,
        params,
        default=0.0,
    ) or 0.0
    opening_cash = round(float(cash_open) + float(cash_tx_prior), 2)

    bank_open = fetch_scalar(
        """
        SELECT COALESCE(SUM(CASE WHEN o."iOpenType"=2 THEN o."fOpenBal" ELSE -o."fOpenBal" END), 0)
        FROM "tblAcOpen" o
        JOIN "tblLedgerMast" l ON o."iLedgerID" = l."iLedgerID"
        WHERE o."iCompID" = :cid AND l."iAcSubHeadID" IN (22, 26)
        """,
        params,
        default=0.0,
    ) or 0.0

    bank_tx_prior = fetch_scalar(
        """
        SELECT COALESCE(SUM(CASE WHEN vd."iAmntType"=2 THEN vd."fAmnt" ELSE -vd."fAmnt" END), 0)
        FROM "tblVchrDetl" vd
        JOIN "tblVchrHead" vh ON vd."iVchrID" = vh."iVchrID"
        JOIN "tblLedgerMast" l ON vd."iLedgerID" = l."iLedgerID"
        WHERE vh."iCompID" = :cid AND vh."vVchrDateIso" < :dt AND l."iAcSubHeadID" IN (22, 26)
        """,
        params,
        default=0.0,
    ) or 0.0
    opening_bank = round(float(bank_open) + float(bank_tx_prior), 2)

    # Vouchers for this date
    vchr_rows = fetch_all(
        """
        SELECT vh."iVchrID", vh."vVchrNo", vh."vVchrDate", vh."vVchrDateIso", vh."iVchrType",
               vh."vVchrFrom", vh."iBillID", vh."vBillNo", vh."vRemarks",
               vd."iLedgerID", vd."iAmntType", vd."fAmnt",
               vd."vInstNo" AS vChequeNo, vd."vNarration", lm."vAcName", lm."vAcCode", lm."iAcSubHeadID"
        FROM "tblVchrHead" vh
        JOIN "tblVchrDetl" vd ON vh."iVchrID" = vd."iVchrID"
        LEFT JOIN "tblLedgerMast" lm ON vd."iLedgerID" = lm."iLedgerID"
        WHERE vh."vVchrDateIso" = :dt AND vh."iCompID" = :cid
        ORDER BY vh."iVchrID" ASC, vd."iAmntType" DESC
        """,
        params,
    )

    # Group by Voucher ID for cash/bank calculation and manual vouchers
    vouchers_map: dict[int, dict[str, Any]] = {}
    day_cash_in = 0.0
    day_cash_out = 0.0
    day_bank_in = 0.0
    day_bank_out = 0.0
    total_debit = 0.0
    total_credit = 0.0

    for r in vchr_rows:
        vid = r["iVchrID"]
        if vid not in vouchers_map:
            vouchers_map[vid] = {
                "voucher_id": vid,
                "voucher_no": r.get("vVchrNo"),
                "date": r.get("vVchrDateIso"),
                "voucher_type": r.get("iVchrType"),
                "voucher_type_label": VCHR_TYPE_LABELS.get(r.get("iVchrType"), "Voucher"),
                "voucher_from": (r.get("vVchrFrom") or "").strip(),
                "voucher_from_label": VCHR_FROM_LABELS.get((r.get("vVchrFrom") or "").strip(), r.get("vVchrFrom") or "Voucher"),
                "bill_id": r.get("iBillID"),
                "bill_no": r.get("vBillNo"),
                "remarks": r.get("vRemarks"),
                "debit_lines": [],
                "credit_lines": [],
                "amount": 0.0,
            }

        v = vouchers_map[vid]
        amnt = float(r.get("fAmnt") or 0)
        subhead = r.get("iAcSubHeadID")
        line = {
            "ledger_id": r.get("iLedgerID"),
            "ledger_name": r.get("vAcName"),
            "amount": amnt,
            "cheque_no": r.get("vChequeNo"),
            "narration": r.get("vNarration"),
            "subhead_id": subhead,
        }

        if r.get("iAmntType") == 2:  # Debit
            v["debit_lines"].append(line)
            total_debit += amnt
            if subhead == 5:
                day_cash_in += amnt
            elif subhead in (22, 26):
                day_bank_in += amnt
        else:  # Credit
            v["credit_lines"].append(line)
            total_credit += amnt
            if subhead == 5:
                day_cash_out += amnt
            elif subhead in (22, 26):
                day_bank_out += amnt

        v["amount"] = max(
            sum(l["amount"] for l in v["debit_lines"]),
            sum(l["amount"] for l in v["credit_lines"]),
        )

    vouchers_list = list(vouchers_map.values())

    # Scope filtering
    if scope == "cash":
        vouchers_list = [v for v in vouchers_list if any(l.get("subhead_id") == 5 for l in v["debit_lines"] + v["credit_lines"])]
    elif scope == "bank":
        vouchers_list = [v for v in vouchers_list if any(l.get("subhead_id") in (22, 26) for l in v["debit_lines"] + v["credit_lines"])]
    elif scope == "receipts":
        vouchers_list = [v for v in vouchers_list if v["voucher_type"] == 1]
    elif scope == "payments":
        vouchers_list = [v for v in vouchers_list if v["voucher_type"] == 0]
    elif scope == "journal":
        vouchers_list = [v for v in vouchers_list if v["voucher_type"] in (2, 3, 4, 5)]

    # Batch-lookup Sale & Purchase bills so Day Book shows Party Name, Bill No, and Total Bill Amount (no GST bifurcation)
    sale_ids = sorted({int(v["bill_id"]) for v in vouchers_list if v["voucher_from"] in ("SB", "JB") and v.get("bill_id")})
    pur_ids = sorted({int(v["bill_id"]) for v in vouchers_list if v["voucher_from"] == "PB" and v.get("bill_id")})

    sale_map: dict[int, dict[str, Any]] = {}
    if sale_ids:
        placeholders = ", ".join(str(sid) for sid in sale_ids)
        sale_rows = fetch_all(
            f"""
            SELECT s."iSaleID", s."vSaleNoPrefix", s."vSaleNo", s."vCashPartyName",
                   l."vAcName" AS party_name, s."fNetAmnt", s."iFormType"
            FROM "tblSaleHead" s
            LEFT JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
            WHERE s."iSaleID" IN ({placeholders})
            """
        )
        for sr in sale_rows:
            sale_map[int(sr["iSaleID"])] = sr

    pur_map: dict[int, dict[str, Any]] = {}
    if pur_ids:
        placeholders = ", ".join(str(pid) for pid in pur_ids)
        pur_rows = fetch_all(
            f"""
            SELECT p."iPurID", p."vPurNo", p."vPurNoAuto", l."vAcName" AS supplier_name, p."fNetAmnt"
            FROM "tblPurHead" p
            LEFT JOIN "tblLedgerMast" l ON p."iPartyID" = l."iLedgerID"
            WHERE p."iPurID" IN ({placeholders})
            """
        )
        for pr in pur_rows:
            pur_map[int(pr["iPurID"])] = pr

    # Build clean Day Book entries collapsed by bill where applicable
    seen_bills: set[tuple[str, int]] = set()
    clean_entries: list[dict[str, Any]] = []

    for v in vouchers_list:
        vf = v["voucher_from"]
        bid = int(v["bill_id"]) if v.get("bill_id") else 0

        if vf in ("SB", "JB") and bid and bid in sale_map:
            key = ("SALE", bid)
            if key in seen_bills:
                continue
            seen_bills.add(key)
            sr = sale_map[bid]
            prefix = (sr.get("vSaleNoPrefix") or "").strip()
            no = (sr.get("vSaleNo") or "").strip()
            bill_no = f"{prefix}{no}" if prefix else no
            party_name = (sr.get("party_name") or sr.get("vCashPartyName") or "Cash Customer").strip()
            clean_entries.append({
                "voucher_id": v["voucher_id"],
                "bill_id": bid,
                "open_kind": "sale",
                "bill_no": bill_no or v["voucher_no"],
                "voucher_no": v["voucher_no"],
                "voucher_type": v["voucher_type"],
                "voucher_type_label": v["voucher_type_label"],
                "voucher_from_label": "Job Bill" if sr.get("iFormType") == 1 else "Parts Sale",
                "party_name": party_name,
                "amount": round(float(sr.get("fNetAmnt") or v["amount"]), 2),
            })
        elif vf == "PB" and bid and bid in pur_map:
            key = ("PUR", bid)
            if key in seen_bills:
                continue
            seen_bills.add(key)
            pr = pur_map[bid]
            bill_no = (pr.get("vPurNo") or pr.get("vPurNoAuto") or v["voucher_no"]).strip()
            party_name = (pr.get("supplier_name") or "Supplier").strip()
            clean_entries.append({
                "voucher_id": v["voucher_id"],
                "bill_id": bid,
                "open_kind": "purchase",
                "bill_no": bill_no,
                "voucher_no": v["voucher_no"],
                "voucher_type": v["voucher_type"],
                "voucher_type_label": v["voucher_type_label"],
                "voucher_from_label": "Parts Purchase",
                "party_name": party_name,
                "amount": round(float(pr.get("fNetAmnt") or v["amount"]), 2),
            })
        else:
            # Manual voucher or other type: pick main counterparty (skip Cash/Bank/GST/Round Off if another party exists)
            all_lines = v["debit_lines"] + v["credit_lines"]
            non_cash_party = [
                l["ledger_name"]
                for l in all_lines
                if l.get("ledger_name")
                and l.get("subhead_id") not in (5, 22, 26)
                and not any(k in l["ledger_name"].upper() for k in ("SGST", "CGST", "IGST", "ROUND OFF", "DISCOUNT"))
            ]
            if not non_cash_party:
                non_cash_party = [l["ledger_name"] for l in all_lines if l.get("ledger_name")]
            party_name = non_cash_party[0] if non_cash_party else (v.get("remarks") or "Voucher")
            bill_no = (v.get("bill_no") or "").strip() or v["voucher_no"]
            clean_entries.append({
                "voucher_id": v["voucher_id"],
                "bill_id": bid or None,
                "open_kind": "voucher",
                "bill_no": bill_no,
                "voucher_no": v["voucher_no"],
                "voucher_type": v["voucher_type"],
                "voucher_type_label": v["voucher_type_label"],
                "voucher_from_label": v["voucher_from_label"],
                "party_name": party_name,
                "amount": round(float(v["amount"] or 0), 2),
            })

    closing_cash = round(opening_cash + day_cash_in - day_cash_out, 2)
    closing_bank = round(opening_bank + day_bank_in - day_bank_out, 2)

    return {
        "date": target_date,
        "prev_date": prev_date,
        "next_date": next_date,
        "opening_cash": opening_cash,
        "opening_bank": opening_bank,
        "day_cash_in": round(day_cash_in, 2),
        "day_cash_out": round(day_cash_out, 2),
        "day_bank_in": round(day_bank_in, 2),
        "day_bank_out": round(day_bank_out, 2),
        "closing_cash": closing_cash,
        "closing_bank": closing_bank,
        "total_debit": round(total_debit, 2),
        "total_credit": round(total_credit, 2),
        "vouchers_count": len(clean_entries),
        "vouchers": clean_entries,
    }
