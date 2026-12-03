"""Communication module."""

from abc import ABC, abstractmethod
from typing import List


class CommunicationServiceInterface(ABC):
    @abstractmethod
    def send_message(self, recipient: str, message: str) -> None:
        """Send a message to a recipient."""

    @abstractmethod
    def send_to_student(self, student_id: str, message: str) -> None:
        """Send a message to a specific student."""

    @abstractmethod
    def send_to_teacher(self, teacher_id: str, message: str) -> None:
        """Send a message to a specific teacher."""

    @abstractmethod
    def send_to_parent(self, parent_id: str, message: str) -> None:
        """Send a message to a specific parent."""


class CommunicationService(CommunicationServiceInterface):
    """Simple in‑memory communication service."""

    def __init__(self):
        self.sent_messages: List[tuple[str, str]] = []

    def send_message(self, recipient: str, message: str) -> None:
        self.sent_messages.append((recipient, message))
