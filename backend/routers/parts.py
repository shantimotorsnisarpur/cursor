from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import require_form_access
from backend.config import COMPANY_ID
from backend.db import fetch_all, fetch_one, fetch_scalar
from backend.utils import full_bill_no

router = APIRouter(prefix="/api/parts", tags=["parts"])


@router.get("/categories")
def list_categories(user: dict[str, Any] = Depends(require_form_access(2, 108, 148))) -> dict[str, Any]:
    cats = fetch_all('SELECT "iCategoryID", "vCategoryName" FROM "tblCategoryMast" WHERE COALESCE("bActive",1)=1 ORDER BY "iCategoryID"')
    return {"categories": cats}


@router.get("/products")
def list_products(
    q: str = Query(""),
    category_id: int | None = Query(None),
    stock_filter: str = Query("all"),  # all | in_stock | zero_or_low
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(2, 108, 109, 110, 148, 169)),
) -> dict[str, Any]:
    clauses = ['p."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}

    if category_id:
        clauses.append('p."iCategoryID" = :cat_id')
        params["cat_id"] = category_id
    if stock_filter == "in_stock":
        clauses.append('COALESCE(sc."fQty", 0) > 0')
    elif stock_filter == "zero_or_low":
        clauses.append('COALESCE(sc."fQty", 0) <= COALESCE(p."iReOrdLevel", 0)')

    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(p."vProductCode" LIKE :q OR p."vProductName" LIKE :q OR p."vHSNCode" LIKE :q OR p."vRackNo" LIKE :q)'
        )

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f"""
        SELECT COUNT(*)
        FROM "tblProductMast" p
        LEFT JOIN "tblProductStockCache" sc ON p."iProductID" = sc."iProductID"
        WHERE {where_sql}
        """,
        params,
        default=0,
    )
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size

    rows = fetch_all(
        f"""
        SELECT p."iProductID", p."vProductCode", p."vProductName", p."vHSNCode", p."vRackNo",
               p."fMRP", p."fSaleRate", p."fPurRate", p."fSGST", p."fCGST", p."fIGST",
               p."iReOrdLevel", p."bService", c."vCategoryName", b."vBrandName", u."vUOMCode",
               COALESCE(sc."fQty", 0) AS current_stock
        FROM "tblProductMast" p
        LEFT JOIN "tblProductStockCache" sc ON p."iProductID" = sc."iProductID"
        LEFT JOIN "tblCategoryMast" c ON p."iCategoryID" = c."iCategoryID"
        LEFT JOIN "tblBrandMast" b ON p."iBrandID" = b."iBrandID"
        LEFT JOIN "tblUOMMast" u ON p."iUOMID" = u."iUOMID"
        WHERE {where_sql}
        ORDER BY COALESCE(sc."fQty", 0) DESC, p."vProductName" ASC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/sales")
def list_parts_sales(
    year_id: int | None = Query(None),
    form_type: int | None = Query(None),  # 0=Parts Counter Sale, 1=Job Bill, None=All
    q: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(38, 39, 115, 116)),
) -> dict[str, Any]:
    clauses = ['s."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}

    if year_id:
        clauses.append('s."iYearID" = :yid')
        params["yid"] = year_id
    if form_type is not None:
        clauses.append('s."iFormType" = :ft')
        params["ft"] = form_type
    if date_from:
        clauses.append('s."vSaleDateIso" >= :df')
        params["df"] = date_from
    if date_to:
        clauses.append('s."vSaleDateIso" <= :dt')
        params["dt"] = date_to
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append(
            '(s."vSaleNo" LIKE :q OR l."vAcName" LIKE :q OR s."vCashPartyName" LIKE :q '
            'OR s."vMobileNo" LIKE :q OR s."vChassisNo" LIKE :q OR s."vRegnNo" LIKE :q)'
        )

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f'SELECT COUNT(*) FROM "tblSaleHead" s LEFT JOIN "tblLedgerMast" l ON s."iPartyID"=l."iLedgerID" WHERE {where_sql}',
        params,
        default=0,
    )
    summary = fetch_one(
        f"""
        SELECT COALESCE(SUM(CASE WHEN COALESCE(s."bIsCancelled",0)=0 THEN s."fNetAmnt" ELSE 0 END), 0) AS net_total,
               COALESCE(SUM(CASE WHEN COALESCE(s."bIsCancelled",0)=0 THEN COALESCE(s."fTSGSTAmnt",0)+COALESCE(s."fTCGSTAmnt",0)+COALESCE(s."fTIGSTAmnt",0) ELSE 0 END), 0) AS tax_total
        FROM "tblSaleHead" s
        LEFT JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
        WHERE {where_sql}
        """,
        params,
    ) or {"net_total": 0, "tax_total": 0}

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size

    rows = fetch_all(
        f"""
        SELECT s."iSaleID", s."vSaleNoPrefix", s."vSaleNo", s."vSaleDate", s."iFormType",
               s."iJobServiceID", l."vAcName" AS party_name, s."vCashPartyName",
               COALESCE(NULLIF(s."vMobileNo", ''), l."vMobileNo") AS mobile,
               s."vChassisNo", s."vRegnNo", s."fGrossAmnt", s."fDiscAmnt",
               s."fTSGSTAmnt", s."fTCGSTAmnt", s."fTIGSTAmnt", s."fNetAmnt",
               s."bIsCancelled", mech."vEmpName" AS mechanic_name
        FROM "tblSaleHead" s
        LEFT JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblEmpMast" mech ON s."iMechanicID" = mech."iEmpID"
        WHERE {where_sql}
        ORDER BY s."vSaleDateIso" DESC, s."iSaleID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    for r in rows:
        r["bill_no_full"] = full_bill_no(r.get("vSaleNoPrefix"), r.get("vSaleNo"))
        r["customer_display"] = r.get("party_name") or r.get("vCashPartyName") or "Cash Customer"
        r["bill_kind"] = "Job Bill" if r.get("iFormType") == 1 else "Parts Invoice"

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
def get_parts_sale_detail(
    sale_id: int,
    user: dict[str, Any] = Depends(require_form_access(38, 39, 115, 116)),
) -> dict[str, Any]:
    head = fetch_one(
        """
        SELECT s.*, l."vAcName" AS party_name, l."vAddress" AS party_address,
               l."vMobileNo" AS party_mobile, l."vGSTIN" AS party_gstin,
               mech."vEmpName" AS mechanic_name, st."vStateName", loc."vLocationName"
        FROM "tblSaleHead" s
        LEFT JOIN "tblLedgerMast" l ON s."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblEmpMast" mech ON s."iMechanicID" = mech."iEmpID"
        LEFT JOIN "tblStateMast" st ON s."iStateID" = st."iStateID"
        LEFT JOIN "tblLocationMast" loc ON s."iLocationID" = loc."iLocationID"
        WHERE s."iSaleID" = :sid
        """,
        {"sid": sale_id},
    )
    if not head:
        raise HTTPException(status_code=404, detail="Sale invoice not found")
    head["bill_no_full"] = full_bill_no(head.get("vSaleNoPrefix"), head.get("vSaleNo"))
    items = fetch_all(
        """
        SELECT sd.*, p."vProductName", p."vProductCode", p."vHSNCode", c."vCategoryName"
        FROM "tblSaleDetl" sd
        LEFT JOIN "tblProductMast" p ON sd."iProductID" = p."iProductID"
        LEFT JOIN "tblCategoryMast" c ON p."iCategoryID" = c."iCategoryID"
        WHERE sd."iSaleID" = :sid
        """,
        {"sid": sale_id},
    )
    return {"head": head, "items": items}


@router.get("/purchases")
def list_purchases(
    year_id: int | None = Query(None),
    q: str = Query(""),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_form_access(45, 46, 118, 119)),
) -> dict[str, Any]:
    clauses = ['p."iCompID" = :cid']
    params: dict[str, Any] = {"cid": COMPANY_ID}
    if year_id:
        clauses.append('p."iYearID" = :yid')
        params["yid"] = year_id
    if q.strip():
        params["q"] = f"%{q.strip()}%"
        clauses.append('(p."vPurNo" LIKE :q OR p."vPurNoAuto" LIKE :q OR l."vAcName" LIKE :q OR p."vRefNo" LIKE :q)')
    where_sql = " AND ".join(clauses)
    total = fetch_scalar(
        f'SELECT COUNT(*) FROM "tblPurHead" p LEFT JOIN "tblLedgerMast" l ON p."iPartyID"=l."iLedgerID" WHERE {where_sql}',
        params,
        default=0,
    )
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = fetch_all(
        f"""
        SELECT p."iPurID", p."vPurNo", p."vPurNoAuto", p."vPurDate", p."iPurType",
               p."vRefNo", l."vAcName" AS supplier_name, l."vGSTIN" AS supplier_gstin,
               p."fGrossAmnt", p."fTSGSTAmnt", p."fTCGSTAmnt", p."fTIGSTAmnt", p."fNetAmnt",
               loc."vLocationName"
        FROM "tblPurHead" p
        LEFT JOIN "tblLedgerMast" l ON p."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblLocationMast" loc ON p."iLocationID" = loc."iLocationID"
        WHERE {where_sql}
        ORDER BY p."vPurDateIso" DESC, p."iPurID" DESC
        LIMIT :limit OFFSET :offset
        """,
        params,
    )
    return {"items": rows, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/purchases/{pur_id}")
def get_purchase_detail(
    pur_id: int,
    user: dict[str, Any] = Depends(require_form_access(45, 46, 118, 119)),
) -> dict[str, Any]:
    head = fetch_one(
        """
        SELECT p.*, l."vAcName" AS supplier_name, l."vAddress" AS supplier_address,
               l."vMobileNo" AS supplier_mobile, l."vGSTIN" AS supplier_gstin,
               loc."vLocationName"
        FROM "tblPurHead" p
        LEFT JOIN "tblLedgerMast" l ON p."iPartyID" = l."iLedgerID"
        LEFT JOIN "tblLocationMast" loc ON p."iLocationID" = loc."iLocationID"
        WHERE p."iPurID" = :pid
        """,
        {"pid": pur_id},
    )
    if not head:
        raise HTTPException(status_code=404, detail="Purchase bill not found")
    items = fetch_all(
        """
        SELECT pd.*, pm."vProductName", pm."vProductCode", pm."vHSNCode"
        FROM "tblPurDetl" pd
        LEFT JOIN "tblProductMast" pm ON pd."iProductID" = pm."iProductID"
        WHERE pd."iPurID" = :pid
        """,
        {"pid": pur_id},
    )
    return {"head": head, "items": items}
