"""Browser abstraction layer for email extraction."""

from .base import BaseBrowser, BrowserSession
from .cdp import CDPBrowser

__all__ = ["BaseBrowser", "BrowserSession", "CDPBrowser"]
