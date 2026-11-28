from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Query

from backend.auth import get_current_user
from backend.config import COMPANY_ID
from backend.db import fetch_all, fetch_one, fetch_scalar
from backend.utils import full_bill_no

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def get_dashboard(
    year_id: int = Query(8, ge=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    params = {"yid": year_id, "cid": COMPANY_ID}

    vsale = fetch_one(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM("fNetAmnt"), 0) AS total
        FROM "tblVSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND COALESCE("bIsCancelled", 0) = 0
        """,
        params,
    ) or {"cnt": 0, "total": 0}

    parts_sale = fetch_one(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM("fNetAmnt"), 0) AS total
        FROM "tblSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND "iFormType" = 0 AND COALESCE("bIsCancelled", 0) = 0
        """,
        params,
    ) or {"cnt": 0, "total": 0}

    job_bill = fetch_one(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM("fNetAmnt"), 0) AS total
        FROM "tblSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND "iFormType" = 1 AND COALESCE("bIsCancelled", 0) = 0
        """,
        params,
    ) or {"cnt": 0, "total": 0}

    jobs_summary = fetch_one(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN COALESCE("bIsClosed",0)=0 AND COALESCE("bIsBilled",0)=0 AND COALESCE("bIsReady",0)=0 AND COALESCE("bIsIssued",0)=0 THEN 1 ELSE 0 END) AS open_cnt,
            SUM(CASE WHEN COALESCE("bIsIssued",0)=1 AND COALESCE("bIsReady",0)=0 AND COALESCE("bIsBilled",0)=0 AND COALESCE("bIsClosed",0)=0 THEN 1 ELSE 0 END) AS issued_cnt,
            SUM(CASE WHEN COALESCE("bIsReady",0)=1 AND COALESCE("bIsBilled",0)=0 AND COALESCE("bIsClosed",0)=0 THEN 1 ELSE 0 END) AS ready_cnt,
            SUM(CASE WHEN COALESCE("bIsBilled",0)=1 THEN 1 ELSE 0 END) AS billed_cnt,
            SUM(CASE WHEN COALESCE("bIsClosed",0)=1 THEN 1 ELSE 0 END) AS closed_cnt
        FROM "tblJobService"
        WHERE "iYearID" = :yid AND "iCompID" = :cid
        """,
        params,
    ) or {}

    chassis_stock = fetch_scalar(
        """
        SELECT COUNT(*) FROM "tblChassis"
        WHERE "iCompID" = :cid AND "vChassisFrom" <> 'JS' AND COALESCE("bInOut", 0) = 0
        """,
        {"cid": COMPANY_ID},
        default=0,
    )

    enquiries_cnt = fetch_scalar(
        'SELECT COUNT(*) FROM "tblEnquiry" WHERE "iYearID" = :yid AND "iCompID" = :cid',
        params,
        default=0,
    )

    purchases = fetch_one(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM("fNetAmnt"), 0) AS total
        FROM "tblPurHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid
        """,
        params,
    ) or {"cnt": 0, "total": 0}

    # Monthly trend (vehicle + parts + job bills)
    vs_monthly = fetch_all(
        """
        SELECT SUBSTR("vSaleDateIso", 1, 7) AS ym, COALESCE(SUM("fNetAmnt"), 0) AS total, COUNT(*) AS cnt
        FROM "tblVSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND COALESCE("bIsCancelled",0)=0 AND "vSaleDateIso" IS NOT NULL
        GROUP BY SUBSTR("vSaleDateIso", 1, 7)
        ORDER BY ym
        """,
        params,
    )
    ws_monthly = fetch_all(
        """
        SELECT SUBSTR("vSaleDateIso", 1, 7) AS ym,
               COALESCE(SUM(CASE WHEN "iFormType"=0 THEN "fNetAmnt" ELSE 0 END), 0) AS parts_total,
               COALESCE(SUM(CASE WHEN "iFormType"=1 THEN "fNetAmnt" ELSE 0 END), 0) AS job_total
        FROM "tblSaleHead"
        WHERE "iYearID" = :yid AND "iCompID" = :cid AND COALESCE("bIsCancelled",0)=0 AND "vSaleDateIso" IS NOT NULL
        GROUP BY SUBSTR("vSaleDateIso", 1, 7)
        ORDER BY ym
        """,
        params,
    )

    months_map: dict[str, dict[str, Any]] = {}
    for row in vs_monthly:
        ym = row["ym"]
        months_map.setdefault(ym, {"ym": ym, "vehicle": 0.0, "parts": 0.0, "job": 0.0})
        months_map[ym]["vehicle"] = round(float(row["total"] or 0), 2)
    for row in ws_monthly:
        ym = row["ym"]
        months_map.setdefault(ym, {"ym": ym, "vehicle": 0.0, "parts": 0.0, "job": 0.0})
        months_map[ym]["parts"] = round(float(row["parts_total"] or 0), 2)
        months_map[ym]["job"] = round(float(row["job_total"] or 0), 2)

    monthly_trend = [months_map[k] for k in sorted(months_map.keys())]

    recent_jobs = fetch_all(
        """
        SELECT j."iJobServiceID", j."vJobServicePrefix", j."vJobNo", j."vJobDate",
               j."vRegistrationNo", j."vChassisNo", j."bIsIssued", j."bIsReady",
               j."bIsBilled", j."bIsClosed", l."vAcName" AS customer_name,
               l."vMobileNo" AS mobile, p."vProductName" AS model_name
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        LEFT JOIN "tblProductMast" p ON j."iProductID" = p."iProductID"
        WHERE j."iYearID" = :yid AND j."iCompID" = :cid
        ORDER BY j."iJobServiceID" DESC
        LIMIT 8
        """,
        params,
    )
    for r in recent_jobs:
        r["job_no_full"] = full_bill_no(r.get("vJobServicePrefix"), r.get("vJobNo"))

    recent_sales = fetch_all(
        """
        SELECT s."iSaleID", s."vSaleNoPrefix", s."vSaleNo", s."vSaleDate",
               s."iFormType", s."fNetAmnt", s."vCashPartyName", s."vMobileNo",
               l."vAcName" AS party_name
        FROM "tblSaleHead" s
        LEFT JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
        WHERE s."iYearID" = :yid AND s."iCompID" = :cid AND COALESCE(s."bIsCancelled",0)=0
        ORDER BY s."iSaleID" DESC
        LIMIT 8
        """,
        params,
    )
    for r in recent_sales:
        r["bill_no_full"] = full_bill_no(r.get("vSaleNoPrefix"), r.get("vSaleNo"))
        r["customer_display"] = r.get("party_name") or r.get("vCashPartyName") or "Cash Customer"

    recent_vsales = fetch_all(
        """
        SELECT v."iSaleID", v."vSaleNoPrefix", v."vSaleNo", v."vSaleDate",
               v."fNetAmnt", v."vCashPartyName", v."vMobileNo", l."vAcName" AS party_name
        FROM "tblVSaleHead" v
        LEFT JOIN "tblLedgerMast" l ON v."iPartyID" = l."iLedgerID"
        WHERE v."iYearID" = :yid AND v."iCompID" = :cid AND COALESCE(v."bIsCancelled",0)=0
        ORDER BY v."iSaleID" DESC
        LIMIT 6
        """,
        params,
    )
    for r in recent_vsales:
        r["bill_no_full"] = full_bill_no(r.get("vSaleNoPrefix"), r.get("vSaleNo"))
        r["customer_display"] = r.get("party_name") or r.get("vCashPartyName") or "Cash Customer"

    # Cash & Bank balances (current year + carry forward)
    cash_banks = fetch_all(
        """
        SELECT l."iLedgerID", l."vAcName", sh."vAcSubHeadName",
               COALESCE(op."open_dr",0) - COALESCE(op."open_cr",0)
               + COALESCE(tx."tx_dr",0) - COALESCE(tx."tx_cr",0) AS balance
        FROM "tblLedgerMast" l
        LEFT JOIN "tblAcSubHeadMast" sh ON l."iAcSubHeadID" = sh."iAcSubHeadID"
        LEFT JOIN (
            SELECT "iLedgerID",
                   SUM(CASE WHEN "iOpenType"=2 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_dr,
                   SUM(CASE WHEN "iOpenType"=1 THEN COALESCE("fOpenBal",0) ELSE 0 END) AS open_cr
            FROM "tblAcOpen"
            WHERE "iYearID" <= :yid AND "iCompID" = :cid
            GROUP BY "iLedgerID"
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
        WHERE l."iAcSubHeadID" IN (5, 22, 26) AND COALESCE(l."bActive", 1) = 1
        ORDER BY ABS(COALESCE(op."open_dr",0) - COALESCE(op."open_cr",0) + COALESCE(tx."tx_dr",0) - COALESCE(tx."tx_cr",0)) DESC
        LIMIT 8
        """,
        params,
    )

    return {
        "kpis": {
            "vehicle_sales_count": int(vsale["cnt"] or 0),
            "vehicle_sales_total": round(float(vsale["total"] or 0), 2),
            "parts_sales_count": int(parts_sale["cnt"] or 0),
            "parts_sales_total": round(float(parts_sale["total"] or 0), 2),
            "job_bills_count": int(job_bill["cnt"] or 0),
            "job_bills_total": round(float(job_bill["total"] or 0), 2),
            "purchases_count": int(purchases["cnt"] or 0),
            "purchases_total": round(float(purchases["total"] or 0), 2),
            "chassis_in_stock": int(chassis_stock or 0),
            "enquiries_count": int(enquiries_cnt or 0),
            "jobs": {
                "total": int(jobs_summary.get("total") or 0),
                "open": int(jobs_summary.get("open_cnt") or 0),
                "issued": int(jobs_summary.get("issued_cnt") or 0),
                "ready": int(jobs_summary.get("ready_cnt") or 0),
                "billed": int(jobs_summary.get("billed_cnt") or 0),
                "closed": int(jobs_summary.get("closed_cnt") or 0),
            },
        },
        "monthly_trend": monthly_trend,
        "recent_jobs": recent_jobs,
        "recent_sales": recent_sales,
        "recent_vsales": recent_vsales,
        "cash_banks": cash_banks,
    }


@router.get("/search")
def global_search(
    q: str = Query(..., min_length=2),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    like = f"%{q.strip()}%"
    chassis = fetch_all(
        """
        SELECT c."iChassisID", c."vChassisNo", c."vEngineNo", c."vRegistrationNo",
               c."bInOut", c."vInDate", c."vOutDate", p."vProductName", l."vAcName" AS owner_name
        FROM "tblChassis" c
        LEFT JOIN "tblProductMast" p ON c."iProductID" = p."iProductID"
        LEFT JOIN "tblLedgerMast" l ON c."iLedgerID" = l."iLedgerID"
        WHERE c."vChassisNo" LIKE :q OR c."vRegistrationNo" LIKE :q OR c."vEngineNo" LIKE :q
        ORDER BY c."iChassisID" DESC
        LIMIT 10
        """,
        {"q": like},
    )
    ledgers = fetch_all(
        """
        SELECT "iLedgerID", "vAcName", "vMobileNo", "vAcCode", "vGSTIN", "vAddress"
        FROM "tblLedgerMast"
        WHERE "vAcName" LIKE :q OR "vMobileNo" LIKE :q OR "vAcCode" LIKE :q
        ORDER BY "vAcName"
        LIMIT 10
        """,
        {"q": like},
    )
    products = fetch_all(
        """
        SELECT p."iProductID", p."vProductCode", p."vProductName", p."fMRP", p."fSaleRate",
               COALESCE(sc."fQty", 0) AS stock
        FROM "tblProductMast" p
        LEFT JOIN "tblProductStockCache" sc ON p."iProductID" = sc."iProductID"
        WHERE p."vProductCode" LIKE :q OR p."vProductName" LIKE :q OR p."vHSNCode" LIKE :q
        ORDER BY p."vProductName"
        LIMIT 10
        """,
        {"q": like},
    )
    jobs = fetch_all(
        """
        SELECT j."iJobServiceID", j."vJobServicePrefix", j."vJobNo", j."vJobDate",
               j."vRegistrationNo", j."vChassisNo", l."vAcName" AS customer_name
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        WHERE j."vJobNo" LIKE :q OR j."vChassisNo" LIKE :q OR j."vRegistrationNo" LIKE :q OR l."vAcName" LIKE :q
        ORDER BY j."iJobServiceID" DESC
        LIMIT 10
        """,
        {"q": like},
    )
    for j in jobs:
        j["job_no_full"] = full_bill_no(j.get("vJobServicePrefix"), j.get("vJobNo"))
    return {
        "chassis": chassis,
        "ledgers": ledgers,
        "products": products,
        "jobs": jobs,
    }
