"""Registration module."""

from abc import ABC, abstractmethod
from typing import Dict

from .student import Student


class RegistrationServiceInterface(ABC):
    @abstractmethod
    def register_student(self, student_id: str, name: str) -> Student:
        """Register a new student and return the Student object."""


class RegistrationService(RegistrationServiceInterface):
    """In‑memory registration service."""

    def __init__(self):
        self._students: Dict[str, Student] = {}

    def register_student(self, student_id: str, name: str) -> Student:
        if student_id in self._students:
            raise ValueError(f"Student {student_id} already registered")
        student = Student(student_id, name)
        self._students[student_id] = student
        return student

    def get_student(self, student_id: str) -> Student:
        return self._students.get(student_id)
