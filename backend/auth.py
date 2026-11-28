from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from backend.config import COMPANY_ID, SECRET_KEY, SESSION_COOKIE_NAME, SESSION_TTL_SECONDS
from backend.db import fetch_all, fetch_one


def hash_password(password: str, iterations: int = 120_000) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$", 3)
        if len(parts) != 4:
            return False
        _, iter_str, salt, expected_hex = parts
        try:
            iterations = int(iter_str)
        except ValueError:
            return False
        computed = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return hmac.compare_digest(computed, expected_hex)
    return hmac.compare_digest(password, stored_hash)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    padding = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(val + padding)


def create_session_token(payload: dict[str, Any]) -> str:
    data = dict(payload)
    data["exp"] = int(time.time()) + SESSION_TTL_SECONDS
    body = _b64url_encode(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(SECRET_KEY.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def decode_session_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    body, sig_b64 = token.split(".", 1)
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception:
        return None
    if not hmac.compare_digest(expected_sig, provided_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def load_user_rights(emp_id: int) -> dict[str, Any]:
    """Mirror uspUserRights @Action='MenuVisibility':
    If tblUserRights has no rows for iEmpID (e.g. Admin), user gets full access.
    """
    rows = fetch_all(
        """
        SELECT ur.iFormID, ur.bView, ur.bAdd, ur.bEdit, ur.bDelete, ur.bPrint,
               fm.vFormName, fm.iFormType, fm.iUsedIn, fm.bActive
        FROM tblUserRights ur
        LEFT JOIN tblFormMast fm ON ur.iFormID = fm.iFormID
        WHERE ur.iEmpID = :emp_id
        """,
        {"emp_id": emp_id},
    )
    if not rows:
        return {"is_full_access": True, "forms": {}}

    forms_map: dict[int, dict[str, Any]] = {}
    for row in rows:
        fid = int(row["iFormID"])
        forms_map[fid] = {
            "form_id": fid,
            "name": row.get("vFormName") or "",
            "view": bool(row.get("bView")),
            "add": bool(row.get("bAdd")),
            "edit": bool(row.get("bEdit")),
            "delete": bool(row.get("bDelete")),
            "print": bool(row.get("bPrint")),
            "active": bool(row.get("bActive", 1)),
        }
    return {"is_full_access": False, "forms": forms_map}


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """Authenticate against synced tblLogin rows (supports duplicate usernames by matching password)."""
    candidates = fetch_all(
        """
        SELECT l.iLoginID, l.iEmpID, l.vUserName, l.vPasswordHash, l.bActive, l.iCompID,
               e.vEmpName, d.vDesignationName
        FROM tblLogin l
        LEFT JOIN tblEmpMast e ON l.iEmpID = e.iEmpID
        LEFT JOIN tblDesignationMast d ON e.iDesignationID = d.iDesignationID
        WHERE LOWER(l.vUserName) = LOWER(:username)
          AND l.bActive = 1
          AND l.iCompID = :comp_id
        ORDER BY l.iLoginID ASC
        """,
        {"username": username.strip(), "comp_id": COMPANY_ID},
    )
    for row in candidates:
        if verify_password(password, row.get("vPasswordHash")):
            emp_id = int(row["iEmpID"] or 0)
            rights = load_user_rights(emp_id)
            return {
                "login_id": int(row["iLoginID"]),
                "emp_id": emp_id,
                "username": row["vUserName"],
                "emp_name": row.get("vEmpName") or row["vUserName"],
                "designation": row.get("vDesignationName") or ("Administrator" if rights["is_full_access"] else "Staff"),
                "comp_id": int(row["iCompID"] or COMPANY_ID),
                "is_full_access": rights["is_full_access"],
                "rights": rights["forms"],
            }
    return None


def get_current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    payload = decode_session_token(token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid")

    user_row = fetch_one(
        """
        SELECT l.iLoginID, l.iEmpID, l.vUserName, l.bActive, l.iCompID,
               e.vEmpName, d.vDesignationName
        FROM tblLogin l
        LEFT JOIN tblEmpMast e ON l.iEmpID = e.iEmpID
        LEFT JOIN tblDesignationMast d ON e.iDesignationID = d.iDesignationID
        WHERE l.iLoginID = :login_id AND l.bActive = 1
        """,
        {"login_id": int(payload.get("login_id", 0))},
    )
    if not user_row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or missing")

    emp_id = int(user_row["iEmpID"] or 0)
    rights = load_user_rights(emp_id)
    return {
        "login_id": int(user_row["iLoginID"]),
        "emp_id": emp_id,
        "username": user_row["vUserName"],
        "emp_name": user_row.get("vEmpName") or user_row["vUserName"],
        "designation": user_row.get("vDesignationName") or ("Administrator" if rights["is_full_access"] else "Staff"),
        "comp_id": int(user_row["iCompID"] or COMPANY_ID),
        "is_full_access": rights["is_full_access"],
        "rights": rights["forms"],
    }


def require_form_access(*form_ids: int):
    """Allow if user has full access OR has bView=1 for any of the specified AutoWheel iFormIDs."""
    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user.get("is_full_access") or not form_ids:
            return user
        rights: dict[int, dict[str, Any]] = user.get("rights", {})
        if any(rights.get(fid, {}).get("view", False) for fid in form_ids):
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have view permission for this AutoWheel module",
        )
    return _checker
