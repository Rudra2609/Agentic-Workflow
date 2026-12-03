"""The project's package. Put the logic in modules here; keep them free of input/output so tests can call them."""

__version__ = "0.1.0"

# Export key interfaces for convenience
from .student import Student, Record, Grade, Attendance
from .registration import RegistrationService, RegistrationServiceInterface
from .communication import CommunicationService, CommunicationServiceInterface

__all__ = [
    "Student",
    "Record",
    "Grade",
    "Attendance",
    "RegistrationService",
    "RegistrationServiceInterface",
    "CommunicationService",
    "CommunicationServiceInterface",
]
