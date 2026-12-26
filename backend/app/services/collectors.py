from datetime import date, datetime
import html as html_lib
import ipaddress
import json
import logging
import re
import socket
import time
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

import httpx

from app.core.config import settings

logger = logging.getLogger("eduscholar.collectors")

_TAG_RE = re.compile(r"<[^>]+>")
_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.S)
_WS_RE = re.compile(r"\s+")
_DDMMYYYY_RE = re.compile(r"\b(\d{2})-(\d{2})-(\d{4})\b")
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_CAPTCHA_HINTS = ("recaptcha", "hcaptcha", "cf-turnstile", "verify you are human")


class CollectorError(Exception):
    """Controlled collector failure (network, policy, robots, invalid format)."""

    def __init__(self, message: str, *, blocked_by_policy: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.blocked_by_policy = blocked_by_policy


def validate_public_fetch_url(url: str) -> str:
    """
    SSRF guard for outbound collector requests:
    - Only http:// or https://
    - No embedded credentials
    - Rejects localhost, loopback, link-local, multicast, reserved, and private IPs
    """
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise CollectorError("Collector URL must be a valid http:// or https:// URL", blocked_by_policy=True)
    if parsed.username or parsed.password:
        raise CollectorError("Collector URL must not contain embedded credentials", blocked_by_policy=True)

    host = parsed.hostname.lower().strip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise CollectorError("Collector refused to access local hostname", blocked_by_policy=True)

    # Literal IP check
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise CollectorError("Collector refused to access non-public IP address", blocked_by_policy=True)
    except ValueError:
        # Resolve DNS to verify target does not point to internal networks
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror:
            raise CollectorError(f"Could not resolve hostname: {host}") from None
        for info in infos:
            addr = info[4][0]
            try:
                ip = ipaddress.ip_address(addr)
                if (
                    ip.is_private
                    or ip.is_loopback
                    or ip.is_link_local
                    or ip.is_multicast
                    or ip.is_reserved
                    or ip.is_unspecified
                ):
                    raise CollectorError("Collector refused to connect to non-public address", blocked_by_policy=True)
            except ValueError:
                continue

    return cleaned


def _strip_html(raw: str) -> str:
    return _WS_RE.sub(" ", html_lib.unescape(_TAG_RE.sub(" ", raw or ""))).strip()


def _parse_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    text = str(raw).strip()
    if not text:
        return None
    m_iso = _ISO_DATE_RE.search(text)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None
    m_in = _DDMMYYYY_RE.search(text)
    if m_in:
        try:
            return date(int(m_in.group(3)), int(m_in.group(2)), int(m_in.group(1)))
        except ValueError:
            return None
    return None


def _parse_amount(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if raw >= 0 else None
    cleaned = re.sub(r"[^\d.]", "", str(raw))
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        return val if val >= 0 else None
    except ValueError:
        return None


def _safe_http_get(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    skip_ssrf_check: bool = False,
) -> httpx.Response:
    if not skip_ssrf_check:
        validate_public_fetch_url(url)

    with client.stream("GET", url) as resp:
        content_len = resp.headers.get("content-length")
        if content_len and content_len.isdigit() and int(content_len) > max_bytes:
            raise CollectorError(
                f"Remote response exceeded size limit ({max_bytes} bytes)"
            )
        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_bytes():
            total += len(chunk)
            if total > max_bytes:
                raise CollectorError(
                    f"Remote response exceeded size limit ({max_bytes} bytes)"
                )
            chunks.append(chunk)
        body = b"".join(chunks)

    return httpx.Response(
        status_code=resp.status_code,
        headers=resp.headers,
        content=body,
        request=resp.request,
    )


def _check_robots_allowed(
    client: httpx.Client,
    target_url: str,
    *,
    user_agent: str,
    max_bytes: int,
    skip_ssrf_check: bool = False,
) -> bool:
    parsed = urlparse(target_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        r = _safe_http_get(
            client,
            robots_url,
            max_bytes=min(max_bytes, 256 * 1024),
            skip_ssrf_check=skip_ssrf_check,
        )
    except CollectorError:
        return True
    except httpx.RequestError:
        return True

    if r.status_code in (404, 410):
        return True
    if r.status_code >= 400:
        return True
    ct = (r.headers.get("content-type") or "").lower()
    if "text/plain" not in ct and "<html" in r.text[:200].lower():
        return True

    parser = RobotFileParser()
    parser.parse(r.text.splitlines())
    return parser.can_fetch(user_agent, target_url)


def _detect_captcha_or_block(resp: httpx.Response) -> None:
    if resp.status_code in (401, 403):
        raise CollectorError(
            f"Source denied automated access (HTTP {resp.status_code}). Use manual/CSV import.",
            blocked_by_policy=True,
        )
    if resp.status_code == 429:
        raise CollectorError("Source rate limit reached (HTTP 429). Retry later.")
    if resp.status_code >= 400:
        raise CollectorError(f"Source returned HTTP {resp.status_code}.")

    head_lower = resp.text[:8000].lower()
    if any(hint in head_lower for hint in _CAPTCHA_HINTS):
        raise CollectorError(
            "Source appears gated by CAPTCHA/anti-bot verification. Stopping safely; use manual/CSV import.",
            blocked_by_policy=True,
        )


def parse_official_api_json(data: Any, *, source_url: str, source_name: str) -> list[dict[str, Any]]:
    items: list[Any]
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = (
            data.get("items")
            or data.get("scholarships")
            or data.get("records")
            or data.get("data")
            or []
        )
        if not isinstance(items, list):
            raise CollectorError("Official API JSON did not return a list of scholarship records")
    else:
        raise CollectorError("Official API returned unexpected JSON structure")

    records: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or raw.get("name") or "").strip()
        if not title:
            continue
        req_docs = raw.get("required_documents")
        if isinstance(req_docs, str):
            req_docs = [d.strip() for d in req_docs.split(";") if d.strip()]
        elif not isinstance(req_docs, list):
            req_docs = None

        records.append(
            {
                "external_id": str(raw.get("id") or raw.get("external_id") or "").strip() or None,
                "title": title,
                "provider": (str(raw.get("provider") or raw.get("organization") or source_name).strip() or None),
                "description": (str(raw.get("description") or raw.get("summary") or "").strip() or None),
                "amount": _parse_amount(raw.get("amount")),
                "category": (str(raw.get("category")).strip() if raw.get("category") else None),
                "education_level": (
                    str(raw.get("education_level")).strip() if raw.get("education_level") else None
                ),
                "state": (str(raw.get("state")).strip() if raw.get("state") else None),
                "official_url": (str(raw.get("official_url") or raw.get("url") or source_url).strip() or None),
                "application_url": (
                    str(raw.get("application_url") or raw.get("apply_url")).strip()
                    if (raw.get("application_url") or raw.get("apply_url"))
                    else None
                ),
                "application_start_date": _parse_date(raw.get("application_start_date")),
                "application_deadline": _parse_date(raw.get("application_deadline") or raw.get("deadline")),
                "required_documents": req_docs,
                "application_instructions": (
                    str(raw.get("application_instructions")).strip()
                    if raw.get("application_instructions")
                    else None
                ),
                "eligibility_criteria": (
                    raw.get("eligibility_criteria")
                    if isinstance(raw.get("eligibility_criteria"), dict)
                    else None
                ),
            }
        )
    return records


def parse_rss_or_atom(xml_text: str, *, source_url: str, source_name: str) -> list[dict[str, Any]]:
    # Guard against XML entity expansion (XXE / billion laughs) without extra deps
    upper_head = xml_text[:2000].upper()
    if "<!DOCTYPE" in upper_head or "<!ENTITY" in upper_head:
        raise CollectorError("Feed rejected: DTD/ENTITY declarations are disallowed for security")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        raise CollectorError("Invalid RSS/Atom XML payload") from None

    records: list[dict[str, Any]] = []
    # RSS 2.0 <item>
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        link = (item.findtext("link") or source_url).strip()
        desc = _strip_html(item.findtext("description") or "")
        guid = (item.findtext("guid") or link).strip()
        records.append(
            {
                "external_id": guid or None,
                "title": title,
                "provider": source_name,
                "description": desc or None,
                "amount": None,
                "official_url": link or source_url,
                "application_start_date": None,
                "application_deadline": _parse_date(desc),
            }
        )

    if records:
        return records

    # Atom <entry>
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
    for entry in entries:
        title_el = entry.find("atom:title", ns)
        if title_el is None:
            title_el = entry.find("title")
        title = (title_el.text or "").strip() if title_el is not None else ""
        if not title:
            continue

        link_el = entry.find("atom:link", ns)
        if link_el is None:
            link_el = entry.find("link")
        link = (link_el.attrib.get("href") if link_el is not None else "") or source_url

        sum_el = entry.find("atom:summary", ns)
        if sum_el is None:
            sum_el = entry.find("summary")
        desc = _strip_html(sum_el.text or "") if sum_el is not None else ""

        id_el = entry.find("atom:id", ns)
        if id_el is None:
            id_el = entry.find("id")
        ext_id = (id_el.text or "").strip() if id_el is not None else link

        records.append(
            {
                "external_id": ext_id or None,
                "title": title,
                "provider": source_name,
                "description": desc or None,
                "amount": None,
                "official_url": link.strip() or source_url,
                "application_start_date": None,
                "application_deadline": _parse_date(desc),
            }
        )

    return records


def parse_nsp_all_scholarships_html(
    html_text: str,
    *,
    base_url: str,
) -> list[dict[str, Any]]:
    """
    Parse public scholarship cards from National Scholarship Portal (All-Scholarships page).
    Extracts only facts explicitly present in the HTML (title, provider, open/close dates,
    official guideline/FAQ PDF links). Never fabricates amounts or eligibility rules.
    """
    blocks = re.split(r'<div\s+class="row\s+mb-4\s+border-1\s+border-bottom">', html_text)
    records: list[dict[str, Any]] = []

    for block in blocks[1:]:
        h6_matches = re.findall(r"<h6[^>]*>(.*?)</h6>", block, re.I | re.S)
        if not h6_matches:
            continue
        title = _strip_html(h6_matches[0])
        if not title or title.lower().startswith("academic year") or len(title) < 5:
            continue

        provider = None
        if len(h6_matches) > 1:
            prov_text = _strip_html(h6_matches[1])
            if prov_text.lower().startswith("by "):
                provider = prov_text[3:].strip()
        if not provider:
            for cmt in _COMMENT_RE.findall(block):
                cmt_text = _strip_html(cmt)
                if cmt_text.lower().startswith("by "):
                    provider = cmt_text[3:].strip()
                    break

        plain = _strip_html(block)
        m_start = re.search(r"Scheme\s+Open\s+from\s*:\s*(\d{2}-\d{2}-\d{4})", plain, re.I)
        m_end = re.search(
            r"Student\s+Application\s+Open\s+till\s*:\s*(\d{2}-\d{2}-\d{4})", plain, re.I
        )

        pdf_links = re.findall(
            r'<a[^>]+href=["\']([^"\']+\.pdf)["\'][^>]*>(.*?)</a>', block, re.I | re.S
        )
        spec_url = None
        faq_url = None
        for href, label in pdf_links:
            full_href = urljoin(base_url, href.strip())
            lbl = _strip_html(label).lower()
            if "spec" in lbl or "guideline" in lbl:
                spec_url = full_href
            elif "faq" in lbl:
                faq_url = full_href
            elif spec_url is None:
                spec_url = full_href

        desc_parts = [f"Public scheme listing collected from {base_url}."]
        if provider:
            desc_parts.append(f"Administered by {provider}.")
        if faq_url:
            desc_parts.append(f"Official FAQ PDF: {faq_url}")

        records.append(
            {
                "external_id": spec_url or title.casefold(),
                "title": title[:240],
                "provider": provider or "National Scholarship Portal",
                "description": " ".join(desc_parts),
                "amount": None,
                "official_url": spec_url or base_url,
                "faq_url": faq_url,
                "application_start_date": _parse_date(m_start.group(1)) if m_start else None,
                "application_deadline": _parse_date(m_end.group(1)) if m_end else None,
            }
        )

    return records


def parse_json_ld_html(html_text: str, *, base_url: str, source_name: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for raw_json in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text,
        re.I | re.S,
    ):
        try:
            payload = json.loads(raw_json.strip())
        except ValueError:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for obj in items:
            if not isinstance(obj, dict):
                continue
            obj_type = str(obj.get("@type") or "").lower()
            if "grant" not in obj_type and "scholarship" not in obj_type and "financialproduct" not in obj_type:
                continue
            title = str(obj.get("name") or "").strip()
            if not title:
                continue
            provider_raw = obj.get("provider") or obj.get("funder") or source_name
            provider = (
                provider_raw.get("name")
                if isinstance(provider_raw, dict)
                else str(provider_raw)
            )
            records.append(
                {
                    "external_id": str(obj.get("@id") or obj.get("url") or title).strip(),
                    "title": title[:240],
                    "provider": (provider or source_name).strip(),
                    "description": str(obj.get("description") or "").strip() or None,
                    "amount": None,
                    "official_url": urljoin(base_url, str(obj.get("url") or base_url)),
                    "application_start_date": None,
                    "application_deadline": _parse_date(obj.get("expires")),
                }
            )
    return records


def fetch_source_records(
    source: dict,
    *,
    transport: httpx.BaseTransport | None = None,
    skip_ssrf_check: bool = False,
) -> list[dict[str, Any]]:
    """
    Fetch and extract raw normalized scholarship candidates for one registered source.
    Enforces robots.txt, SSRF protection, timeouts, size limits, and polite rate limiting.
    """
    method = source.get("collection_method") or "MANUAL_IMPORT"
    if method == "MANUAL_IMPORT":
        raise CollectorError("MANUAL_IMPORT sources do not run automated collection.", blocked_by_policy=True)

    url = (source.get("official_url") or "").strip()
    source_name = source.get("name") or "Official Source"
    timeout = httpx.Timeout(
        connect=min(8.0, settings.COLLECTION_HTTP_TIMEOUT_SECONDS),
        read=settings.COLLECTION_HTTP_TIMEOUT_SECONDS,
        write=10.0,
        pool=5.0,
    )
    headers = {"User-Agent": settings.COLLECTION_USER_AGENT}
    max_bytes = settings.COLLECTION_MAX_RESPONSE_BYTES

    with httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers=headers,
        transport=transport,
    ) as client:
        if method == "PERMITTED_WEBSITE_MONITORING":
            if not _check_robots_allowed(
                client,
                url,
                user_agent=settings.COLLECTION_USER_AGENT,
                max_bytes=max_bytes,
                skip_ssrf_check=skip_ssrf_check,
            ):
                raise CollectorError(
                    "Blocked by target site's robots.txt policy. Use manual/CSV import.",
                    blocked_by_policy=True,
                )

        if settings.COLLECTION_RATE_LIMIT_SECONDS > 0 and transport is None:
            time.sleep(min(settings.COLLECTION_RATE_LIMIT_SECONDS, 2.0))

        try:
            resp = _safe_http_get(
                client,
                url,
                max_bytes=max_bytes,
                skip_ssrf_check=skip_ssrf_check,
            )
        except httpx.TimeoutException:
            raise CollectorError("Source request timed out.") from None
        except httpx.RequestError as exc:
            raise CollectorError(f"Network error contacting source ({type(exc).__name__}).") from None

        _detect_captcha_or_block(resp)

        if method == "OFFICIAL_API":
            try:
                data = resp.json()
            except ValueError:
                raise CollectorError("OFFICIAL_API source did not return valid JSON.") from None
            return parse_official_api_json(data, source_url=url, source_name=source_name)

        if method == "RSS":
            return parse_rss_or_atom(resp.text, source_url=url, source_name=source_name)

        if method == "PERMITTED_WEBSITE_MONITORING":
            parsed_host = (urlparse(url).hostname or "").lower()
            if "scholarships.gov.in" in parsed_host:
                nsp_records = parse_nsp_all_scholarships_html(resp.text, base_url=url)
                if nsp_records:
                    return nsp_records
            return parse_json_ld_html(resp.text, base_url=url, source_name=source_name)

        raise CollectorError(f"Unsupported collection method: {method}", blocked_by_policy=True)
