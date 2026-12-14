"""Authenticated session for KRX Data Marketplace web BLD requests.

KRX's Data Marketplace started rejecting anonymous getJsonData.cmd requests
with HTTP 400 / LOGOUT. Credentials are read only from KRX_ID and KRX_PW
environment variables; never log or persist them.
"""
import os

import requests

LOGIN_PAGE = "https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001.cmd"
LOGIN_JSP = "https://data.krx.co.kr/contents/MDC/COMS/client/view/login.jsp?site=mdc"
LOGIN_URL = "https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001D1.cmd"
RESOURCE_BUNDLE_URL = (
    "https://data.krx.co.kr/comm/bldAttendant/executeForResourceBundle.cmd"
    "?baseName=krx.mdc.i18n.component&key=B128.bld"
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Origin": "https://data.krx.co.kr",
    "Accept": "application/json, text/javascript, */*; q=0.01",
}


def create_krx_authenticated_session(login_id=None, login_pw=None, session=None, timeout=20):
    """Create and authenticate one KRX web session; fail closed on login errors."""
    login_id = os.environ.get("KRX_ID", "") if login_id is None else login_id
    login_pw = os.environ.get("KRX_PW", "") if login_pw is None else login_pw
    if not login_id or not login_pw:
        raise RuntimeError("KRX_ID and KRX_PW secrets are required for KRX Data Marketplace login")

    client = session or requests.Session()
    client.headers.update(DEFAULT_HEADERS)

    # Establish KRX cookies and load the login page resources before POST.
    client.get(RESOURCE_BUNDLE_URL, timeout=timeout)
    client.get(LOGIN_PAGE, timeout=timeout)
    client.get(LOGIN_JSP, headers={"Referer": LOGIN_PAGE}, timeout=timeout)

    payload = {
        "mbrNm": "",
        "telNo": "",
        "di": "",
        "certType": "",
        "mbrId": login_id,
        "pw": login_pw,
    }
    response = client.post(
        LOGIN_URL,
        data=payload,
        headers={"Referer": LOGIN_PAGE},
        timeout=timeout,
    )
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError("KRX login endpoint returned a non-JSON response") from exc

    error_code = str(result.get("_error_code") or "")
    if error_code == "CD011":
        retry_payload = {**payload, "skipDup": "Y"}
        response = client.post(
            LOGIN_URL,
            data=retry_payload,
            headers={"Referer": LOGIN_PAGE},
            timeout=timeout,
        )
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise RuntimeError("KRX duplicate-session login retry returned non-JSON") from exc
        error_code = str(result.get("_error_code") or "")

    if error_code != "CD001":
        if error_code == "CD010":
            raise RuntimeError("KRX login requires a password change (CD010)")
        raise RuntimeError(f"KRX Data Marketplace login failed (error_code={error_code or 'missing'})")
    return client


def create_krx_session_or_anonymous(login_id=None, login_pw=None, session=None, timeout=20):
    """Try KRX login once; on failure return an anonymous session instead of raising.

    KRX announced that statistics screens are usable without login from 2026-12-25 and
    that member data without purchase history will be destroyed. The returned session
    carries jarvis_krx_mode = "authenticated" or "anonymous". Callers must still treat a
    LOGOUT response as a hard failure.
    """
    client = session or requests.Session()
    try:
        create_krx_authenticated_session(login_id, login_pw, session=client, timeout=timeout)
    except Exception as exc:
        reason = f"{type(exc).__name__}: {str(exc)[:200]}"
        cookies = getattr(client, "cookies", None)
        if cookies is not None:
            cookies.clear()
        client.headers.update(DEFAULT_HEADERS)
        client.jarvis_krx_mode = "anonymous"
        client.jarvis_krx_login_error = reason
        print(f"[KRX] login unavailable; continuing without login ({reason})", flush=True)
        return client
    client.jarvis_krx_mode = "authenticated"
    client.jarvis_krx_login_error = None
    return client
