from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import requests

from src.models import Offer

logger = logging.getLogger(__name__)


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        }
    )
    return session


class BaseConnector(ABC):
    name: str = "base"

    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout
        self.session = make_session()

    @abstractmethod
    def fetch(self) -> list[Offer]:
        """Return raw Offer objects (before strict filtering)."""
        raise NotImplementedError
