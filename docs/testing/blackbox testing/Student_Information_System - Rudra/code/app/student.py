"""Student records module."""

from dataclasses import dataclass
from typing import List


@dataclass
class Grade:
    course: str
    score: float


@dataclass
class Attendance:
    date: str
    present: bool


@dataclass
class Record:
    student_id: str
    grades: List[Grade]
    attendance: List[Attendance]


class Student:
    """Simple student entity."""

    def __init__(self, student_id: str, name: str):
        self.student_id = student_id
        self.name = name
        self.record = Record(student_id=student_id, grades=[], attendance=[])

    def add_grade(self, course: str, score: float) -> None:
        self.record.grades.append(Grade(course, score))

    def add_attendance(self, date: str, present: bool) -> None:
        self.record.attendance.append(Attendance(date, present))
