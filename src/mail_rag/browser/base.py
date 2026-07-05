"""Base browser interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class BrowserSession:
    """Represents a browser session state."""
    url: str
    is_authenticated: bool
    last_activity: Optional[str] = None


class BaseBrowser(ABC):
    """Abstract browser interface for email extraction."""
    
    @abstractmethod
    async def connect(self) -> BrowserSession:
        """Connect to browser and return session state."""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """Disconnect from browser."""
        pass
    
    @abstractmethod
    async def list_emails(self) -> List[dict]:
        """List emails from the inbox."""
        pass
    
    @abstractmethod
    async def read_email(self, index: int) -> Optional[dict]:
        """Read email by index (0-based)."""
        pass
    
    @abstractmethod
    async def get_attachments(self) -> List[dict]:
        """Get attachment links from currently open email."""
        pass
    
    @abstractmethod
    async def download_attachment(self, index: int, output_path: str) -> str:
        """Download attachment by index."""
        pass
    
    @abstractmethod
    def is_connected(self) -> bool:
        """Check if browser is connected."""
        pass
