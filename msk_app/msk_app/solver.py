"""
EPtrade (亿通) Platform Solver Module

Handles login, CAPTCHA solving, and API interactions for the EPtrade platform.
Uses requests-based HTTP client with Chrome 147 headers.
"""

# =============================================================================
# DNS PATCH — must be at very top, before any imports that may trigger network
# =============================================================================
import socket

_original_getaddrinfo = socket.getaddrinfo


def _patched_getaddrinfo(host, port, *args, **kwargs):
    if host in ("eptrade.cn", "www.eptrade.cn"):
        host = "180.167.29.28"
    elif host == "api.eptrade.cn":
        host = "180.167.29.39"
    return _original_getaddrinfo(host, port, *args, **kwargs)


socket.getaddrinfo = _patched_getaddrinfo

# =============================================================================
# Standard / third-party imports
# =============================================================================
import base64
import hashlib
import json
import random
import re
import time
from datetime import datetime
from urllib.parse import parse_qs, quote, unquote, urlparse

import cv2
import numpy as np
import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

try:
    import ddddocr
except ImportError:
    ddddocr = None

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# =============================================================================
# Constants
# =============================================================================
ENCRYPTED_PASS = "www.easipass.com"
MD5_PREFIX = "http://edi.easipass.com"
HOST = "https://u.eptrade.cn/userCenterServer"

DEFAULT_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-encoding": "gzip, deflate, br, zstd",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    "cache-control": "no-cache",
    "connection": "keep-alive",
    "pragma": "no-cache",
    "sec-ch-ua": '"Chromium";v="147", "Microsoft Edge";v="147", "Not;A=Brand";v="8"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.0"
    ),
}

CAPTCHA_HEADERS = {
    "Accept": "*/*",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "Pragma": "no-cache",
    "Referer": "https://www.eptrade.cn/",
    "Sec-Ch-Ua": '"Chromium";v="147", "Microsoft Edge";v="147", "Not;A=Brand";v="8"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.0 Edg/147.0.0.0"
    ),
}

# =============================================================================
# AES + MD5 helpers
# =============================================================================

def _aes_encrypt(plain: str, key: str = ENCRYPTED_PASS) -> str:
    """Encrypt *plain* with AES-ECB; return base-64 encoded ciphertext."""
    cipher = AES.new(key.encode("utf-8"), AES.MODE_ECB)
    padded = pad(plain.encode("utf-8"), AES.block_size)
    return base64.b64encode(cipher.encrypt(padded)).decode("utf-8")


def _md5_sign(params: dict, prefix: str = MD5_PREFIX, secret: str = ENCRYPTED_PASS) -> dict:
    """Add *sign* and *date* fields to *params* (mutates in-place) and return it."""
    params["date"] = str(int(time.time() * 1000))
    sorted_vals = [str(v) for _, v in sorted(params.items()) if v is not None]
    to_hash = prefix + "".join(sorted_vals) + params["date"]
    params["sign"] = hashlib.md5(to_hash.encode("utf-8")).hexdigest()
    return params


# =============================================================================
# Drag-track generation
# =============================================================================

def _generate_tracks(distance: int) -> list:
    """Generate human-like drag tracks for slider captcha."""
    tracks = []
    current = 0
    mid = distance * 3 / 4
    t = 0.0
    while current < distance:
        if current < mid:
            a = 4.0
        else:
            a = -3.0
        v0 = 0.5 if current < mid else 1.5
        t += 0.04
        v = v0 + a * t
        move = max(1, int(v * t))
        move = min(move, distance - current)
        current += move
        tracks.append(move)
    # Fine-tune remaining
    while sum(tracks) > distance:
        tracks[-1] -= 1
    while sum(tracks) < distance:
        tracks.append(1)
    # Add small back-and-forth to simulate human wobble
    if len(tracks) >= 3 and random.random() < 0.3:
        wobble = random.randint(1, 2)
        tracks[-2] -= wobble
        tracks.append(wobble)
    return tracks


# =============================================================================
# Solver class
# =============================================================================

class Solver:
    """EPtrade platform solver — login, CAPTCHA, and API wrapper."""

    def __init__(self, etp_username: str, etp_password: str):
        self.etp_username = etp_username
        self.etp_password = etp_password
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update(DEFAULT_HEADERS)
        self.cookies = {}
        self.access_token = None
        self.refresh_token = None
        self.cas_ticket = None
        self._ocr = None
        if ddddocr is not None:
            try:
                self._ocr = ddddocr.DdddOcr(show_ad=False)
            except Exception:
                self._ocr = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _update_cookies_from_session(self):
        """Sync requests session cookies into self.cookies dict."""
        self.cookies.update(self.session.cookies.get_dict())

    def _build_cookie_string(self) -> str:
        """Build a Cookie header value from self.cookies."""
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items() if v)

    def _make_captcha_cookies(self) -> dict:
        """Build the 6-cookie dict used by CAPTCHA endpoints."""
        base = {
            "showQrcode": "true",
            "showTranscarrierQrcode": "true",
            "ep-trade-token": self.access_token or "",
            "unReadCount": "0",
            "gateInFlag": "false",
        }
        # Pull JSESSIONID from session cookies if present
        jsession = self.session.cookies.get("JSESSIONID", "")
        if jsession:
            base["JSESSIONID"] = jsession
        return base

    # ------------------------------------------------------------------
    # CAPTCHA helpers
    # ------------------------------------------------------------------

    def _get_captcha_images(self) -> tuple:
        """
        Fetch background and slider images from CAPTCHA service.
        Returns (bg_image_bytes, slider_image_bytes) or (None, None).
        """
        ts = int(time.time() * 1000)
        url = f"https://api.eptrade.cn/v1/captcha/img/gen?type=0&_={ts}"
        cookies = self._make_captcha_cookies()
        resp = self.session.get(url, headers=CAPTCHA_HEADERS, cookies=cookies, timeout=30)
        if resp.status_code != 200:
            return None, None
        data = resp.json()
        if data.get("code") != 0:
            return None, None
        bg_b64 = data.get("data", {}).get("backgroundImage", "")
        slider_b64 = data.get("data", {}).get("sliderImage", "")
        if not bg_b64 or not slider_b64:
            return None, None
        bg_bytes = base64.b64decode(bg_b64)
        slider_bytes = base64.b64decode(slider_b64)
        self._update_cookies_from_session()
        return bg_bytes, slider_bytes

    def _detect_gap(self, bg_bytes: bytes, slider_bytes: bytes) -> int:
        """
        Detect the gap position in the background image.
        Uses multiple methods: ddddocr detection, edge detection, template matching, color difference.
        Returns the x-coordinate of the gap.
        """
        # Decode images
        bg_arr = cv2.imdecode(np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_COLOR)
        slider_arr = cv2.imdecode(np.frombuffer(slider_bytes, np.uint8), cv2.IMREAD_UNCHANGED)

        if bg_arr is None or slider_arr is None:
            return 0

        bg_gray = cv2.cvtColor(bg_arr, cv2.COLOR_BGR2GRAY)
        slider_gray = cv2.cvtColor(slider_arr, cv2.COLOR_BGR2GRAY) if slider_arr.shape[-1] == 3 else slider_arr

        positions = []

        # Method 1: Template matching
        result = cv2.matchTemplate(bg_gray, slider_gray, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        if max_val > 0.3:
            positions.append(max_loc[0])

        # Method 2: Edge detection on background
        edges = cv2.Canny(bg_gray, 50, 150)
        # Look for vertical edge clusters
        h, w = edges.shape
        col_sums = edges.sum(axis=0)
        # Find peaks in edge density (skip first 10% of image)
        start_idx = int(w * 0.1)
        peak_idx = start_idx + int(np.argmax(col_sums[start_idx: int(w * 0.85)]))
        if peak_idx > start_idx:
            positions.append(peak_idx)

        # Method 3: Color difference — slider area often has distinct color
        # Compare left half vs right half color patterns
        bg_hsv = cv2.cvtColor(bg_arr, cv2.COLOR_BGR2HSV)
        # Look for dark rectangular region (the gap/shadow)
        for method in [cv2.TM_SQDIFF_NORMED, cv2.TM_CCOEFF_NORMED]:
            res = cv2.matchTemplate(bg_gray, slider_gray, method)
            if method == cv2.TM_SQDIFF_NORMED:
                _, _, min_loc, _ = cv2.minMaxLoc(res)
                match_x = min_loc[0]
            else:
                _, _, _, max_loc = cv2.minMaxLoc(res)
                match_x = max_loc[0]
            if 0 < match_x < w * 0.9:
                positions.append(match_x)

        # Method 4: If ddddocr is available, use its detection
        if self._ocr is not None:
            try:
                # Try to use ddddocr slider detection
                det = ddddocr.DdddOcr(show_ad=False, det=True)
                # ddddocr expects file-like or path; try byte arrays
                slider_pos = det.detection(bg_bytes)
                if slider_pos and len(slider_pos) > 0:
                    # Take the first detected rectangle's center x
                    x1, y1, x2, y2 = slider_pos[0]
                    positions.append((x1 + x2) // 2)
            except Exception:
                pass

        # Filter and select best position
        if not positions:
            return 0

        # Remove outliers and take median
        positions = sorted([p for p in positions if p > 0])
        if not positions:
            return 0

        # Use median, clamp to reasonable range
        gap_x = int(np.median(positions))
        gap_x = max(0, min(gap_x, w - 10))
        return gap_x

    def _verify_captcha(self, tracks: list, valid_token: str = "") -> dict:
        """Submit CAPTCHA verification with drag tracks."""
        url = "https://api.eptrade.cn/v1/captcha/img/check"
        bg_width = 320  # Standard background width
        slider_width = 40  # Standard slider width
        total_distance = sum(tracks)
        payload = {
            "bgImageWidth": bg_width,
            "bgImageHeight": 160,
            "sliderImageWidth": slider_width,
            "sliderImageHeight": 160,
            "startX": 0,
            "startY": 0,
            "moveX": total_distance,
            "moveY": random.randint(-2, 2),
            "trackList": [
                {
                    "x": sum(tracks[:i+1]),
                    "y": random.randint(-1, 1),
                    "t": int(20 + i * 25 + random.randint(0, 10)),
                }
                for i in range(len(tracks))
            ],
            "validToken": valid_token,
        }
        cookies = self._make_captcha_cookies()
        resp = self.session.post(
            url, json=payload, headers=CAPTCHA_HEADERS, cookies=cookies, timeout=30
        )
        self._update_cookies_from_session()
        return resp.json() if resp.status_code == 200 else {}

    def _solve_slider_captcha(self) -> str:
        """
        Full slider CAPTCHA solving pipeline.
        Returns validToken string on success, empty string on failure.
        """
        bg_bytes, slider_bytes = self._get_captcha_images()
        if not bg_bytes or not slider_bytes:
            return ""

        gap_x = self._detect_gap(bg_bytes, slider_bytes)
        if gap_x <= 0:
            return ""

        tracks = _generate_tracks(gap_x)
        result = self._verify_captcha(tracks)

        if result.get("code") == 0 and result.get("data", {}).get("success"):
            return result.get("data", {}).get("validToken", "")
        return ""

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def login(self) -> bool:
        """
        Full login with slider CAPTCHA solving.
        Max 10 retries. Returns True on success, False on failure.
        """
        # Pre-warm session: hit the login page to get initial cookies
        try:
            self.session.get("https://www.eptrade.cn/login.html", timeout=30)
            self._update_cookies_from_session()
        except Exception:
            pass

        for attempt in range(1, 11):
            try:
                # Step 1: Solve CAPTCHA
                captcha_token = self._solve_slider_captcha()
                if not captcha_token:
                    time.sleep(0.5 + random.random())
                    continue

                # Step 2: Encrypt password
                encrypted_pwd = _aes_encrypt(self.etp_password)

                # Step 3: Build login payload with MD5 sign
                login_params = {
                    "username": self.etp_username,
                    "password": encrypted_pwd,
                    "captchaVal": captcha_token,
                    "type": "PASS",
                }
                login_params = _md5_sign(login_params)

                # Step 4: Submit login
                login_url = f"{HOST}/auth/login"
                headers = dict(DEFAULT_HEADERS)
                headers["content-type"] = "application/json"
                headers["origin"] = "https://www.eptrade.cn"
                headers["referer"] = "https://www.eptrade.cn/"

                resp = self.session.post(
                    login_url, json=login_params, headers=headers, timeout=30
                )
                self._update_cookies_from_session()

                if resp.status_code != 200:
                    time.sleep(0.5 + random.random())
                    continue

                data = resp.json()
                if data.get("code") != 0:
                    time.sleep(0.5 + random.random())
                    continue

                token_data = data.get("data", {})
                self.access_token = token_data.get("accessToken", "")
                self.refresh_token = token_data.get("refreshToken", "")

                if self.access_token:
                    self.session.headers.update(
                        {"Authorization": f"Bearer {self.access_token}"}
                    )
                    return True

            except Exception:
                time.sleep(0.5 + random.random())
                continue

        return False

    # ------------------------------------------------------------------
    # CAS ticket
    # ------------------------------------------------------------------

    def get_cas_ticket(self) -> str:
        """
        Obtain CAS ticket via dashboard → eir2 SSO flow.
        Returns the CAS ticket string, or empty string on failure.
        """
        try:
            # Step 1: Visit dashboard to trigger SSO redirect
            dash_headers = {
                **DEFAULT_HEADERS,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.eptrade.cn/",
            }
            resp = self.session.get(
                "https://www.eptrade.cn/web/index.html#/dashboard",
                headers=dash_headers,
                allow_redirects=True,
                timeout=30,
            )
            self._update_cookies_from_session()

            # Step 2: Follow redirects to extract CAS ticket from URL
            final_url = resp.url
            parsed = urlparse(final_url)
            query_params = parse_qs(parsed.query)

            ticket = query_params.get("ticket", [""])[0]
            if ticket:
                self.cas_ticket = ticket
                return ticket

            # Step 3: If no ticket in URL, try extracting from response body
            body = resp.text
            ticket_match = re.search(r'ticket=([^"\'\s&]+)', body)
            if ticket_match:
                self.cas_ticket = ticket_match.group(1)
                return self.cas_ticket

            # Step 4: Alternative — look for CAS login URL pattern
            cas_match = re.search(r'https://[^"\']+cas[^"\']+ticket=([^"\'\s&]+)', body)
            if cas_match:
                self.cas_ticket = cas_match.group(1)
                return self.cas_ticket

            # Step 5: Try eir2 direct SSO
            sso_headers = {
                **DEFAULT_HEADERS,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.eptrade.cn/web/index.html",
            }
            sso_resp = self.session.get(
                "https://eir2.eptrade.cn/sso/cas/login",
                headers=sso_headers,
                allow_redirects=True,
                timeout=30,
            )
            self._update_cookies_from_session()

            sso_url = sso_resp.url
            parsed_sso = urlparse(sso_url)
            sso_params = parse_qs(parsed_sso.query)
            ticket = sso_params.get("ticket", [""])[0]
            if ticket:
                self.cas_ticket = ticket
                return ticket

            # Check body for ticket
            sso_body = sso_resp.text
            ticket_match = re.search(r'ticket=([^"\'\s&]+)', sso_body)
            if ticket_match:
                self.cas_ticket = ticket_match.group(1)
                return self.cas_ticket

        except Exception:
            pass

        return ""

    # ------------------------------------------------------------------
    # API methods
    # ------------------------------------------------------------------

    def call_operate(self, booking_no: str) -> dict:
        """
        GET operate.do for a booking number.
        Extract billId from HTML `var model = {...}` and container info (ctnItems).
        Returns dict with billId, model data, and ctnItems.
        """
        url = (
            f"https://eir2.eptrade.cn/priority/operate.do?"
            f"bookingNo={quote(booking_no)}"
        )
        headers = {
            **DEFAULT_HEADERS,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;"
                "q=0.9,*/*;q=0.8"
            ),
            "Referer": "https://eir2.eptrade.cn/",
        }

        try:
            resp = self.session.get(url, headers=headers, timeout=30)
            self._update_cookies_from_session()

            if resp.status_code != 200:
                return {"success": False, "error": f"HTTP {resp.status_code}"}

            html = resp.text

            # Extract var model = {...}
            model_match = re.search(
                r'var\s+model\s*=\s*({.+?});', html, re.DOTALL
            )
            if not model_match:
                return {"success": False, "error": "Model not found in HTML"}

            try:
                model_json = json.loads(model_match.group(1))
            except json.JSONDecodeError:
                # Try more lenient extraction
                model_str = model_match.group(1)
                # Fix single quotes if any
                model_str = model_str.replace("'", '"')
                try:
                    model_json = json.loads(model_str)
                except json.JSONDecodeError:
                    return {"success": False, "error": "Cannot parse model JSON"}

            bill_id = str(model_json.get("billId", ""))
            ctn_items = model_json.get("ctnItems", model_json.get("containerItems", []))

            return {
                "success": True,
                "billId": bill_id,
                "bookingNo": booking_no,
                "model": model_json,
                "ctnItems": ctn_items if isinstance(ctn_items, list) else [],
            }

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def call_find_bill_info(self, bill_id: str, booking_no: str) -> dict:
        """POST findBillInfo.do — retrieve detailed bill information."""
        url = "https://eir2.eptrade.cn/priority/findBillInfo.do"
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://eir2.eptrade.cn",
            "Referer": "https://eir2.eptrade.cn/priority/operate.do",
            "X-Requested-With": "XMLHttpRequest",
        }
        payload = {"billId": bill_id, "bookingNo": booking_no}

        try:
            resp = self.session.post(url, data=payload, headers=headers, timeout=30)
            self._update_cookies_from_session()

            if resp.status_code == 200:
                try:
                    return resp.json()
                except Exception:
                    return {"success": False, "raw": resp.text}
            return {"success": False, "error": f"HTTP {resp.status_code}"}

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def call_find_successful_applied_ctnrs(self, bill_id: str, booking_no: str) -> dict:
        """POST findSuccessfulAppliedCtnrs.do — get successfully applied containers."""
        url = "https://eir2.eptrade.cn/priority/findSuccessfulAppliedCtnrs.do"
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://eir2.eptrade.cn",
            "Referer": "https://eir2.eptrade.cn/priority/operate.do",
            "X-Requested-With": "XMLHttpRequest",
        }
        payload = {"billId": bill_id, "bookingNo": booking_no}

        try:
            resp = self.session.post(url, data=payload, headers=headers, timeout=30)
            self._update_cookies_from_session()

            if resp.status_code == 200:
                try:
                    return resp.json()
                except Exception:
                    return {"success": False, "raw": resp.text}
            return {"success": False, "error": f"HTTP {resp.status_code}"}

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def call_find_applies(self, bill_id: str, booking_no: str) -> dict:
        """POST findApplies.do — retrieve existing applications."""
        url = "https://eir2.eptrade.cn/priority/findApplies.do"
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://eir2.eptrade.cn",
            "Referer": "https://eir2.eptrade.cn/priority/operate.do",
            "X-Requested-With": "XMLHttpRequest",
        }
        payload = {"billId": bill_id, "bookingNo": booking_no}

        try:
            resp = self.session.post(url, data=payload, headers=headers, timeout=30)
            self._update_cookies_from_session()

            if resp.status_code == 200:
                try:
                    return resp.json()
                except Exception:
                    return {"success": False, "raw": resp.text}
            return {"success": False, "error": f"HTTP {resp.status_code}"}

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def call_apply(self, bill_id: str, items: list, booking_no: str) -> dict:
        """
        POST apply.do — submit container application.
        *items* is a list of container item dicts.
        Returns API response dict.
        """
        url = "https://eir2.eptrade.cn/priority/apply.do"
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://eir2.eptrade.cn",
            "Referer": "https://eir2.eptrade.cn/priority/operate.do",
            "X-Requested-With": "XMLHttpRequest",
        }

        # Build payload
        payload = {
            "billId": bill_id,
            "bookingNo": booking_no,
            "items": json.dumps(items) if isinstance(items, list) else items,
        }

        try:
            resp = self.session.post(url, data=payload, headers=headers, timeout=30)
            self._update_cookies_from_session()

            if resp.status_code == 200:
                try:
                    return resp.json()
                except Exception:
                    return {"success": False, "raw": resp.text}
            return {"success": False, "error": f"HTTP {resp.status_code}"}

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def check_login_status(self) -> bool:
        """
        Lightweight check to determine if the session is still logged in.
        Uses a minimal API call that should succeed only when authenticated.
        """
        try:
            url = f"{HOST}/auth/check"
            resp = self.session.get(url, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("code") == 0
        except Exception:
            pass

        # Fallback: try checking if access_token is still present and not expired
        if not self.access_token:
            return False

        # Try a lightweight API call on eir2
        try:
            resp = self.session.get(
                "https://eir2.eptrade.cn/priority/operate.do?bookingNo=test",
                timeout=15,
            )
            # If we get redirected to login page, we're not logged in
            if "login" in resp.url.lower():
                return False
            return resp.status_code == 200
        except Exception:
            pass

        return False
