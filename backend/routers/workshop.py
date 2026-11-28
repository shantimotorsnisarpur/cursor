from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import require_form_access
from backend.config import COMPANY_ID
from backend.db import fetch_all, fetch_one, fetch_scalar
from backend.utils import full_bill_no

router = APIRouter(prefix="/api/workshop", tags=["workshop"])


def _job_status_label(row: dict[str, Any]) -> str:
    if row.get("bIsClosed"):
        return "Closed"
    if row.get("bIsBilled"):
        return "Billed"
    if row.get("bIsReady"):
        return "Ready"
    if row.get("bIsIssued"):
        return "Issued"
    return "Open"


@router.get("/jobs")
def list_jobs(
    year_id: int | None = Query(None),
    status: str = Query("all"),  # all | open | issued | ready | billed | closed
    q: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(36, 133, 158)),
) -> dict[str, Any]:
    clauses = ['j."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}

    if year_id:
        clauses.append('j."iYearID" = :yid')
        params["yid"] = year_id
    if date_from:
        clauses.append('j."vJobDateIso" >= :df')
        params["df"] = date_from
    if date_to:
        clauses.append('j."vJobDateIso" <= :dt')
        params["dt"] = date_to

    if status == "open":
        clauses.append('COALESCE(j."bIsIssued",0)=0 AND COALESCE(j."bIsReady",0)=0 AND COALESCE(j."bIsBilled",0)=0 AND COALESCE(j."bIsClosed",0)=0')
    elif status == "issued":
        clauses.append('COALESCE(j."bIsIssued",0)=1 AND COALESCE(j."bIsReady",0)=0 AND COALESCE(j."bIsBilled",0)=0 AND COALESCE(j."bIsClosed",0)=0')
    elif status == "ready":
        clauses.append('COALESCE(j."bIsReady",0)=1 AND COALESCE(j."bIsBilled",0)=0 AND COALESCE(j."bIsClosed",0)=0')
    elif status == "billed":
        clauses.append('COALESCE(j."bIsBilled",0)=1 AND COALESCE(j."bIsClosed",0)=0')
    elif status == "closed":
        clauses.append('COALESCE(j."bIsClosed",0)=1')

    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(j."vJobNo" LIKE :q OR j."vChassisNo" LIKE :q OR j."vRegistrationNo" LIKE :q '
            'OR l."vAcName" LIKE :q OR l."vMobileNo" LIKE :q OR p."vProductName" LIKE :q)'
        )

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f"""
        SELECT COUNT(*)
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        LEFT JOIN "tblProductMast" p ON j."iProductID" = p."iProductID"
        WHERE {where_sql}
        """,
        params,
        default=0,
    )
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size

    rows = fetch_all(
        f"""
        SELECT j."iJobServiceID", j."vJobServicePrefix", j."vJobNo", j."vJobDate", j."vJobTime", j."vJobAMPM",
               j."vRegistrationNo", j."vChassisNo", j."iKMs", j."bIsOilChange", j."bIsCoupon", j."vCouponNo",
               j."bIsIssued", j."bIsReady", j."bIsBilled", j."bIsClosed", j."fEstimatedAmnt",
               l."vAcName" AS customer_name, l."vMobileNo" AS mobile,
               p."vProductName" AS model_name,
               sh."vServiceHeadName", st."vServiceTypeName",
               mech."vEmpName" AS mechanic_name, sup."vEmpName" AS supervisor_name,
               bill."iSaleID" AS bill_id, bill."vSaleNoPrefix" AS bill_prefix, bill."vSaleNo" AS bill_no,
               bill."fNetAmnt" AS bill_amount
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        LEFT JOIN "tblProductMast" p ON j."iProductID" = p."iProductID"
        LEFT JOIN "tblServiceHead" sh ON j."iServiceHeadID" = sh."iServiceHeadID"
        LEFT JOIN "tblServiceType" st ON j."iServiceTypeID" = st."iServiceTypeID"
        LEFT JOIN "tblEmpMast" mech ON j."iMechanicID" = mech."iEmpID"
        LEFT JOIN "tblEmpMast" sup ON j."iSupervisorID" = sup."iEmpID"
        LEFT JOIN "tblSaleHead" bill ON j."iJobServiceID" = bill."iJobServiceID" AND COALESCE(bill."bIsCancelled",0)=0
        WHERE {where_sql}
        ORDER BY j."vJobDateIso" DESC, j."iJobServiceID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["job_no_full"] = full_bill_no(r.get("vJobServicePrefix"), r.get("vJobNo"))
        r["bill_no_full"] = full_bill_no(r.get("bill_prefix"), r.get("bill_no")) if r.get("bill_id") else ""
        r["status"] = _job_status_label(r)

    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/jobs/{job_id}")
def get_job_detail(
    job_id: int,
    user: dict[str, Any] = Depends(require_form_access(36, 133, 158)),
) -> dict[str, Any]:
    job = fetch_one(
        """
        SELECT j.*, l."vAcName" AS customer_name, l."vMobileNo" AS customer_mobile,
               l."vAddress" AS customer_address, p."vProductName" AS model_name,
               sh."vServiceHeadName", st."vServiceTypeName",
               fc."vFuelConditionName", mech."vEmpName" AS mechanic_name,
               sup."vEmpName" AS supervisor_name
        FROM "tblJobService" j
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        LEFT JOIN "tblProductMast" p ON j."iProductID" = p."iProductID"
        LEFT JOIN "tblServiceHead" sh ON j."iServiceHeadID" = sh."iServiceHeadID"
        LEFT JOIN "tblServiceType" st ON j."iServiceTypeID" = st."iServiceTypeID"
        LEFT JOIN "tblFuelConditionMast" fc ON j."iFuelConditionID" = fc."iFuelConditionID"
        LEFT JOIN "tblEmpMast" mech ON j."iMechanicID" = mech."iEmpID"
        LEFT JOIN "tblEmpMast" sup ON j."iSupervisorID" = sup."iEmpID"
        WHERE j."iJobServiceID" = :jid
        """,
        {"jid": job_id},
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job card not found")

    job["job_no_full"] = full_bill_no(job.get("vJobServicePrefix"), job.get("vJobNo"))
    job["status"] = _job_status_label(job)

    complaints = fetch_all(
        """
        SELECT c."vComplainName", c."vComplainCode"
        FROM "tblJobComplainRelation" r
        INNER JOIN "tblComplainMast" c ON r."iComplainID" = c."iComplainID"
        WHERE r."iJobServiceID" = :jid
        """,
        {"jid": job_id},
    )
    labour = fetch_all(
        """
        SELECT lr.*, p."vProductName", p."vProductCode", p."vHSNCode"
        FROM "tblJobServiceLabourRelation" lr
        LEFT JOIN "tblProductMast" p ON lr."iProductID" = p."iProductID"
        WHERE lr."iJobServiceID" = :jid
        """,
        {"jid": job_id},
    )
    issues = fetch_all(
        """
        SELECT id.*, ih."vIssueNo", ih."vIssueDate", p."vProductName", p."vProductCode"
        FROM "tblIssueHead" ih
        INNER JOIN "tblIssueDetl" id ON ih."iIssueID" = id."iIssueID"
        LEFT JOIN "tblProductMast" p ON id."iProductID" = p."iProductID"
        WHERE ih."iJobServiceID" = :jid
        """,
        {"jid": job_id},
    )
    bill = fetch_one(
        'SELECT * FROM "tblSaleHead" WHERE "iJobServiceID" = :jid AND COALESCE("bIsCancelled",0)=0 LIMIT 1',
        {"jid": job_id},
    )
    bill_items: list[dict[str, Any]] = []
    if bill:
        bill["bill_no_full"] = full_bill_no(bill.get("vSaleNoPrefix"), bill.get("vSaleNo"))
        bill_items = fetch_all(
            """
            SELECT sd.*, p."vProductName", p."vProductCode", p."vHSNCode", c."vCategoryName"
            FROM "tblSaleDetl" sd
            LEFT JOIN "tblProductMast" p ON sd."iProductID" = p."iProductID"
            LEFT JOIN "tblCategoryMast" c ON p."iCategoryID" = c."iCategoryID"
            WHERE sd."iSaleID" = :sid
            """,
            {"sid": bill["iSaleID"]},
        )

    return {
        "job": job,
        "complaints": complaints,
        "labour": labour,
        "issues": issues,
        "bill": bill,
        "bill_items": bill_items,
    }


@router.get("/estimates")
def list_estimates(
    year_id: int | None = Query(None),
    q: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(35)),
) -> dict[str, Any]:
    clauses = ['e."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}
    if year_id:
        clauses.append('e."iYearID" = :yid')
        params["yid"] = year_id
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append('(e."vEstmNo" LIKE :q OR e."vPartyName" LIKE :q OR e."vMobileNo" LIKE :q OR e."vChassisNo" LIKE :q OR e."vRegistrationNo" LIKE :q)')
    where_sql = " AND ".join(clauses)
    total = fetch_scalar(f'SELECT COUNT(*) FROM "tblEstmHead" e WHERE {where_sql}', params, default=0)
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = fetch_all(
        f"""
        SELECT e."iEstmID", e."vEstmNoPrefix", e."vEstmNo", e."vEstmDate",
               e."vPartyName", e."vMobileNo", e."vRegistrationNo", e."vChassisNo",
               e."fGrossAmnt", e."fDiscAmnt", e."fNetAmnt", p."vProductName" AS model_name
        FROM "tblEstmHead" e
        LEFT JOIN "tblProductMast" p ON e."iProductID" = p."iProductID"
        WHERE {where_sql}
        ORDER BY e."iEstmID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["estm_no_full"] = full_bill_no(r.get("vEstmNoPrefix"), r.get("vEstmNo"))
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/history")
def vehicle_service_history(
    q: str = Query(..., min_length=2),
    user: dict[str, Any] = Depends(require_form_access(112, 36, 133)),
) -> dict[str, Any]:
    like = f"%{q.strip()}%"
    chassis_info = fetch_all(
        """
        SELECT c."iChassisID", c."vChassisNo", c."vEngineNo", c."vRegistrationNo",
               c."vInDate", c."vOutDate", c."bInOut", p."vProductName", col."vColourName",
               l."vAcName" AS owner_name, l."vMobileNo" AS owner_mobile, l."vAddress" AS owner_address
        FROM "tblChassis" c
        LEFT JOIN "tblProductMast" p ON c."iProductID" = p."iProductID"
        LEFT JOIN "tblColourMast" col ON c."iColourID" = col."iColourID"
        LEFT JOIN "tblLedgerMast" l ON c."iLedgerID" = l."iLedgerID"
        WHERE c."vChassisNo" LIKE :q OR c."vRegistrationNo" LIKE :q OR c."vEngineNo" LIKE :q
        ORDER BY c."iChassisID" DESC
        LIMIT 10
        """,
        {"q": like},
    )
    jobs = fetch_all(
        """
        SELECT j."iJobServiceID", j."vJobServicePrefix", j."vJobNo", j."vJobDate",
               j."vRegistrationNo", j."vChassisNo", j."iKMs", j."bIsOilChange",
               j."bIsBilled", j."bIsClosed", j."vCustomerRequest",
               st."vServiceTypeName", mech."vEmpName" AS mechanic_name,
               l."vAcName" AS customer_name,
               bill."iSaleID" AS bill_id, bill."vSaleNoPrefix" AS bill_prefix, bill."vSaleNo" AS bill_no, bill."fNetAmnt" AS bill_amount
        FROM "tblJobService" j
        LEFT JOIN "tblServiceType" st ON j."iServiceTypeID" = st."iServiceTypeID"
        LEFT JOIN "tblEmpMast" mech ON j."iMechanicID" = mech."iEmpID"
        LEFT JOIN "tblLedgerMast" l ON j."iLedgerID" = l."iLedgerID"
        LEFT JOIN "tblSaleHead" bill ON j."iJobServiceID" = bill."iJobServiceID" AND COALESCE(bill."bIsCancelled",0)=0
        WHERE j."vChassisNo" LIKE :q OR j."vRegistrationNo" LIKE :q
        ORDER BY j."vJobDateIso" DESC, j."iJobServiceID" DESC
        LIMIT 100
        """,
        {"q": like},
    )
    for r in jobs:
        r["job_no_full"] = full_bill_no(r.get("vJobServicePrefix"), r.get("vJobNo"))
        r["bill_no_full"] = full_bill_no(r.get("bill_prefix"), r.get("bill_no")) if r.get("bill_id") else ""
        r["status"] = _job_status_label(r)

    return {"vehicles": chassis_info, "jobs": jobs}
