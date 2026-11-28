"""Sync data from local AutoWheel SQL Server (DESKTOP-PB9ND0A / AUTOWHEEL)
into the cloud-ready SQLite or PostgreSQL database.

Usage:
    python sync_from_sqlserver.py
    python sync_from_sqlserver.py --target postgresql://user:pass@host:5432/autowheel
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pyodbc
from sqlalchemy import MetaData, Table, Column, Integer, BigInteger, Float, String, Text, text
from sqlalchemy.engine import Engine

from backend.config import DATABASE_URL, TURSO_AUTH_TOKEN, TURSO_DATABASE_URL
from backend.db import TursoClient, create_db_engine
from backend.utils import parse_aw_date_iso


# Tables and columns synced from AUTOWHEEL -> Cloud DB.
# Format: table_name -> (columns, date_columns_to_iso, index_specs)
TABLE_SPECS: dict[str, tuple[list[str], list[str], list[list[str]]]] = {
    "tblCompMast": (
        [
            "iCompID", "vCompName", "vCompAddress", "vCompAddressWorkshop", "vPhoneNo",
            "vEmailID", "iCityID", "iStateID", "vTinNo", "vDlrCode", "vCompJurs",
            "vLogoImgName", "vBank1", "vBank2", "vGSTIN", "vCINNo", "vPinCode",
            "dtEXEUpdateDate", "vDealerName", "vDealerGSTIN", "bActive",
        ],
        [],
        [["iCompID"]],
    ),
    "tblFinYear": (
        ["iFinYearID", "vStartDate", "vEndDate", "iCompId", "bYrHndl"],
        ["vStartDate", "vEndDate"],
        [["iFinYearID"]],
    ),
    "tblUserPref": (
        [
            "iUserPrefID", "iCompID", "bYearWiseAc", "iDftCashAc", "vInvoiceCaption",
            "vJobBillCaption", "vJobServiceCaption", "vVInvoiceCaption", "vHeroHeader",
            "vSaleNoPrefix", "vVSaleNoPrefix", "vJobServicePrefix", "vSaleDeclaration",
            "vJobBillDeclaration", "vVSaleDeclaration",
        ],
        [],
        [["iUserPrefID"]],
    ),
    "tblFormMast": (
        ["iFormID", "vFormName", "iFormType", "iUsedIn", "bActive"],
        [],
        [["iFormID"]],
    ),
    "tblEmpMast": (
        [
            "iEmpID", "vEmpName", "vMobileNo", "vEmailID", "vAddress", "iDesignationID",
            "iEmpType", "bActive", "iCompID", "dtDOJ", "dtDOR",
        ],
        [],
        [["iEmpID"]],
    ),
    "tblDesignationMast": (
        ["iDesignationID", "vDesignationName", "vDesignationCode", "bActive", "iCompID"],
        [],
        [["iDesignationID"]],
    ),
    "tblUserRights": (
        ["iFormID", "iEmpID", "bView", "bAdd", "bEdit", "bDelete", "bPrint", "iCompID"],
        [],
        [["iEmpID"], ["iFormID"]],
    ),
    "tblCategoryMast": (
        ["iCategoryID", "vCategoryName", "vCategoryCode", "bActive", "iCompID"],
        [],
        [["iCategoryID"]],
    ),
    "tblBrandMast": (
        ["iBrandID", "vBrandName", "vBrandCode", "bActive", "iCompID"],
        [],
        [["iBrandID"]],
    ),
    "tblColourMast": (
        ["iColourID", "vColourName", "vColourCode", "bActive", "iCompID"],
        [],
        [["iColourID"]],
    ),
    "tblUOMMast": (
        ["iUOMID", "vUOMName", "vUOMCode", "bActive", "iCompID"],
        [],
        [["iUOMID"]],
    ),
    "tblLocationMast": (
        ["iLocationID", "vLocationName", "vLocationCode", "vAddress", "bActive", "iCompID"],
        [],
        [["iLocationID"]],
    ),
    "tblCityMast": (
        ["iCityID", "iStateID", "vCityName", "vCityCode", "bActive", "iCompID"],
        [],
        [["iCityID"]],
    ),
    "tblStateMast": (
        ["iStateID", "vStateName", "vStateCode", "bActive", "iCompID"],
        [],
        [["iStateID"]],
    ),
    "tblDealerMast": (
        ["iDealerID", "vDealerName", "vDealerCode", "bActive", "iCompID"],
        [],
        [["iDealerID"]],
    ),
    "tblServiceHead": (
        ["iServiceHeadID", "vServiceHeadName", "vServiceHeadCode", "bActive", "iCompID"],
        [],
        [["iServiceHeadID"]],
    ),
    "tblServiceType": (
        ["iServiceTypeID", "iServiceHeadID", "vServiceTypeName", "vServiceTypeCode", "bActive", "iCompID"],
        [],
        [["iServiceTypeID"]],
    ),
    "tblComplainMast": (
        ["iComplainID", "vComplainName", "vComplainCode", "bActive", "iCompID"],
        [],
        [["iComplainID"]],
    ),
    "tblFuelConditionMast": (
        ["iFuelConditionID", "vFuelConditionName", "bActive", "iCompID"],
        [],
        [["iFuelConditionID"]],
    ),
    "tblInsuCompMast": (
        ["iInsuCompID", "vInsuCompName", "bActive", "iCompID"],
        [],
        [["iInsuCompID"]],
    ),
    "tblSurveyorMast": (
        ["iSurveyorID", "vSurveyorName", "vMobileNo", "bActive", "iCompID"],
        [],
        [["iSurveyorID"]],
    ),
    "tblAcMainHead": (
        ["iAcMainHeadID", "vAcMainHeadName", "vAcMainHeadCode", "bActive", "iCompID"],
        [],
        [["iAcMainHeadID"]],
    ),
    "tblAcHeadMast": (
        ["iAcHeadID", "iAcMainHeadID", "vAcHeadName", "vAcHeadCode", "bActive", "iCompID"],
        [],
        [["iAcHeadID"]],
    ),
    "tblAcSubHeadMast": (
        ["iAcSubHeadID", "iAcHeadID", "vAcSubHeadName", "vAcSubHeadCode", "bActive", "iCompID"],
        [],
        [["iAcSubHeadID"]],
    ),
    "tblLedgerMast": (
        [
            "iLedgerID", "vAcName", "iAcType", "fOpenBal", "iOpenType", "vAcCode",
            "vMobileNo", "vMobileNo2", "vRelPerson", "vPhoneNo", "vEmailID", "vAddress",
            "iCityID", "iStateID", "vPinCode", "bInternal", "bActive", "iAcSubHeadID",
            "iAcHeadID", "iCompID", "vGSTIN", "vPANNo", "vSupplierCode",
        ],
        [],
        [["iLedgerID"], ["vAcName"], ["vMobileNo"], ["iAcType"], ["iAcHeadID"]],
    ),
    "tblAcOpen": (
        ["iLedgerID", "fOpenBal", "iOpenType", "iYearID", "iCompID"],
        [],
        [["iLedgerID", "iYearID"], ["iYearID"]],
    ),
    "tblProductMast": (
        [
            "iProductID", "iCategoryID", "vProductName", "vProductCode", "iUOMID",
            "vDescription", "fMRP", "fSaleRate", "fPurRate", "iReOrdLevel", "vRackNo",
            "bActive", "iCompID", "bService", "bSrNoReqd", "iBrandID", "vHSNCode",
            "fSGST", "fCGST", "fIGST", "fUGST", "fGSTCess", "vVariant", "vModelName",
        ],
        [],
        [["iProductID"], ["vProductCode"], ["vProductName"], ["iCategoryID"], ["vHSNCode"]],
    ),
    "tblChassis": (
        [
            "iChassisID", "vChassisFrom", "vInDate", "iLocationID", "iOpeningID", "iPurID",
            "iAdstInID", "iChlnInID", "iLedgerID", "iProductID", "fProductRate",
            "fProductRateOut", "iColourID", "vRegistrationNo", "vChassisNo", "vEngineNo",
            "vBatteryNo", "vKeyNo", "vCardNo", "bInOut", "vOutDate", "vChassisStatus",
            "bIsBilled", "iInvoiceNo", "vInvoiceDate", "iDealerID", "iSaleID",
            "vRemarks", "vInsuranceDate", "vPollutionDate", "iYearID", "iCompID",
            "vMFGYear", "iExchangeID", "iPurReturnID", "iSaleReturnID",
        ],
        ["vInDate", "vOutDate", "vInvoiceDate"],
        [["iChassisID"], ["vChassisNo"], ["vRegistrationNo"], ["iProductID"], ["iSaleID"], ["bInOut"]],
    ),
    "tblVSaleHead": (
        [
            "iSaleID", "vSaleNoPrefix", "vSaleNo", "vSaleDate", "iPartyID", "vCashPartyName",
            "vMobileNo", "vAddress", "iStateID", "iTaxMode", "iFormType", "fGrossAmnt",
            "fOtherCharges", "fDiscAmnt", "fCashDiscAmnt", "fRndAmnt", "fNetAmnt",
            "fTSGSTAmnt", "fTCGSTAmnt", "fTIGSTAmnt", "fTUGSTAmnt", "fTGSTCessAmnt",
            "fAssureInsurance", "fRCCharges", "fAccessoryAmnt", "fHPAmnt", "fFreightCharges",
            "fTTCSAmnt", "fExchAmnt", "fHelmetAmnt", "bFinance", "iFinancierID",
            "fFinanceAmnt", "bDownPayment", "fRcptAmnt", "vInstNo", "vInstDate", "vInstBank",
            "vOldVehicleNo", "vRegnNo", "iLocationID", "iSEID", "vFileNo", "vRemarks",
            "bIsCancelled", "vCancellationReason", "iYearID", "iCompID",
        ],
        ["vSaleDate"],
        [["iSaleID"], ["iYearID", "vSaleDateIso"], ["iPartyID"], ["vSaleNo"]],
    ),
    "tblVSaleDetl": (
        [
            "iSaleID", "iProductID", "fQty", "fRate", "fSaleRate", "fMRP", "fDisc",
            "fDiscValue", "fTaxableAmnt", "fTaxRate", "fTaxAmnt", "fSGSTRate",
            "fCGSTRate", "fIGSTRate", "fSGSTAmnt", "fCGSTAmnt", "fIGSTAmnt",
            "fTCSAmnt", "fTCSRate", "fAmnt", "vRemark",
        ],
        [],
        [["iSaleID"], ["iProductID"]],
    ),
    "tblSaleHead": (
        [
            "iSaleID", "vSaleNoPrefix", "vSaleNo", "vSaleDate", "iPartyID", "vCashPartyName",
            "vMobileNo", "vAddress", "iStateID", "iTaxMode", "iFormType", "iJobServiceID",
            "iMechanicID", "iServiceTypeID", "iInsuCompID", "bIsCashLess", "vChassisNo",
            "vRegnNo", "iKMsOut", "fGrossAmnt", "fOtherCharges", "fDiscAmnt", "fRndAmnt",
            "fNetAmnt", "fTSGSTAmnt", "fTCGSTAmnt", "fTIGSTAmnt", "fTUGSTAmnt",
            "fTGSTCessAmnt", "fTLabourAmnt", "bIsCancelled", "vCancellationReason",
            "vRemarks", "iLocationID", "iYearID", "iCompID",
        ],
        ["vSaleDate"],
        [["iSaleID"], ["iYearID", "iFormType", "vSaleDateIso"], ["iJobServiceID"], ["iPartyID"], ["vChassisNo"], ["vRegnNo"]],
    ),
    "tblSaleDetl": (
        [
            "iSaleID", "iProductID", "fQty", "fRate", "fSaleRate", "fMRP", "fDisc",
            "fDiscValue", "fTaxableAmnt", "fTaxRate", "fTaxAmnt", "fSGSTRate",
            "fCGSTRate", "fIGSTRate", "fSGSTAmnt", "fCGSTAmnt", "fIGSTAmnt",
            "fAmnt", "bIsWarranty", "bIsFOC", "iEmpID", "vRemark",
        ],
        [],
        [["iSaleID"], ["iProductID"]],
    ),
    "tblPurHead": (
        [
            "iPurID", "vPurNo", "vPurNoAuto", "vPurDate", "vRecDate", "iPartyID",
            "vRefNo", "iPurType", "iTaxMode", "iStateID", "fGrossAmnt", "fOtherCharges",
            "fDiscAmnt", "fRndAmnt", "fNetAmnt", "fTSGSTAmnt", "fTCGSTAmnt", "fTIGSTAmnt",
            "fTCSAmnt", "vRemarks", "iLocationID", "iYearID", "iCompID",
        ],
        ["vPurDate"],
        [["iPurID"], ["iYearID", "vPurDateIso"], ["iPartyID"]],
    ),
    "tblPurDetl": (
        [
            "iPurID", "iProductID", "fQty", "fRate", "fPurRate", "fDisc", "fDiscValue",
            "fTaxableAmnt", "fTaxRate", "fTaxAmnt", "fSGSTRate", "fCGSTRate", "fIGSTRate",
            "fSGSTAmnt", "fCGSTAmnt", "fIGSTAmnt", "fAmnt", "vRemark",
        ],
        [],
        [["iPurID"], ["iProductID"]],
    ),
    "tblJobService": (
        [
            "iJobServiceID", "vJobServicePrefix", "vJobNo", "vTempJobNo", "vManualJobNo",
            "vJobDate", "vJobTime", "vJobAMPM", "iServiceHeadID", "iServiceTypeID",
            "iKMs", "iKMsOut", "vCouponNo", "vDeliveryDate", "vDeliveryTime", "vDeliveryAMPM",
            "iFuelConditionID", "bIsCoupon", "bIsOilChange", "iMechanicID", "iSupervisorID",
            "vSupervisorVoice", "vCustomerRequest", "iLedgerID", "iProductID",
            "vRegistrationNo", "vChassisNo", "vEngineNo", "vBatteryNo",
            "vInsuranceDue", "vPollutionDue", "bIsIssued", "bIsReady", "bIsBilled",
            "bIsClosed", "fEstimatedAmnt", "iInsuCompID", "iYearID", "iCompID",
        ],
        ["vJobDate"],
        [["iJobServiceID"], ["iYearID", "vJobDateIso"], ["vChassisNo"], ["vRegistrationNo"], ["iLedgerID"]],
    ),
    "tblJobComplainRelation": (
        ["iJobComplainRelationID", "iJobServiceID", "iComplainID"],
        [],
        [["iJobServiceID"]],
    ),
    "tblJobServiceLabourRelation": (
        ["iJobServiceLabourRelationID", "iJobServiceID", "iProductID", "fRate", "fQty", "fFix", "fMRP"],
        [],
        [["iJobServiceID"]],
    ),
    "tblEstmHead": (
        [
            "iEstmID", "vEstmNoPrefix", "vEstmNo", "vEstmDate", "iPartyID", "vPartyName",
            "vMobileNo", "vAddress", "iProductID", "vChassisNo", "vEngineNo",
            "vRegistrationNo", "iKMs", "iMechanicID", "iSupervisorID", "fGrossAmnt",
            "fDiscAmnt", "fNetAmnt", "fTSGSTAmnt", "fTCGSTAmnt", "fTIGSTAmnt",
            "iSaleID", "vRemarks", "iYearID", "iCompID",
        ],
        ["vEstmDate"],
        [["iEstmID"], ["iYearID", "vEstmDateIso"]],
    ),
    "tblEstmDetl": (
        ["iEstmID", "iProductID", "fQty", "fRate", "fTaxAmnt", "fSGSTAmnt", "fCGSTAmnt", "fIGSTAmnt", "fAmnt", "vRemark"],
        [],
        [["iEstmID"]],
    ),
    "tblIssueHead": (
        [
            "iIssueID", "vIssueNo", "vIssueDate", "iJobServiceID", "iPartyID",
            "iMechanicID", "fNetAmnt", "bIsBilled", "bIsReady", "vRemarks",
            "iLocationID", "iYearID", "iCompID",
        ],
        ["vIssueDate"],
        [["iIssueID"], ["iJobServiceID"], ["iYearID"]],
    ),
    "tblIssueDetl": (
        ["iIssueID", "iProductID", "fQty", "fRate", "fMRP", "fTaxableAmnt", "fAmnt", "bIsWarranty", "bIsFOC", "vRemark"],
        [],
        [["iIssueID"], ["iProductID"]],
    ),
    "tblVchrHead": (
        [
            "iVchrID", "iVchrType", "vVchrNo", "vManualVchrNo", "vVchrDate",
            "vVchrFrom", "iBillID", "vBillNo", "vBillDate", "vRemarks",
            "iYearID", "iCompID",
        ],
        ["vVchrDate"],
        [["iVchrID"], ["iYearID", "vVchrDateIso"], ["iVchrType"], ["vVchrFrom"]],
    ),
    "tblVchrDetl": (
        ["iVchrID", "iLedgerID", "fAmnt", "iAmntType", "vNarration", "vInstNo", "vInstDate", "vInstBank"],
        [],
        [["iVchrID"], ["iLedgerID"]],
    ),
    "tblEnquiry": (
        [
            "iEnquiryID", "vEnquiryNo", "vEnquiryDate", "iPartyID", "vPartyName",
            "vMobileNo", "vAddress", "iEmpID", "fExpectedQty", "iCurrStatus",
            "vFeedback", "vFollowupDate", "iEnquiryStatus", "iYearID", "iCompID",
        ],
        ["vEnquiryDate"],
        [["iEnquiryID"], ["iYearID"]],
    ),
    "tblFollowup": (
        [
            "iFollowupID", "iEnquiryID", "vFollowupDate", "vNextFollowupDate",
            "iCurrStatus", "vRemarks", "iYearID", "iCompID",
        ],
        ["vFollowupDate"],
        [["iEnquiryID"]],
    ),
    "tblQuotation": (
        [
            "iQuotationID", "vQuotationNoPrefix", "vQuotationNo", "vQuotationDate",
            "iPartyID", "vPartyName", "vMobileNo", "vAddress", "iProductID", "iColourID",
            "fQuotationtxt1", "fQuotationtxt2", "fQuotationtxt3", "fQuotationtxt4",
            "fQuotationtxt5", "fQuotationtxt6", "fDiscountAmnt", "fNetAmnt",
            "vRemarks", "iQuotationStatus", "iSEID", "iYearID", "iCompID",
        ],
        ["vQuotationDate"],
        [["iQuotationID"], ["iYearID"]],
    ),
    "tblServiceHistory": (
        [
            "iServiceHistoryID", "iSaleID", "iPartyID", "iProductID", "vChassisNo",
            "iServiceTypeID", "vDueDate", "iStatus", "iCompID",
        ],
        ["vDueDate"],
        [["vChassisNo"], ["iPartyID"]],
    ),
    # Stock movement auxiliary tables (used for exact AutoWheel stock calculation)
    "tblOpening": (["iOpeningID", "iProductID", "fQty", "fRate", "fAmnt", "iYearID", "iLocationID", "iCompID"], [], [["iProductID"]]),
    "tblPChlnHead": (["iChlnID", "vChlnDate", "iChlnType", "iLocationID", "iYearID", "iCompID"], ["vChlnDate"], [["iChlnID"]]),
    "tblPChlnDetl": (["iChlnID", "iProductID", "fQty"], [], [["iChlnID"], ["iProductID"]]),
    "tblAdstHead": (["iAdstID", "vAdstDate", "iLocationID", "iYearID", "iCompID"], ["vAdstDate"], [["iAdstID"]]),
    "tblAdstDetl": (["iAdstID", "iProductID", "fAdstQty", "iAdstType"], [], [["iAdstID"], ["iProductID"]]),
    "tblBrkgHead": (["iBrkgID", "vBrkgDate", "iLocationID", "iYearID", "iCompID"], ["vBrkgDate"], [["iBrkgID"]]),
    "tblBrkgDetl": (["iBrkgID", "iProductID", "fBrkgQty"], [], [["iBrkgID"], ["iProductID"]]),
    "tblSaleReturnHead": (["iSaleReturnID", "vSaleReturnDate", "iSaleID", "iYearID", "iCompID"], ["vSaleReturnDate"], [["iSaleReturnID"]]),
    "tblSaleReturnDetl": (["iSaleReturnID", "iProductID", "fQty"], [], [["iSaleReturnID"], ["iProductID"]]),
    "tblVSaleReturnHead": (["iSaleReturnID", "vSaleReturnDate", "iSaleID", "iYearID", "iCompID"], ["vSaleReturnDate"], [["iSaleReturnID"]]),
    "tblVSaleReturnDetl": (["iSaleReturnID", "iProductID", "fQty"], [], [["iSaleReturnID"], ["iProductID"]]),
    "tblPurReturnHead": (["iPurReturnID", "vPurReturnDate", "iPurID", "iYearID", "iCompID"], ["vPurReturnDate"], [["iPurReturnID"]]),
    "tblPurReturnDetl": (["iPurReturnID", "iProductID", "fQty"], [], [["iPurReturnID"], ["iProductID"]]),
    "tblVPurReturnHead": (["iPurReturnID", "vPurReturnDate", "iPurID", "iYearID", "iCompID"], ["vPurReturnDate"], [["iPurReturnID"]]),
    "tblVPurReturnDetl": (["iPurReturnID", "iProductID", "fQty"], [], [["iPurReturnID"], ["iProductID"]]),
    "tblSChlnHead": (["iChlnID", "vChlnDate", "iLocationID", "iYearID", "iCompID"], ["vChlnDate"], [["iChlnID"]]),
    "tblSChlnDetl": (["iChlnID", "iProductID", "fQty", "fBilledQty"], [], [["iChlnID"], ["iProductID"]]),
    "tblVSChlnHead": (["iChlnID", "vChlnDate", "iLocationID", "iYearID", "iCompID"], ["vChlnDate"], [["iChlnID"]]),
    "tblVSChlnDetl": (["iChlnID", "iProductID", "fQty", "iSaleID"], [], [["iChlnID"], ["iProductID"]]),
    "tblSTPartsHead": (["iTransferID", "vTransferDate", "iIssuingLocationID", "iReceivingLocationID", "iYearID", "iCompID"], ["vTransferDate"], [["iTransferID"]]),
    "tblSTPartsDetl": (["iTransferID", "iProductID", "fQty"], [], [["iTransferID"], ["iProductID"]]),
    "tblSTVehicleHead": (["iTransferID", "vTransferDate", "iIssuingLocationID", "iReceivingLocationID", "iYearID", "iCompID"], ["vTransferDate"], [["iTransferID"]]),
    "tblSTVehicleDetl": (["iTransferID", "iProductID"], [], [["iTransferID"], ["iProductID"]]),
    "tblExchange": (["iExchangeID", "vExchangeDate", "iProductID", "iLocationID", "vRegistrationNo", "vChassisNo", "fNetAmnt", "iYearID", "iCompID"], ["vExchangeDate"], [["iExchangeID"], ["iProductID"]]),
    "tblExchangeAddOnRelation": (["iExchangeAddOnRelationID", "iExchangeID", "iProductID", "fQty"], [], [["iExchangeID"], ["iProductID"]]),
}


def sa_type_from_mssql(type_name: str):
    t = type_name.lower()
    if t in ("bigint",):
        return BigInteger
    if t in ("int", "smallint", "tinyint", "bit"):
        return Integer
    if t in ("float", "real", "decimal", "numeric", "money", "smallmoney"):
        return Float
    if t in ("text", "ntext"):
        return Text
    return String(500)


def convert_mssql_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (bytes, bytearray)):
        return val.hex()
    return val


def hash_autowheel_passwords_via_dotnet(
    login_rows: list[dict[str, Any]],
    stonemagic_exe: str,
) -> dict[int, str]:
    """Decrypt AutoWheel DES passwords in-memory via StoneMagic.clsEncrytDecrypt and
    immediately emit pbkdf2_sha256$<iter>$<salt>$<hex> hashes. Plaintext never leaves PowerShell.
    """
    if not Path(stonemagic_exe).exists():
        raise FileNotFoundError(f"StoneMagic.exe not found at {stonemagic_exe}")

    ps_script = r"""
$ErrorActionPreference = 'Stop'
$inputJson = [Console]::In.ReadToEnd()
$items = ConvertFrom-Json $inputJson
$asm = [System.Reflection.Assembly]::LoadFile($env:STONEMAGIC_EXE)
$encType = $asm.GetType("StoneMagic.clsEncrytDecrypt")
$decMethod = $encType.GetMethod("decryptPassword", [System.Reflection.BindingFlags]"Public,NonPublic,Static")

Add-Type -TypeDefinition @"
using System;
using System.Security.Cryptography;
using System.Text;

public static class Pbkdf2Sha256Helper {
    public static string HashPassword(string password, int iterations) {
        byte[] saltBytes = new byte[16];
        using (var rng = new RNGCryptoServiceProvider()) {
            rng.GetBytes(saltBytes);
        }
        string saltHex = BitConverter.ToString(saltBytes).Replace("-", "").ToLowerInvariant();
        byte[] saltUtf8 = Encoding.UTF8.GetBytes(saltHex);
        byte[] passUtf8 = Encoding.UTF8.GetBytes(password ?? "");

        using (var hmac = new HMACSHA256(passUtf8)) {
            int hashLen = 32;
            byte[] u = new byte[hashLen];
            byte[] block = new byte[saltUtf8.Length + 4];
            Buffer.BlockCopy(saltUtf8, 0, block, 0, saltUtf8.Length);
            block[saltUtf8.Length] = 0;
            block[saltUtf8.Length + 1] = 0;
            block[saltUtf8.Length + 2] = 0;
            block[saltUtf8.Length + 3] = 1;

            byte[] t = hmac.ComputeHash(block);
            Buffer.BlockCopy(t, 0, u, 0, hashLen);
            for (int i = 1; i < iterations; i++) {
                t = hmac.ComputeHash(t);
                for (int j = 0; j < hashLen; j++) {
                    u[j] ^= t[j];
                }
            }
            string hashHex = BitConverter.ToString(u).Replace("-", "").ToLowerInvariant();
            return "pbkdf2_sha256$" + iterations + "$" + saltHex + "$" + hashHex;
        }
    }
}
"@

$out = @{}
foreach ($item in $items) {
    $enc = [string]$item.vPassword
    $plain = ""
    if (-not [string]::IsNullOrEmpty($enc)) {
        try {
            $plain = [string]$decMethod.Invoke($null, @($enc))
        } catch {
            $plain = $enc
        }
    }
    $out[[string]$item.iLoginID] = [Pbkdf2Sha256Helper]::HashPassword($plain, 120000)
}
$out | ConvertTo-Json -Compress
"""
    env = dict(os.environ)
    env["STONEMAGIC_EXE"] = stonemagic_exe
    payload = json.dumps([{"iLoginID": r["iLoginID"], "vPassword": r["vPassword"]} for r in login_rows])
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        input=payload,
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    parsed = json.loads(proc.stdout.strip() or "{}")
    return {int(k): v for k, v in parsed.items()}


def open_mssql_connection(server: str, database: str, user: str, password: str) -> pyodbc.Connection:
    drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    preferred = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server Native Client 11.0",
        "SQL Server Native Client 10.0",
        "SQL Server",
    ]
    driver = next((d for d in preferred if d in drivers), drivers[0] if drivers else "SQL Server")
    conn_str = f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};UID={user};PWD={password};TrustServerCertificate=yes;"
    return pyodbc.connect(conn_str, timeout=15)


def sync_table(
    ms_conn: pyodbc.Connection,
    target_engine: Engine,
    table_name: str,
    columns: list[str],
    date_cols: list[str],
    index_specs: list[list[str]],
    batch_size: int = 4000,
) -> int:
    ms_cur = ms_conn.cursor()
    ms_cur.execute(
        """
        SELECT COLUMN_NAME, DATA_TYPE
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = ?
        """,
        table_name,
    )
    col_types = {row[0]: row[1] for row in ms_cur.fetchall()}
    valid_cols = [c for c in columns if c in col_types]
    if not valid_cols:
        print(f"  [skip] {table_name}: no matching columns in SQL Server")
        return 0

    meta = MetaData()
    sa_cols = [Column(c, sa_type_from_mssql(col_types[c])) for c in valid_cols]
    iso_col_map = {dc: f"{dc}Iso" for dc in date_cols if dc in valid_cols}
    for iso_name in iso_col_map.values():
        sa_cols.append(Column(iso_name, String(10)))

    tbl = Table(table_name, meta, *sa_cols)
    with target_engine.begin() as conn:
        conn.execute(text(f'DROP TABLE IF EXISTS "{table_name}"'))
    meta.create_all(target_engine)

    select_sql = f"SELECT {', '.join('[' + c + ']' for c in valid_cols)} FROM [{table_name}]"
    ms_cur.execute(select_sql)

    total = 0
    while True:
        rows = ms_cur.fetchmany(batch_size)
        if not rows:
            break
        records: list[dict[str, Any]] = []
        for row in rows:
            rec: dict[str, Any] = {}
            for idx, col in enumerate(valid_cols):
                val = convert_mssql_value(row[idx])
                rec[col] = val
                if col in iso_col_map:
                    rec[iso_col_map[col]] = parse_aw_date_iso(val)
            records.append(rec)
        with target_engine.begin() as conn:
            conn.execute(tbl.insert(), records)
        total += len(records)

    with target_engine.begin() as conn:
        for i, idx_cols in enumerate(index_specs):
            mapped_cols = [c for c in idx_cols if c in valid_cols or c in iso_col_map.values()]
            if mapped_cols:
                cols_sql = ", ".join(f'"{c}"' for c in mapped_cols)
                idx_name = f"ix_{table_name}_{i}"
                conn.execute(text(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table_name}" ({cols_sql})'))

    return total


def sync_logins(ms_conn: pyodbc.Connection, target_engine: Engine, stonemagic_exe: str) -> int:
    ms_cur = ms_conn.cursor()
    ms_cur.execute("SELECT iLoginID, iEmpID, vUserName, vPassword, bActive, iCompID FROM tblLogin")
    rows = [
        {
            "iLoginID": int(r[0]),
            "iEmpID": int(r[1]) if r[1] is not None else None,
            "vUserName": str(r[2] or "").strip(),
            "vPassword": str(r[3] or ""),
            "bActive": 1 if r[4] else 0,
            "iCompID": int(r[5]) if r[5] is not None else 1,
        }
        for r in ms_cur.fetchall()
    ]
    hashes = hash_autowheel_passwords_via_dotnet(rows, stonemagic_exe)

    meta = MetaData()
    tbl = Table(
        "tblLogin",
        meta,
        Column("iLoginID", Integer, primary_key=True),
        Column("iEmpID", Integer),
        Column("vUserName", String(50)),
        Column("vPasswordHash", String(200)),
        Column("bActive", Integer),
        Column("iCompID", Integer),
    )
    with target_engine.begin() as conn:
        conn.execute(text('DROP TABLE IF EXISTS "tblLogin"'))
    meta.create_all(target_engine)

    records = [
        {
            "iLoginID": r["iLoginID"],
            "iEmpID": r["iEmpID"],
            "vUserName": r["vUserName"],
            "vPasswordHash": hashes.get(r["iLoginID"], ""),
            "bActive": r["bActive"],
            "iCompID": r["iCompID"],
        }
        for r in rows
    ]
    with target_engine.begin() as conn:
        if records:
            conn.execute(tbl.insert(), records)
        conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_tblLogin_user" ON "tblLogin" ("vUserName")'))
    return len(records)


def rebuild_stock_cache(target_engine: Engine) -> int:
    """Compute current stock per product across all locations using AutoWheel's uspStock formula."""
    with target_engine.begin() as conn:
        conn.execute(text('DROP TABLE IF EXISTS "tblProductStockCache"'))
        conn.execute(
            text(
                """
                CREATE TABLE "tblProductStockCache" (
                    "iProductID" BIGINT PRIMARY KEY,
                    "fQty" DOUBLE PRECISION NOT NULL DEFAULT 0
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO "tblProductStockCache" ("iProductID", "fQty")
                SELECT "iProductID", ROUND(CAST(SUM("qty") AS NUMERIC), 2) AS "fQty"
                FROM (
                    SELECT "iProductID", COALESCE("fQty", 0) AS "qty" FROM "tblOpening"
                    UNION ALL
                    SELECT "iProductID", 1.0 AS "qty" FROM "tblChassis" WHERE "vChassisFrom" = 'OS'
                    UNION ALL
                    SELECT "iProductID", COALESCE("fQty", 0) FROM "tblPurDetl"
                    UNION ALL
                    SELECT "iProductID", 1.0 FROM "tblExchange"
                    UNION ALL
                    SELECT pd."iProductID", COALESCE(pd."fQty", 0)
                    FROM "tblPChlnDetl" pd
                    INNER JOIN "tblPChlnHead" ph ON pd."iChlnID" = ph."iChlnID"
                    WHERE ph."iChlnType" = 0
                    UNION ALL
                    SELECT pd."iProductID", 1.0
                    FROM "tblPChlnDetl" pd
                    INNER JOIN "tblPChlnHead" ph ON pd."iChlnID" = ph."iChlnID"
                    INNER JOIN "tblChassis" ch ON ph."iChlnID" = ch."iChlnInID" AND pd."iProductID" = ch."iProductID"
                    WHERE ph."iChlnType" = 1 AND ch."vChassisFrom" = 'PC'
                    UNION ALL
                    SELECT "iProductID", CASE WHEN "iAdstType" = 0 THEN COALESCE("fAdstQty", 0) ELSE -ABS(COALESCE("fAdstQty", 0)) END
                    FROM "tblAdstDetl"
                    UNION ALL
                    SELECT "iProductID", COALESCE("fQty", 0) FROM "tblSaleReturnDetl"
                    UNION ALL
                    SELECT "iProductID", COALESCE("fQty", 0) FROM "tblVSaleReturnDetl"
                    UNION ALL
                    SELECT sd."iProductID", -COALESCE(sd."fQty", 0)
                    FROM "tblSaleDetl" sd
                    INNER JOIN "tblSaleHead" sh ON sd."iSaleID" = sh."iSaleID"
                    WHERE COALESCE(sh."bIsCancelled", 0) = 0
                    UNION ALL
                    SELECT sd."iProductID", -COALESCE(sd."fQty", 0)
                    FROM "tblVSaleDetl" sd
                    INNER JOIN "tblVSaleHead" sh ON sd."iSaleID" = sh."iSaleID"
                    WHERE COALESCE(sh."bIsCancelled", 0) = 0
                    UNION ALL
                    SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblVSChlnDetl" WHERE COALESCE("iSaleID", 0) = 0
                    UNION ALL
                    SELECT "iProductID", -(COALESCE("fQty", 0) - COALESCE("fBilledQty", 0))
                    FROM "tblSChlnDetl"
                    WHERE (COALESCE("fQty", 0) - COALESCE("fBilledQty", 0)) > 0
                    UNION ALL
                    SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblPurReturnDetl"
                    UNION ALL
                    SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblVPurReturnDetl"
                    UNION ALL
                    SELECT id."iProductID", -COALESCE(id."fQty", 0)
                    FROM "tblIssueDetl" id
                    INNER JOIN "tblIssueHead" ih ON id."iIssueID" = ih."iIssueID"
                    WHERE COALESCE(ih."bIsBilled", 0) = 0
                    UNION ALL
                    SELECT "iProductID", -COALESCE("fBrkgQty", 0) FROM "tblBrkgDetl"
                    UNION ALL
                    SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblExchangeAddOnRelation"
                ) mov
                WHERE "iProductID" IS NOT NULL
                GROUP BY "iProductID"
                """
            )
        )
        conn.execute(
            text(
                """
                DROP TABLE IF EXISTS "tblSyncMeta";
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE "tblSyncMeta" (
                    "vKey" VARCHAR(100) PRIMARY KEY,
                    "vValue" VARCHAR(200)
                )
                """
            )
        )
        conn.execute(
            text('INSERT INTO "tblSyncMeta" ("vKey", "vValue") VALUES (:k, :v)'),
            {"k": "last_synced_at", "v": time.strftime("%Y-%m-%d %H:%M:%S")},
        )
        cnt = conn.execute(text('SELECT COUNT(*) FROM "tblProductStockCache"')).scalar() or 0
    return int(cnt)


def sql_type_ddl(type_name: str) -> str:
    t = type_name.lower()
    if t in ("bigint",):
        return "BIGINT"
    if t in ("int", "smallint", "tinyint", "bit"):
        return "INTEGER"
    if t in ("float", "real", "decimal", "numeric", "money", "smallmoney"):
        return "DOUBLE PRECISION"
    if t in ("text", "ntext"):
        return "TEXT"
    return "VARCHAR(500)"


def get_current_year_id(ms_conn: pyodbc.Connection) -> int:
    cur = ms_conn.cursor()
    cur.execute("SELECT MAX(iFinYearID) FROM tblFinYear")
    row = cur.fetchone()
    return int(row[0]) if row and row[0] else 8


def get_year_where_clause(table_name: str, year_id: int | None) -> str:
    if not year_id:
        return ""
    yid = int(year_id)
    mapping = {
        "tblFinYear": f"iFinYearID = {yid}",
        "tblSaleHead": f"iYearID = {yid}",
        "tblSaleDetl": f"iSaleID IN (SELECT iSaleID FROM tblSaleHead WHERE iYearID = {yid})",
        "tblPurHead": f"iYearID = {yid}",
        "tblPurDetl": f"iPurID IN (SELECT iPurID FROM tblPurHead WHERE iYearID = {yid})",
        "tblVchrHead": f"iYearID = {yid}",
        "tblVchrDetl": f"iVchrID IN (SELECT iVchrID FROM tblVchrHead WHERE iYearID = {yid})",
        "tblJobService": f"iYearID = {yid}",
        "tblJobComplainRelation": f"iJobServiceID IN (SELECT iJobServiceID FROM tblJobService WHERE iYearID = {yid})",
        "tblJobServiceLabourRelation": f"iJobServiceID IN (SELECT iJobServiceID FROM tblJobService WHERE iYearID = {yid})",
        "tblEstmHead": f"iYearID = {yid}",
        "tblEstmDetl": f"iEstmID IN (SELECT iEstmID FROM tblEstmHead WHERE iYearID = {yid})",
        "tblIssueHead": f"iYearID = {yid}",
        "tblIssueDetl": f"iIssueID IN (SELECT iIssueID FROM tblIssueHead WHERE iYearID = {yid})",
        "tblAdstHead": f"iYearID = {yid}",
        "tblAdstDetl": f"iAdstID IN (SELECT iAdstID FROM tblAdstHead WHERE iYearID = {yid})",
        "tblVSaleHead": f"iYearID = {yid}",
        "tblVSaleDetl": f"iSaleID IN (SELECT iSaleID FROM tblVSaleHead WHERE iYearID = {yid})",
        "tblSaleReturnHead": f"iYearID = {yid}",
        "tblSaleReturnDetl": f"iSaleReturnID IN (SELECT iSaleReturnID FROM tblSaleReturnHead WHERE iYearID = {yid})",
        "tblPurReturnHead": f"iYearID = {yid}",
        "tblPurReturnDetl": f"iPurReturnID IN (SELECT iPurReturnID FROM tblPurReturnHead WHERE iYearID = {yid})",
        "tblQuotation": f"iYearID = {yid}",
        "tblEnquiry": f"iYearID = {yid}",
    }
    return mapping.get(table_name, "")


def sync_table_turso(
    ms_conn: pyodbc.Connection,
    turso: TursoClient,
    table_name: str,
    columns: list[str],
    date_cols: list[str],
    index_specs: list[list[str]],
    fetch_batch: int = 4000,
    where_clause: str = "",
) -> int:
    ms_cur = ms_conn.cursor()
    ms_cur.execute(
        """
        SELECT COLUMN_NAME, DATA_TYPE
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = ?
        """,
        table_name,
    )
    col_types = {row[0]: row[1] for row in ms_cur.fetchall()}
    valid_cols = [c for c in columns if c in col_types]
    if not valid_cols:
        print(f"  [skip] {table_name}: no matching columns in SQL Server")
        return 0

    iso_col_map = {dc: f"{dc}Iso" for dc in date_cols if dc in valid_cols}
    all_target_cols = valid_cols + list(iso_col_map.values())

    col_defs = [f'"{c}" {sql_type_ddl(col_types[c])}' for c in valid_cols]
    for iso_name in iso_col_map.values():
        col_defs.append(f'"{iso_name}" VARCHAR(10)')

    turso.execute_batch([
        (f'DROP TABLE IF EXISTS "{table_name}"', None),
        (f'CREATE TABLE "{table_name}" ({", ".join(col_defs)})', None),
    ])

    select_sql = f"SELECT {', '.join('[' + c + ']' for c in valid_cols)} FROM [{table_name}]"
    if where_clause:
        select_sql += f" WHERE {where_clause}"
    ms_cur.execute(select_sql)

    num_cols = len(all_target_cols)
    rows_per_stmt = max(1, min(200, 450 // max(1, num_cols)))
    stmts_per_http = 25
    cols_quoted = ", ".join(f'"{c}"' for c in all_target_cols)
    single_row_ph = "(" + ", ".join("?" for _ in all_target_cols) + ")"

    total = 0
    while True:
        rows = ms_cur.fetchmany(fetch_batch)
        if not rows:
            break

        flat_records: list[list[Any]] = []
        for row in rows:
            rec = [convert_mssql_value(row[idx]) for idx in range(len(valid_cols))]
            for dc in date_cols:
                if dc in iso_col_map:
                    idx = valid_cols.index(dc)
                    rec.append(parse_aw_date_iso(rec[idx]))
            flat_records.append(rec)

        stmts: list[tuple[str, list[Any] | None]] = []
        for start in range(0, len(flat_records), rows_per_stmt):
            chunk = flat_records[start : start + rows_per_stmt]
            placeholders = ", ".join(single_row_ph for _ in chunk)
            sql = f'INSERT INTO "{table_name}" ({cols_quoted}) VALUES {placeholders}'
            args = [val for rec in chunk for val in rec]
            stmts.append((sql, args))

        for s_start in range(0, len(stmts), stmts_per_http):
            batch = [("BEGIN", None)] + stmts[s_start : s_start + stmts_per_http] + [("COMMIT", None)]
            turso.execute_batch(batch)

        total += len(flat_records)

    idx_stmts: list[tuple[str, list[Any] | None]] = []
    for i, idx_cols in enumerate(index_specs):
        mapped_cols = [c for c in idx_cols if c in all_target_cols]
        if mapped_cols:
            cols_sql = ", ".join(f'"{c}"' for c in mapped_cols)
            idx_stmts.append((f'CREATE INDEX IF NOT EXISTS "ix_{table_name}_{i}" ON "{table_name}" ({cols_sql})', None))
    if idx_stmts:
        turso.execute_batch(idx_stmts)

    return total


def sync_logins_turso(ms_conn: pyodbc.Connection, turso: TursoClient, stonemagic_exe: str) -> int:
    ms_cur = ms_conn.cursor()
    ms_cur.execute("SELECT iLoginID, iEmpID, vUserName, vPassword, bActive, iCompID FROM tblLogin")
    rows = [
        {
            "iLoginID": int(r[0]),
            "iEmpID": int(r[1]) if r[1] is not None else None,
            "vUserName": str(r[2] or "").strip(),
            "vPassword": str(r[3] or ""),
            "bActive": 1 if r[4] else 0,
            "iCompID": int(r[5]) if r[5] is not None else 1,
        }
        for r in ms_cur.fetchall()
    ]
    hashes = hash_autowheel_passwords_via_dotnet(rows, stonemagic_exe)

    stmts: list[tuple[str, list[Any] | None]] = [
        ('DROP TABLE IF EXISTS "tblLogin"', None),
        (
            'CREATE TABLE "tblLogin" ("iLoginID" INTEGER PRIMARY KEY, "iEmpID" INTEGER, "vUserName" VARCHAR(50), "vPasswordHash" VARCHAR(200), "bActive" INTEGER, "iCompID" INTEGER)',
            None,
        ),
    ]
    for r in rows:
        stmts.append((
            'INSERT INTO "tblLogin" ("iLoginID", "iEmpID", "vUserName", "vPasswordHash", "bActive", "iCompID") VALUES (?, ?, ?, ?, ?, ?)',
            [r["iLoginID"], r["iEmpID"], r["vUserName"], hashes.get(r["iLoginID"], ""), r["bActive"], r["iCompID"]],
        ))
    stmts.append(('CREATE INDEX IF NOT EXISTS "ix_tblLogin_user" ON "tblLogin" ("vUserName")', None))
    turso.execute_batch(stmts)
    return len(rows)


def rebuild_stock_cache_turso(turso: TursoClient) -> int:
    stock_insert_sql = """
        INSERT INTO "tblProductStockCache" ("iProductID", "fQty")
        SELECT "iProductID", ROUND(CAST(SUM("qty") AS NUMERIC), 2) AS "fQty"
        FROM (
            SELECT "iProductID", COALESCE("fQty", 0) AS "qty" FROM "tblOpening"
            UNION ALL
            SELECT "iProductID", 1.0 AS "qty" FROM "tblChassis" WHERE "vChassisFrom" = 'OS'
            UNION ALL
            SELECT "iProductID", COALESCE("fQty", 0) FROM "tblPurDetl"
            UNION ALL
            SELECT "iProductID", 1.0 FROM "tblExchange"
            UNION ALL
            SELECT pd."iProductID", COALESCE(pd."fQty", 0)
            FROM "tblPChlnDetl" pd
            INNER JOIN "tblPChlnHead" ph ON pd."iChlnID" = ph."iChlnID"
            WHERE ph."iChlnType" = 0
            UNION ALL
            SELECT pd."iProductID", 1.0
            FROM "tblPChlnDetl" pd
            INNER JOIN "tblPChlnHead" ph ON pd."iChlnID" = ph."iChlnID"
            INNER JOIN "tblChassis" ch ON ph."iChlnID" = ch."iChlnInID" AND pd."iProductID" = ch."iProductID"
            WHERE ph."iChlnType" = 1 AND ch."vChassisFrom" = 'PC'
            UNION ALL
            SELECT "iProductID", CASE WHEN "iAdstType" = 0 THEN COALESCE("fAdstQty", 0) ELSE -ABS(COALESCE("fAdstQty", 0)) END
            FROM "tblAdstDetl"
            UNION ALL
            SELECT "iProductID", COALESCE("fQty", 0) FROM "tblSaleReturnDetl"
            UNION ALL
            SELECT "iProductID", COALESCE("fQty", 0) FROM "tblVSaleReturnDetl"
            UNION ALL
            SELECT sd."iProductID", -COALESCE(sd."fQty", 0)
            FROM "tblSaleDetl" sd
            INNER JOIN "tblSaleHead" sh ON sd."iSaleID" = sh."iSaleID"
            WHERE COALESCE(sh."bIsCancelled", 0) = 0
            UNION ALL
            SELECT sd."iProductID", -COALESCE(sd."fQty", 0)
            FROM "tblVSaleDetl" sd
            INNER JOIN "tblVSaleHead" sh ON sd."iSaleID" = sh."iSaleID"
            WHERE COALESCE(sh."bIsCancelled", 0) = 0
            UNION ALL
            SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblVSChlnDetl" WHERE COALESCE("iSaleID", 0) = 0
            UNION ALL
            SELECT "iProductID", -(COALESCE("fQty", 0) - COALESCE("fBilledQty", 0))
            FROM "tblSChlnDetl"
            WHERE (COALESCE("fQty", 0) - COALESCE("fBilledQty", 0)) > 0
            UNION ALL
            SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblPurReturnDetl"
            UNION ALL
            SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblVPurReturnDetl"
            UNION ALL
            SELECT id."iProductID", -COALESCE(id."fQty", 0)
            FROM "tblIssueDetl" id
            INNER JOIN "tblIssueHead" ih ON id."iIssueID" = ih."iIssueID"
            WHERE COALESCE(ih."bIsBilled", 0) = 0
            UNION ALL
            SELECT "iProductID", -COALESCE("fBrkgQty", 0) FROM "tblBrkgDetl"
            UNION ALL
            SELECT "iProductID", -COALESCE("fQty", 0) FROM "tblExchangeAddOnRelation"
        ) mov
        WHERE "iProductID" IS NOT NULL
        GROUP BY "iProductID"
    """
    turso.execute_batch([
        ('DROP TABLE IF EXISTS "tblProductStockCache"', None),
        ('CREATE TABLE "tblProductStockCache" ("iProductID" BIGINT PRIMARY KEY, "fQty" DOUBLE PRECISION NOT NULL DEFAULT 0)', None),
        (stock_insert_sql, None),
        ('DROP TABLE IF EXISTS "tblSyncMeta"', None),
        ('CREATE TABLE "tblSyncMeta" ("vKey" VARCHAR(100) PRIMARY KEY, "vValue" VARCHAR(200))', None),
        ('INSERT INTO "tblSyncMeta" ("vKey", "vValue") VALUES (?, ?)', ["last_synced_at", time.strftime("%Y-%m-%d %H:%M:%S")]),
    ])
    res = turso.query_named('SELECT COUNT(*) AS cnt FROM "tblProductStockCache"')
    return int((res[0]["cnt"] if res else 0) or 0)


def sync_carried_forward_ac_open_turso(ms_conn: pyodbc.Connection, turso: TursoClient, year_id: int) -> int:
    """Compute exact carried-forward opening balances at the start of year_id from full SQL Server history."""
    ms_cur = ms_conn.cursor()
    ms_cur.execute(
        """
        SELECT
            l.iLedgerID,
            ROUND(ABS(COALESCE(op.open_net, 0) + COALESCE(tx.tx_net, 0)), 2) AS fOpenBal,
            CASE WHEN (COALESCE(op.open_net, 0) + COALESCE(tx.tx_net, 0)) >= 0 THEN 2 ELSE 1 END AS iOpenType,
            ? AS iYearID,
            l.iCompID
        FROM tblLedgerMast l
        LEFT JOIN (
            SELECT iLedgerID,
                   SUM(CASE WHEN iOpenType = 2 THEN COALESCE(fOpenBal, 0) ELSE -COALESCE(fOpenBal, 0) END) AS open_net
            FROM tblAcOpen
            WHERE iYearID <= ?
            GROUP BY iLedgerID
        ) op ON l.iLedgerID = op.iLedgerID
        LEFT JOIN (
            SELECT vd.iLedgerID,
                   SUM(CASE WHEN vd.iAmntType = 2 THEN COALESCE(vd.fAmnt, 0) ELSE -COALESCE(vd.fAmnt, 0) END) AS tx_net
            FROM tblVchrDetl vd
            INNER JOIN tblVchrHead vh ON vd.iVchrID = vh.iVchrID
            WHERE vh.iYearID < ?
            GROUP BY vd.iLedgerID
        ) tx ON l.iLedgerID = tx.iLedgerID
        WHERE ABS(COALESCE(op.open_net, 0) + COALESCE(tx.tx_net, 0)) > 0.005
        """,
        year_id, year_id, year_id,
    )
    rows = ms_cur.fetchall()
    turso.execute_batch([
        ('DROP TABLE IF EXISTS "tblAcOpen"', None),
        ('CREATE TABLE "tblAcOpen" ("iLedgerID" INTEGER, "fOpenBal" DOUBLE PRECISION, "iOpenType" INTEGER, "iYearID" INTEGER, "iCompID" INTEGER)', None),
    ])
    if rows:
        stmts: list[tuple[str, list[Any] | None]] = []
        for start in range(0, len(rows), 80):
            chunk = rows[start : start + 80]
            ph = ", ".join("(?, ?, ?, ?, ?)" for _ in chunk)
            args = [val for r in chunk for val in (int(r[0]), float(r[1]), int(r[2]), int(r[3]), int(r[4] or 1))]
            stmts.append((f'INSERT INTO "tblAcOpen" ("iLedgerID", "fOpenBal", "iOpenType", "iYearID", "iCompID") VALUES {ph}', args))
        for s_start in range(0, len(stmts), 25):
            turso.execute_batch([("BEGIN", None)] + stmts[s_start : s_start + 25] + [("COMMIT", None)])
    turso.execute_batch([
        ('CREATE INDEX IF NOT EXISTS "ix_tblAcOpen_0" ON "tblAcOpen" ("iLedgerID", "iYearID")', None),
    ])
    return len(rows)


def rebuild_stock_cache_from_mssql_turso(ms_conn: pyodbc.Connection, turso: TursoClient) -> int:
    """Compute exact product stock across ALL years from SQL Server and write to Turso tblProductStockCache."""
    ms_cur = ms_conn.cursor()
    ms_cur.execute(
        """
        SELECT iProductID, ROUND(CAST(SUM(qty) AS FLOAT), 2) AS fQty
        FROM (
            SELECT iProductID, COALESCE(fQty, 0) AS qty FROM tblOpening
            UNION ALL
            SELECT iProductID, 1.0 AS qty FROM tblChassis WHERE vChassisFrom = 'OS'
            UNION ALL
            SELECT iProductID, COALESCE(fQty, 0) FROM tblPurDetl
            UNION ALL
            SELECT iProductID, 1.0 FROM tblExchange
            UNION ALL
            SELECT pd.iProductID, COALESCE(pd.fQty, 0)
            FROM tblPChlnDetl pd INNER JOIN tblPChlnHead ph ON pd.iChlnID = ph.iChlnID WHERE ph.iChlnType = 0
            UNION ALL
            SELECT pd.iProductID, 1.0
            FROM tblPChlnDetl pd INNER JOIN tblPChlnHead ph ON pd.iChlnID = ph.iChlnID
            INNER JOIN tblChassis ch ON ph.iChlnID = ch.iChlnInID AND pd.iProductID = ch.iProductID
            WHERE ph.iChlnType = 1 AND ch.vChassisFrom = 'PC'
            UNION ALL
            SELECT iProductID, CASE WHEN iAdstType = 0 THEN COALESCE(fAdstQty, 0) ELSE -ABS(COALESCE(fAdstQty, 0)) END FROM tblAdstDetl
            UNION ALL
            SELECT iProductID, COALESCE(fQty, 0) FROM tblSaleReturnDetl
            UNION ALL
            SELECT iProductID, COALESCE(fQty, 0) FROM tblVSaleReturnDetl
            UNION ALL
            SELECT sd.iProductID, -COALESCE(sd.fQty, 0)
            FROM tblSaleDetl sd INNER JOIN tblSaleHead sh ON sd.iSaleID = sh.iSaleID WHERE COALESCE(sh.bIsCancelled, 0) = 0
            UNION ALL
            SELECT sd.iProductID, -COALESCE(sd.fQty, 0)
            FROM tblVSaleDetl sd INNER JOIN tblVSaleHead sh ON sd.iSaleID = sh.iSaleID WHERE COALESCE(sh.bIsCancelled, 0) = 0
            UNION ALL
            SELECT iProductID, -COALESCE(fQty, 0) FROM tblIssueDetl
            UNION ALL
            SELECT iProductID, -COALESCE(fQty, 0) FROM tblPurReturnDetl
            UNION ALL
            SELECT iProductID, -1.0 FROM tblVPurReturnDetl
            UNION ALL
            SELECT iProductID, -COALESCE(fBrkgQty, 0) FROM tblBrkgDetl
            UNION ALL
            SELECT iProductID, -COALESCE(fQty, 0) FROM tblExchangeAddOnRelation
        ) mov
        WHERE iProductID IS NOT NULL
        GROUP BY iProductID
        """
    )
    rows = ms_cur.fetchall()
    turso.execute_batch([
        ('DROP TABLE IF EXISTS "tblProductStockCache"', None),
        ('CREATE TABLE "tblProductStockCache" ("iProductID" BIGINT PRIMARY KEY, "fQty" DOUBLE PRECISION NOT NULL DEFAULT 0)', None),
    ])
    if rows:
        stmts: list[tuple[str, list[Any] | None]] = []
        for start in range(0, len(rows), 150):
            chunk = rows[start : start + 150]
            ph = ", ".join("(?, ?)" for _ in chunk)
            args = [val for r in chunk for val in (int(r[0]), float(r[1] or 0))]
            stmts.append((f'INSERT INTO "tblProductStockCache" ("iProductID", "fQty") VALUES {ph}', args))
        for s_start in range(0, len(stmts), 25):
            turso.execute_batch([("BEGIN", None)] + stmts[s_start : s_start + 25] + [("COMMIT", None)])

    turso.execute_batch([
        ('DROP TABLE IF EXISTS "tblSyncMeta"', None),
        ('CREATE TABLE "tblSyncMeta" ("vKey" VARCHAR(100) PRIMARY KEY, "vValue" VARCHAR(200))', None),
        ('INSERT INTO "tblSyncMeta" ("vKey", "vValue") VALUES (?, ?)', ["last_synced_at", time.strftime("%Y-%m-%d %H:%M:%S")]),
    ])
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync AUTOWHEEL SQL Server data to cloud DB (SQLite, PostgreSQL, or Turso)")
    parser.add_argument("--server", default=os.getenv("MSSQL_SERVER", "DESKTOP-PB9ND0A"))
    parser.add_argument("--database", default=os.getenv("MSSQL_DATABASE", "AUTOWHEEL"))
    parser.add_argument("--user", default=os.getenv("MSSQL_USER", "sa"))
    parser.add_argument("--password", default=os.getenv("MSSQL_PASSWORD", "123456"))
    parser.add_argument("--target", default="turso" if (TURSO_DATABASE_URL and TURSO_AUTH_TOKEN) else DATABASE_URL, help="SQLAlchemy URL or 'turso'")
    parser.add_argument("--turso-url", default=TURSO_DATABASE_URL)
    parser.add_argument("--turso-token", default=TURSO_AUTH_TOKEN)
    parser.add_argument("--year-id", type=int, default=0, help="Specific financial year ID to sync (0 = auto-detect current/latest)")
    parser.add_argument("--all-years", action="store_true", help="Sync all historical financial years instead of current year only")
    parser.add_argument(
        "--stonemagic",
        default=os.getenv("STONEMAGIC_EXE", r"F:\bhupendra backup 111024\CURSOR SOFTWARES AUTOWHEEL\StoneMagic.exe"),
    )
    args = parser.parse_args()

    t0 = time.time()
    print(f"Connecting to SQL Server {args.server} / {args.database}...")
    ms_conn = open_mssql_connection(args.server, args.database, args.user, args.password)

    active_year_id: int | None = None
    if not args.all_years:
        active_year_id = args.year_id if args.year_id > 0 else get_current_year_id(ms_conn)
        print(f"Sync Scope: Current Financial Year Only (iYearID = {active_year_id})")
    else:
        print("Sync Scope: ALL Financial Years")

    if args.target == "turso" or str(args.target).startswith("libsql://"):
        t_url = args.turso_url if args.target == "turso" else args.target
        if not t_url or not args.turso_token:
            raise SystemExit("TURSO_DATABASE_URL and TURSO_AUTH_TOKEN are required for Turso sync.")
        turso = TursoClient(t_url, args.turso_token)
        print(f"Target database: Turso ({t_url})")

        login_count = sync_logins_turso(ms_conn, turso, args.stonemagic)
        print(f"  [ok] tblLogin: {login_count} rows (passwords securely re-hashed with PBKDF2-SHA256)")

        for table_name, (cols, date_cols, idx_specs) in TABLE_SPECS.items():
            if active_year_id and table_name == "tblAcOpen":
                cnt = sync_carried_forward_ac_open_turso(ms_conn, turso, active_year_id)
                print(f"  [ok] tblAcOpen (carried-forward to FY {active_year_id}): {cnt} rows", flush=True)
                continue
            where_clause = get_year_where_clause(table_name, active_year_id)
            cnt = sync_table_turso(ms_conn, turso, table_name, cols, date_cols, idx_specs, where_clause=where_clause)
            print(f"  [ok] {table_name}: {cnt} rows", flush=True)

        if active_year_id:
            stock_cnt = rebuild_stock_cache_from_mssql_turso(ms_conn, turso)
        else:
            stock_cnt = rebuild_stock_cache_turso(turso)
        print(f"  [ok] tblProductStockCache: {stock_cnt} products")
    else:
        target_engine = create_db_engine(args.target)
        print(f"Target database: {args.target}")

        login_count = sync_logins(ms_conn, target_engine, args.stonemagic)
        print(f"  [ok] tblLogin: {login_count} rows (passwords securely re-hashed with PBKDF2-SHA256)")

        for table_name, (cols, date_cols, idx_specs) in TABLE_SPECS.items():
            cnt = sync_table(ms_conn, target_engine, table_name, cols, date_cols, idx_specs)
            print(f"  [ok] {table_name}: {cnt} rows", flush=True)

        stock_cnt = rebuild_stock_cache(target_engine)
        print(f"  [ok] tblProductStockCache: {stock_cnt} products")

    print(f"Sync completed in {time.time() - t0:.1f}s")
    ms_conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
