from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel

from backend.auth import (
    authenticate_user,
    create_session_token,
    get_current_user,
)
from backend.config import COMPANY_ID, SESSION_COOKIE_NAME, SESSION_TTL_SECONDS
from backend.db import fetch_all, fetch_one

router = APIRouter(prefix="/api", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


@router.get("/health")
def health() -> dict[str, Any]:
    try:
        comp = fetch_one('SELECT "iCompID", "vCompName" FROM "tblCompMast" WHERE "iCompID" = :cid', {"cid": COMPANY_ID})
        sync_row = fetch_one('SELECT "vValue" FROM "tblSyncMeta" WHERE "vKey" = \'last_synced_at\'')
        return {
            "status": "ok",
            "company": comp["vCompName"] if comp else None,
            "last_synced_at": sync_row["vValue"] if sync_row else None,
        }
    except Exception as exc:
        return {"status": "degraded", "detail": str(exc)}


@router.post("/auth/login")
def login(body: LoginRequest, response: Response) -> dict[str, Any]:
    user = authenticate_user(body.username, body.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid AutoWheel username or password",
        )
    token = create_session_token({"login_id": user["login_id"], "emp_id": user["emp_id"]})
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SECONDS,
    )
    return {"user": user, "token": token}


@router.post("/auth/logout")
def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/auth/me")
def me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": user}


@router.get("/meta/bootstrap")
def bootstrap(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    company = fetch_one(
        """
        SELECT c."iCompID", c."vCompName", c."vCompAddress", c."vCompAddressWorkshop",
               c."vPhoneNo", c."vEmailID", c."vDlrCode", c."vCompJurs", c."vGSTIN",
               c."vBank1", c."vBank2", c."vPinCode", c."dtEXEUpdateDate",
               s."vStateName", ct."vCityName"
        FROM "tblCompMast" c
        LEFT JOIN "tblStateMast" s ON c."iStateID" = s."iStateID"
        LEFT JOIN "tblCityMast" ct ON c."iCityID" = ct."iCityID"
        WHERE c."iCompID" = :cid
        """,
        {"cid": COMPANY_ID},
    )
    fin_years = fetch_all(
        """
        SELECT "iFinYearID", "vStartDate", "vEndDate", "vStartDateIso", "vEndDateIso"
        FROM "tblFinYear"
        WHERE "iCompId" = :cid
        ORDER BY "iFinYearID" DESC
        """,
        {"cid": COMPANY_ID},
    )
    prefs = fetch_one(
        'SELECT "bYearWiseAc", "vInvoiceCaption", "vJobBillCaption", "vHeroHeader" FROM "tblUserPref" WHERE "iCompID" = :cid',
        {"cid": COMPANY_ID},
    )
    sync_row = fetch_one('SELECT "vValue" FROM "tblSyncMeta" WHERE "vKey" = \'last_synced_at\'')
    return {
        "user": user,
        "company": company,
        "fin_years": fin_years,
        "default_year_id": fin_years[0]["iFinYearID"] if fin_years else 8,
        "prefs": prefs or {},
        "last_synced_at": sync_row["vValue"] if sync_row else None,
    }
