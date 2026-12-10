import trafilatura
import httpx
import socket
import ipaddress

from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, HttpUrl

def _validate_url(url: str) -> None:

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("Only HTTP and HTTPS URLs are allowed.")

        # Require a valid hostname
        hostname = parsed.hostname

        if not hostname:
            raise ValueError("Invalid URL hostname.")

        # Reject embedded credentials
        if parsed.username or parsed.password:
            raise ValueError("URLs containing credentials are not allowed.")

        # Resolve hostname
        addresses = socket.getaddrinfo(
            hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM
        )

        if not addresses:
            raise ValueError("Unable to resolve hostname.")

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])

            if not ip.is_global:
                raise ValueError(
                    "URLs targeting private or restricted IP addresses are not allowed."
                )

    except ValueError:
        raise

    except socket.gaierror:
        raise ValueError("Unable to resolve URL hostname.")

    except Exception:
        raise ValueError("Invalid URL.")


def extract_article(
    article_url: str,
    user_id: str,
) -> str:
    try:
        url = str(article_url)

        # Validate the URL and resolve its destination safely
        # before making an outbound request.
        _validate_url(url)

        with httpx.Client(
            timeout=15,
            follow_redirects=False,
            headers={
                "User-Agent": "Mingence/1.0"
            }
        ) as client:

            response = client.get(url)
            response.raise_for_status()

        html = response.text

        article = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=False,
            favor_precision=True
        )

        if not article:
            raise HTTPException(
                status_code=422,
                detail="Unable to extract readable article content."
            )

        return article

    except HTTPException:
        raise

    except Exception as error:
        print("Article extraction failed:", error)

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve article."
        )