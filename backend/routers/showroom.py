from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import require_form_access
from backend.config import COMPANY_ID
from backend.db import fetch_all, fetch_one, fetch_scalar
from backend.utils import full_bill_no

router = APIRouter(prefix="/api/showroom", tags=["showroom"])


@router.get("/sales")
def list_vehicle_sales(
    year_id: int | None = Query(None),
    q: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(42, 117, 186)),
) -> dict[str, Any]:
    clauses = ['v."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}

    if year_id:
        clauses.append('v."iYearID" = :yid')
        params["yid"] = year_id
    if date_from:
        clauses.append('v."vSaleDateIso" >= :df')
        params["df"] = date_from
    if date_to:
        clauses.append('v."vSaleDateIso" <= :dt')
        params["dt"] = date_to
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            '(v."vSaleNo" LIKE :q OR l."vAcName" LIKE :q OR v."vCashPartyName" LIKE :q '
            'OR v."vMobileNo" LIKE :q OR l."vMobileNo" LIKE :q '
            'OR EXISTS (SELECT 1 FROM "tblChassis" ch WHERE ch."iSaleID" = v."iSaleID" AND (ch."vChassisNo" LIKE :q OR ch."vRegistrationNo" LIKE :q)))'
        )
        params["q"] = like

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f"""
        SELECT COUNT(*)
        FROM "tblVSaleHead" v
        LEFT JOIN "tblLedgerMast" l ON v."iPartyID" = l."iLedgerID"
        WHERE {where_sql}
        """,
        params,
        default=0,
    )
    summary = fetch_one(
        f"""
        SELECT COALESCE(SUM(CASE WHEN COALESCE(v."bIsCancelled",0)=0 THEN v."fNetAmnt" ELSE 0 END), 0) AS net_total,
               COALESCE(SUM(CASE WHEN COALESCE(v."bIsCancelled",0)=0 THEN COALESCE(v."fTSGSTAmnt",0)+COALESCE(v."fTCGSTAmnt",0)+COALESCE(v."fTIGSTAmnt",0) ELSE 0 END), 0) AS tax_total
        FROM "tblVSaleHead" v
        LEFT JOIN "tblLedgerMast" l ON v."iPartyID" = l."iLedgerID"
        WHERE {where_sql}
        """,
        params,
    ) or {"net_total": 0, "tax_total": 0}

    offset = (page - 1) * page_size
    params["limit"] = page_size
    params["offset"] = offset

    rows = fetch_all(
        f"""
        SELECT v."iSaleID", v."vSaleNoPrefix", v."vSaleNo", v."vSaleDate", v."vSaleDateIso",
               v."iPartyID", l."vAcName" AS party_name, v."vCashPartyName",
               COALESCE(NULLIF(v."vMobileNo", ''), l."vMobileNo") AS mobile,
               v."fGrossAmnt", v."fDiscAmnt", v."fNetAmnt",
               v."fTSGSTAmnt", v."fTCGSTAmnt", v."fTIGSTAmnt",
               v."bFinance", fin."vAcName" AS financier_name, v."fFinanceAmnt",
               v."bIsCancelled", se."vEmpName" AS sales_exec,
               (SELECT ch."vChassisNo" FROM "tblChassis" ch WHERE ch."iSaleID" = v."iSaleID" LIMIT 1) AS chassis_no,
               (SELECT pm."vProductName" FROM "tblVSaleDetl" vd LEFT JOIN "tblProductMast" pm ON vd."iProductID" = pm."iProductID" WHERE vd."iSaleID" = v."iSaleID" LIMIT 1) AS model_name
        FROM "tblVSaleHead" v
        LEFT JOIN "tblLedgerMast" l ON v."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblLedgerMast" fin ON v."iFinancierID" = fin."iLedgerID"
        LEFT JOIN "tblEmpMast" se ON v."iSEID" = se."iEmpID"
        WHERE {where_sql}
        ORDER BY v."vSaleDateIso" DESC, v."iSaleID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["bill_no_full"] = full_bill_no(r.get("vSaleNoPrefix"), r.get("vSaleNo"))
        r["customer_display"] = r.get("party_name") or r.get("vCashPartyName") or "Cash Customer"

    return {
        "items": rows,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "summary": {
            "net_total": round(float(summary["net_total"] or 0), 2),
            "tax_total": round(float(summary["tax_total"] or 0), 2),
        },
    }


@router.get("/sales/{sale_id}")
def get_vehicle_sale_detail(
    sale_id: int,
    user: dict[str, Any] = Depends(require_form_access(42, 117, 186)),
) -> dict[str, Any]:
    head = fetch_one(
        """
        SELECT v.*, l."vAcName" AS party_name, l."vAddress" AS party_address,
               l."vMobileNo" AS party_mobile, l."vGSTIN" AS party_gstin,
               fin."vAcName" AS financier_name, se."vEmpName" AS sales_exec,
               st."vStateName", loc."vLocationName"
        FROM "tblVSaleHead" v
        LEFT JOIN "tblLedgerMast" l ON v."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblLedgerMast" fin ON v."iFinancierID" = fin."iLedgerID"
        LEFT JOIN "tblEmpMast" se ON v."iSEID" = se."iEmpID"
        LEFT JOIN "tblStateMast" st ON v."iStateID" = st."iStateID"
        LEFT JOIN "tblLocationMast" loc ON v."iLocationID" = loc."iLocationID"
        WHERE v."iSaleID" = :sid
        """,
        {"sid": sale_id},
    )
    if not head:
        raise HTTPException(status_code=404, detail="Vehicle sale invoice not found")

    head["bill_no_full"] = full_bill_no(head.get("vSaleNoPrefix"), head.get("vSaleNo"))
    items = fetch_all(
        """
        SELECT d.*, p."vProductName", p."vProductCode", p."vHSNCode", p."vModelName", p."vVariant",
               ch."vChassisNo", ch."vEngineNo", ch."vBatteryNo", ch."vKeyNo",
               ch."vRegistrationNo", col."vColourName"
        FROM "tblVSaleDetl" d
        LEFT JOIN "tblProductMast" p ON d."iProductID" = p."iProductID"
        LEFT JOIN "tblChassis" ch ON ch."iSaleID" = d."iSaleID" AND ch."iProductID" = d."iProductID"
        LEFT JOIN "tblColourMast" col ON ch."iColourID" = col."iColourID"
        WHERE d."iSaleID" = :sid
        """,
        {"sid": sale_id},
    )
    return {"head": head, "items": items}


@router.get("/chassis")
def list_chassis(
    status: str = Query("in_stock"),  # in_stock | sold | workshop | all
    q: str = Query(""),
    location_id: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(12, 113, 143, 146, 147)),
) -> dict[str, Any]:
    clauses = ['c."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}

    if status == "in_stock":
        clauses.append('c."vChassisFrom" <> \'JS\' AND COALESCE(c."bInOut", 0) = 0')
    elif status == "sold":
        clauses.append('c."vChassisFrom" <> \'JS\' AND COALESCE(c."bInOut", 0) = 1')
    elif status == "workshop":
        clauses.append('c."vChassisFrom" = \'JS\'')

    if location_id:
        clauses.append('c."iLocationID" = :lid')
        params["lid"] = location_id

    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(c."vChassisNo" LIKE :q OR c."vEngineNo" LIKE :q OR c."vRegistrationNo" LIKE :q '
            'OR p."vProductName" LIKE :q OR l."vAcName" LIKE :q)'
        )

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f"""
        SELECT COUNT(*)
        FROM "tblChassis" c
        LEFT JOIN "tblProductMast" p ON c."iProductID" = p."iProductID"
        LEFT JOIN "tblLedgerMast" l ON c."iLedgerID" = l."iLedgerID"
        WHERE {where_sql}
        """,
        params,
        default=0,
    )
    offset = (page - 1) * page_size
    params["limit"] = page_size
    params["offset"] = offset
    rows = fetch_all(
        f"""
        SELECT c."iChassisID", c."vChassisFrom", c."vInDate", c."vOutDate",
               c."vChassisNo", c."vEngineNo", c."vRegistrationNo", c."vBatteryNo",
               c."vKeyNo", c."vMFGYear", c."bInOut", c."bIsBilled", c."iSaleID",
               c."fProductRate", c."fProductRateOut", c."vChassisStatus",
               p."vProductName", p."vProductCode", col."vColourName",
               loc."vLocationName", l."vAcName" AS party_name, l."vMobileNo" AS party_mobile
        FROM "tblChassis" c
        LEFT JOIN "tblProductMast" p ON c."iProductID" = p."iProductID"
        LEFT JOIN "tblColourMast" col ON c."iColourID" = col."iColourID"
        LEFT JOIN "tblLocationMast" loc ON c."iLocationID" = loc."iLocationID"
        LEFT JOIN "tblLedgerMast" l ON c."iLedgerID" = l."iLedgerID"
        WHERE {where_sql}
        ORDER BY c."iChassisID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/enquiries")
def list_enquiries(
    year_id: int | None = Query(None),
    q: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(49, 50, 136, 137)),
) -> dict[str, Any]:
    clauses = ['e."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}
    if year_id:
        clauses.append('e."iYearID" = :yid')
        params["yid"] = year_id
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append('(e."vEnquiryNo" LIKE :q OR e."vPartyName" LIKE :q OR e."vMobileNo" LIKE :q)')
    where_sql = " AND ".join(clauses)
    total = fetch_scalar(f'SELECT COUNT(*) FROM "tblEnquiry" e WHERE {where_sql}', params, default=0)
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = fetch_all(
        f"""
        SELECT e."iEnquiryID", e."vEnquiryNo", e."vEnquiryDate", e."vPartyName",
               e."vMobileNo", e."vAddress", e."vFeedback", e."vFollowupDate",
               e."iEnquiryStatus", emp."vEmpName" AS sales_exec
        FROM "tblEnquiry" e
        LEFT JOIN "tblEmpMast" emp ON e."iEmpID" = emp."iEmpID"
        WHERE {where_sql}
        ORDER BY e."iEnquiryID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/quotations")
def list_quotations(
    year_id: int | None = Query(None),
    q: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(40)),
) -> dict[str, Any]:
    clauses = ['qt."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}
    if year_id:
        clauses.append('qt."iYearID" = :yid')
        params["yid"] = year_id
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append('(qt."vQuotationNo" LIKE :q OR qt."vPartyName" LIKE :q OR qt."vMobileNo" LIKE :q OR p."vProductName" LIKE :q)')
    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f'SELECT COUNT(*) FROM "tblQuotation" qt LEFT JOIN "tblProductMast" p ON qt."iProductID"=p."iProductID" WHERE {where_sql}',
        params,
        default=0,
    )
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = fetch_all(
        f"""
        SELECT qt."iQuotationID", qt."vQuotationNoPrefix", qt."vQuotationNo", qt."vQuotationDate",
               qt."vPartyName", qt."vMobileNo", p."vProductName", col."vColourName",
               qt."fQuotationtxt2" AS ex_showroom, qt."fQuotationtxt3" AS insurance,
               qt."fQuotationtxt5" AS registration, qt."fDiscountAmnt", qt."fNetAmnt",
               emp."vEmpName" AS sales_exec
        FROM "tblQuotation" qt
        LEFT JOIN "tblProductMast" p ON qt."iProductID" = p."iProductID"
        LEFT JOIN "tblColourMast" col ON qt."iColourID" = col."iColourID"
        LEFT JOIN "tblEmpMast" emp ON qt."iSEID" = emp."iEmpID"
        WHERE {where_sql}
        ORDER BY qt."iQuotationID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["quotation_no_full"] = full_bill_no(r.get("vQuotationNoPrefix"), r.get("vQuotationNo"))
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}
