"""Progression and completion rules for training courses: the one place that decides what a
person may open next and whether they have finished.

Progression (enforced when a part is opened or marked done, and when a quiz is started):
  1. The course must be published, its start date reached, and its prerequisite courses completed.
  2. Modules come in order. A module set to "after previous" opens when the previous required
     module is finished; "scheduled" opens on its date; "immediate" is always open.
     Draft modules are not shown to staff.
  3. Inside a module, when the course asks for strict order, each part opens when the required
     parts before it are done.
  4. A part must be opened before it is marked done. A video or audio recording can only be
     marked done once at least WATCH_SHARE of its length has passed since it was opened.
  5. A module quiz opens when the module's required parts are done; the final assessment opens
     when every required module is finished. Attempts are limited (if set), timed (if set) and
     scored on the server.
  6. A module is finished when its required parts are done and its required quiz is passed.

Completion (checked when the person asks to complete; every rule the course turns on must hold):
  - at least `completion_percent` of the required parts done;
  - every required module finished (require_all_modules);
  - every required quiz and the final assessment passed (require_assessments);
  - the practical skills signed off by a supervisor (require_practical).
  Then, if the course needs the admin's approval, the enrolment waits for it; otherwise the
  Training record and certificate are issued at once.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.training import (TrainingAssessment, TrainingAttempt, TrainingCourse, TrainingEnrolment, TrainingMaterial,
                                 TrainingModule, TrainingOpen, TrainingProgress, TrainingQuestion)

WATCH_SHARE = 0.8          # share of a video's length that must pass between opening it and marking it done
TIMED_MEDIA = ("video", "audio")


def ids(value: Optional[str]) -> list[str]:
    return [v for v in (value or "").split(",") if v]


@dataclass
class QuizState:
    assessment: TrainingAssessment
    questions: int
    blocked: Optional[str] = None          # why it cannot be started now
    attempts_used: int = 0
    best: Optional[int] = None             # best percent
    passed: bool = False
    open_attempt: Optional[TrainingAttempt] = None

    @property
    def counts(self) -> bool:
        """A quiz with no questions yet is ignored by every rule."""
        return self.questions > 0

    @property
    def attempts_left(self) -> Optional[int]:
        a = self.assessment
        return None if a.max_attempts is None else max(0, a.max_attempts - self.attempts_used)


@dataclass
class PartState:
    material: TrainingMaterial
    done: bool
    opened_at: Optional[datetime]
    locked: Optional[str] = None


@dataclass
class ModuleState:
    module: TrainingModule
    parts: list[PartState] = field(default_factory=list)
    quizzes: list[QuizState] = field(default_factory=list)
    locked: Optional[str] = None
    complete: bool = False


@dataclass
class CourseState:
    course: TrainingCourse
    enrolment: TrainingEnrolment
    locked: Optional[str]                  # the whole course cannot be worked on now
    modules: list[ModuleState]
    final: list[QuizState]
    percent: int
    requirements: list[dict]
    ready: bool                            # every completion rule met
    score: Optional[int]

    def module_of(self, material_id: str) -> tuple[Optional[ModuleState], Optional[PartState]]:
        for ms in self.modules:
            for p in ms.parts:
                if p.material.material_id == material_id:
                    return ms, p
        return None, None

    def quiz(self, assessment_id: str) -> Optional[QuizState]:
        for q in [q for ms in self.modules for q in ms.quizzes] + self.final:
            if q.assessment.assessment_id == assessment_id:
                return q
        return None


def _quiz_states(db: Session, assessments: list[TrainingAssessment], enrolment_id: str) -> dict[str, QuizState]:
    if not assessments:
        return {}
    aids = [a.assessment_id for a in assessments]
    counts: dict[str, int] = {}
    for (aid,) in db.query(TrainingQuestion.assessment_id).filter(TrainingQuestion.assessment_id.in_(aids)):
        counts[aid] = counts.get(aid, 0) + 1
    attempts = (db.query(TrainingAttempt).filter(TrainingAttempt.enrolment_id == enrolment_id,
                                                 TrainingAttempt.assessment_id.in_(aids))
                .order_by(TrainingAttempt.number).all())
    out = {}
    for a in assessments:
        q = QuizState(a, counts.get(a.assessment_id, 0))
        for t in attempts:
            if t.assessment_id != a.assessment_id:
                continue
            if t.submitted_at is None:
                q.open_attempt = t
                continue
            q.attempts_used += 1
            if t.percent is not None and (q.best is None or t.percent > q.best):
                q.best = t.percent
            q.passed = q.passed or bool(t.passed)
        out[a.assessment_id] = q
    return out


def completed_course_ids(db: Session, user_id: str, course_ids: list[str]) -> set[str]:
    if not course_ids:
        return set()
    return {c for (c,) in db.query(TrainingEnrolment.course_id).filter(
        TrainingEnrolment.user_id == user_id, TrainingEnrolment.course_id.in_(course_ids),
        TrainingEnrolment.status == "Completed")}


def evaluate(db: Session, course: TrainingCourse, e: TrainingEnrolment, today: str,
             include_drafts: bool = False) -> CourseState:
    modules = (db.query(TrainingModule).filter(TrainingModule.course_id == course.course_id)
               .order_by(TrainingModule.position, TrainingModule.id).all())
    if not include_drafts:
        modules = [m for m in modules if m.status == "Published"]
    materials = (db.query(TrainingMaterial).filter(TrainingMaterial.course_id == course.course_id)
                 .order_by(TrainingMaterial.position, TrainingMaterial.id).all())
    assessments = (db.query(TrainingAssessment).filter(TrainingAssessment.course_id == course.course_id)
                   .order_by(TrainingAssessment.id).all())
    done = {m for (m,) in db.query(TrainingProgress.material_id).filter(TrainingProgress.enrolment_id == e.enrolment_id)}
    opened = dict(db.query(TrainingOpen.material_id, TrainingOpen.opened_at)
                  .filter(TrainingOpen.enrolment_id == e.enrolment_id).all())
    quizzes = _quiz_states(db, assessments, e.enrolment_id)

    # 1. The course as a whole
    prereq = ids(course.prerequisites)
    missing = [p for p in prereq if p not in completed_course_ids(db, e.user_id, prereq)]
    locked = None
    if e.status == "Withdrawn":
        locked = "This course was withdrawn from you."
    elif course.starts_on and today < course.starts_on:
        locked = f"This course starts on {course.starts_on}."
    elif missing:
        titles = [t for (t,) in db.query(TrainingCourse.title).filter(TrainingCourse.course_id.in_(missing))]
        locked = "Complete these courses first: " + ", ".join(titles or missing) + "."

    # 2-6. Modules, parts and quizzes in order
    states: list[ModuleState] = []
    previous_required: Optional[ModuleState] = None
    for m in modules:
        ms = ModuleState(m)
        if locked:
            ms.locked = locked
        elif m.unlock == "scheduled" and m.opens_on and today < m.opens_on:
            ms.locked = f"Opens on {m.opens_on}."
        elif m.unlock == "after_previous" and previous_required and not previous_required.complete:
            ms.locked = f'Finish "{previous_required.module.title}" first.'
        blocker: Optional[str] = None
        for mat in [x for x in materials if x.module_id == m.module_id]:
            p = PartState(mat, mat.material_id in done, opened.get(mat.material_id))
            p.locked = ms.locked or (blocker if course.strict_order else None)
            if course.strict_order and mat.mandatory and not p.done and not blocker:
                blocker = f'Finish "{mat.title}" first.'
            ms.parts.append(p)
        required_done = all(p.done for p in ms.parts if p.material.mandatory)
        for a in [a for a in assessments if a.module_id == m.module_id]:
            q = quizzes[a.assessment_id]
            q.blocked = (ms.locked or (None if required_done else "Finish this module's required parts first.")
                         or _attempt_block(q))
            ms.quizzes.append(q)
        ms.complete = (not ms.locked and required_done
                       and all(q.passed for q in ms.quizzes if q.assessment.mandatory and q.counts))
        states.append(ms)
        if m.mandatory:
            previous_required = ms

    required_modules = [s for s in states if s.module.mandatory]
    all_modules_done = all(s.complete for s in required_modules)
    final = []
    for a in [a for a in assessments if a.module_id is None]:
        q = quizzes[a.assessment_id]
        q.blocked = locked or (None if all_modules_done else "Finish every required module first.") or _attempt_block(q)
        final.append(q)

    parts = [p for s in states for p in s.parts]
    counted = [p for p in parts if p.material.mandatory] or parts
    percent = round(100 * sum(p.done for p in counted) / len(counted)) if counted else 100

    reqs: list[dict] = []
    if prereq:
        reqs.append({"key": "prerequisites", "label": "Prerequisite courses completed", "met": not missing})
    reqs.append({"key": "parts", "label": f"At least {course.completion_percent}% of the required parts done",
                 "detail": f"{percent}% done", "met": percent >= course.completion_percent})
    if course.require_all_modules and required_modules:
        n = sum(s.complete for s in required_modules)
        reqs.append({"key": "modules", "label": "Every required module finished",
                     "detail": f"{n} of {len(required_modules)}", "met": all_modules_done})
    if course.require_assessments:
        for q in [q for s in states for q in s.quizzes] + final:
            if q.assessment.mandatory and q.counts:
                reqs.append({"key": f"quiz:{q.assessment.assessment_id}",
                             "label": f"Pass \"{q.assessment.title}\" ({q.assessment.pass_mark}% or more)",
                             "detail": f"best {q.best}%" if q.best is not None else "not taken",
                             "met": q.passed})
    if course.require_practical:
        reqs.append({"key": "practical", "label": "Practical skills signed off by a supervisor",
                     "met": bool(e.practical_signed_at)})
    ready = not locked and all(r["met"] for r in reqs)

    scored = [q for q in final if q.counts and q.best is not None]
    if not scored:
        scored = [q for s in states for q in s.quizzes if q.counts and q.best is not None]
    score = round(sum(q.best for q in scored) / len(scored)) if scored else None
    return CourseState(course, e, locked, states, final, percent, reqs, ready, score)


def _attempt_block(q: QuizState) -> Optional[str]:
    if q.passed:
        return "Already passed."
    if not q.counts:
        return "This quiz has no questions yet."
    if q.attempts_left == 0 and not q.open_attempt:
        return "No attempts left. Ask the training administrator."
    return None


def can_mark_done(part: PartState, now: datetime) -> Optional[str]:
    """Why this part cannot be marked done yet, or None."""
    if part.locked:
        return part.locked
    if part.opened_at is None:
        return "Open it first."
    m = part.material
    if m.kind in TIMED_MEDIA and m.duration_seconds:
        needed = timedelta(seconds=m.duration_seconds * WATCH_SHARE)
        if now - part.opened_at < needed:
            left = needed - (now - part.opened_at)
            return f"Watch it to the end first (about {max(1, round(left.total_seconds() / 60))} more min)."
    return None
