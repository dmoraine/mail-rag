"""CDP browser implementation using Brave."""

import asyncio
import base64
import json
import os
import urllib.request
import urllib.error
from typing import List, Optional

import websockets

from .base import BaseBrowser, BrowserSession


class CDPBrowser(BaseBrowser):
    """Browser implementation using Chrome DevTools Protocol (CDP)."""

    def __init__(self, cdp_url: str = "ws://127.0.0.1:9222/devtools/page/1C869D3D588DF2F64240BE6780AC8C10"):
        self.cdp_url = cdp_url
        self._ws = None
        self._connected = False
        self._session_id = None

    async def connect(self) -> BrowserSession:
        """Connect to CDP browser."""
        if self._connected:
            return self._get_current_session()

        try:
            self._ws = await websockets.connect(self.cdp_url)
            self._connected = True

            # Get browser title to verify connection
            result = await self._evaluate("document.title")
            if not result:
                self._connected = False
                raise ConnectionError("Failed to connect to browser")

            return BrowserSession(
                url="https://outlook.cloud.microsoft",
                is_authenticated=True,
                last_activity=str(result)
            )
        except Exception as e:
            self._connected = False
            raise ConnectionError(f"Failed to connect to CDP browser: {e}")

    async def disconnect(self):
        """Disconnect from CDP browser."""
        if self._ws:
            await self._ws.close()
        self._connected = False
        self._ws = None

    async def list_emails(self) -> List[dict]:
        """List emails from the inbox."""
        if not self._connected:
            await self.connect()

        emails = []
        result = await self._evaluate("""
            (function() {
                var items = [];
                // Look for email items in the inbox
                var rows = document.querySelectorAll('li[data-entity-id], [data-testid="emailRow"], a[href*="/mail/"]');
                for (var i = 0; i < rows.length; i++) {
                    var el = rows[i];
                    var text = (el.textContent || '').trim();
                    if (text.length > 5) {
                        var href = el.getAttribute('href') || '';
                        items.push({
                            href: href,
                            text: text.substring(0, 200),
                            id: el.getAttribute('data-entity-id') || el.getAttribute('data-id') || ''
                        });
                    }
                }
                return JSON.stringify(items);
            })()
        """)

        if result:
            try:
                emails = json.loads(result)
            except json.JSONDecodeError:
                pass

        return emails

    async def read_email(self, index: int) -> Optional[dict]:
        """Read email by index (0-based)."""
        if not self._connected:
            await self.connect()

        # Click on the email to open it
        click_result = await self._evaluate(f"""
            (function() {{
                var rows = document.querySelectorAll('li[data-entity-id], [data-testid="emailRow"], a[href*="/mail/"]');
                if (index >= rows.length) return null;
                var el = rows[index];
                el.click();
                return el.getAttribute('data-entity-id') || el.getAttribute('href') || '';
            }})()
        """.replace("index", str(index)))

        if not click_result:
            return None

        # Wait for email to load
        await asyncio.sleep(2)

        # Get email body
        body = await self._evaluate("""
            (function() {
                var body = document.querySelector('[data-testid="emailBody"]');
                if (!body) body = document.querySelector('.email-body-content');
                if (!body) body = document.querySelector('[role="main"] .message-content');
                if (body) {
                    return body.innerText;
                }
                // Fallback: get the main content area
                var main = document.querySelector('[role="main"]');
                if (main) return main.innerText.substring(0, 10000);
                return 'no body found';
            })()
        """)

        if not body:
            return None

        # Get attachments
        attachments = await self.get_attachments()

        return {
            "body": body,
            "attachments": attachments,
            "email_id": click_result
        }

    async def get_attachments(self) -> List[dict]:
        """Get attachment links from currently open email."""
        if not self._connected:
            await self.connect()

        result = await self._evaluate("""
            (function() {
                var attachments = [];
                var links = document.querySelectorAll('a');
                for (var i = 0; i < links.length; i++) {
                    var a = links[i];
                    var href = a.getAttribute('href') || '';
                    var text = (a.textContent || '').trim();
                    // Look for attachment links
                    if (href && (
                        href.includes('download') ||
                        href.includes('attachment') ||
                        href.includes('.pdf') ||
                        href.includes('.docx') ||
                        href.includes('.xlsx') ||
                        href.includes('.zip') ||
                        text.toLowerCase().includes('attachment') ||
                        text.toLowerCase().includes('télécharger') ||
                        text.toLowerCase().includes('download')
                    )) {
                        attachments.push({
                            href: href,
                            text: text || href.substring(href.lastIndexOf('/') + 1),
                            download: a.hasAttribute('download')
                        });
                    }
                }
                return JSON.stringify(attachments);
            })()
        """)

        if result:
            try:
                return json.loads(result)
            except json.JSONDecodeError:
                pass

        return []

    async def download_attachment(self, index: int, output_path: str) -> str:
        """Download attachment by index."""
        if not self._connected:
            await self.connect()

        attachments = await self.get_attachments()
        if index >= len(attachments):
            raise IndexError(f"Attachment index {index} out of range (found {len(attachments)})")

        attachment = attachments[index]
        download_url = attachment["href"]

        # Download the file
        try:
            response = urllib.request.urlopen(download_url, timeout=30)
            content = response.read()
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(content)
            return output_path
        except Exception as e:
            raise ConnectionError(f"Failed to download attachment: {e}")

    async def _evaluate(self, expression: str):
        """Evaluate JavaScript in the browser."""
        if not self._connected or not self._ws:
            raise ConnectionError("Not connected to browser")

        message = {
            "id": 1,
            "method": "Runtime.evaluate",
            "params": {
                "expression": expression,
                "returnByValue": True
            }
        }

        await self._ws.send(json.dumps(message))

        while True:
            raw = await self._ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == 1:
                result = msg.get("result", {})
                if "exceptionDetails" in result:
                    raise Exception(f"JS evaluation error: {result['exceptionDetails']['text']}")
                return result.get("result", {}).get("value")

    def _get_current_session(self) -> BrowserSession:
        """Get current browser session."""
        return BrowserSession(
            url="https://outlook.cloud.microsoft",
            is_authenticated=True,
            last_activity="connected"
        )

    def is_connected(self) -> bool:
        """Check if browser is connected."""
        return self._connected
