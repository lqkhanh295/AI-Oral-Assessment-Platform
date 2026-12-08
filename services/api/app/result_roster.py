"""Course/exam roster including students without a sitting; dates use Vietnam time."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from datetime import time as daytime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Assignment, Attempt, CourseEnrollment, Exam, ExamSession, LearningOutcome, ProcessingJob, User
from .permissions import role_filter
from .processing import summarize
from .retakes import history_row
from .security import course_access, fail, staff, visible_exams

router = APIRouter(prefix="/admin")
ZONE = ZoneInfo("Asia/Ho_Chi_Minh")


def day(timestamp):
    return datetime.fromtimestamp(timestamp, ZONE).date().isoformat()


@router.get("/courses/{course_id}/results")
def roster(course_id: str, exam_id: str | None = None, exam_date: date | None = None,
           db: Session = Depends(get_db), user=Depends(staff)):
    course = course_access(db, course_id, user)
    exams = db.scalars(select(Exam).where(Exam.course_id == course_id, visible_exams(user)).order_by(Exam.created_at.desc())).all()
    result = {"course_id": course.id, "exams": [{"id": e.id, "name": e.name, "status": e.status} for e in exams],
              "dates": [], "rows": []}
    selected = [e for e in exams if not exam_id or e.id == exam_id]
    if exam_id and not selected:
        fail(404, "NOT_FOUND", "Đề thi không thuộc môn đã chọn")
    exam_ids = [e.id for e in selected]
    assignments = defaultdict(list)
    for assignment in db.scalars(select(Assignment).where(Assignment.exam_id.in_(exam_ids))):
        assignments[assignment.student_id].append(assignment)
    sessions = db.scalars(select(ExamSession).where(ExamSession.exam_id.in_(exam_ids),
        ExamSession.deleted_at.is_(None)).order_by(
            func.coalesce(ExamSession.started_at, ExamSession.created_at).desc(),
            ExamSession.created_at.desc(), ExamSession.attempt_number.desc(), ExamSession.id)).all()
    dates = {day(s.started_at or s.created_at) for s in sessions}
    dates.update(day(a.opens_at) for group in assignments.values() for a in group if a.opens_at)
    result["dates"] = sorted(dates, reverse=True)
    candidates = set(assignments) | {s.student_id for s in sessions}
    if not exam_id or any(not e.workflow for e in selected):
        candidates.update(db.scalars(select(CourseEnrollment.student_id).where(CourseEnrollment.course_id == course.id)))
    # Retain historical test takers even if their account/enrollment was subsequently disabled.
    students = db.scalars(select(User).where(User.id.in_(candidates), role_filter("STUDENT")).order_by(User.name, User.id)).all()
    chosen = {}
    for sitting in sessions:
        if exam_date and day(sitting.started_at or sitting.created_at) != exam_date.isoformat():
            continue
        chosen.setdefault(sitting.student_id, sitting)
    if exam_date:
        begin = datetime.combine(exam_date, daytime.min, ZONE).timestamp()
        end = datetime.combine(exam_date + timedelta(days=1), daytime.min, ZONE).timestamp()
    jobs = defaultdict(list)
    for job, sid in db.execute(select(ProcessingJob, Attempt.session_id).join(Attempt).where(
        Attempt.session_id.in_([s.id for s in chosen.values()]),
    )):
        jobs[sid].append(job)
    for student in students:
        sitting = chosen.get(student.id)
        assigned = assignments.get(student.id, [])
        assignment = next((a for a in assigned if sitting and a.exam_id == sitting.exam_id), assigned[0] if assigned else None)
        # An absent student is only expected on days covered by their assigned schedule.
        if exam_date and not sitting and assigned and all(
            (a.opens_at is not None and a.opens_at >= end)
            or (a.closes_at is not None and a.closes_at <= begin) for a in assigned
        ):
            continue
        row = {"student_id": student.id, "student_name": student.name, "email": student.email,
               "student_number": assignment.student_number if assignment else None,
               "session": None, "processing": None, "status": "NOT_TAKEN", "final_score": None,
               "ai_score": None, "low_score": False, "exam_name": None}
        if sitting:
            row.update(exam_name=next(e.name for e in selected if e.id == sitting.exam_id), session=history_row(sitting), status=sitting.status, ai_score=sitting.ai_score,
                       low_score=sitting.ai_score is not None and sitting.ai_score < 5,
                       final_score=sitting.final_score if sitting.status == "COMPLETED" else None,
                       processing=summarize(jobs[sitting.id]))
        result["rows"].append(row)
    return result


@router.get("/courses/{course_id}/analytics")
def course_analytics(course_id: str, exam_id: str | None = None, db: Session = Depends(get_db), user=Depends(staff)):
    course = course_access(db, course_id, user)
    exams = db.scalars(select(Exam).where(Exam.course_id == course.id, visible_exams(user))).all()
    selected = [e for e in exams if not exam_id or e.id == exam_id]
    if exam_id and not selected:
        fail(404, "NOT_FOUND", "Đề thi không thuộc môn đã chọn")
    exam_ids = [e.id for e in selected]
    sessions = db.scalars(select(ExamSession).where(
        ExamSession.exam_id.in_(exam_ids), ExamSession.deleted_at.is_(None),
    )).all() if exam_ids else []
    session_ids = [s.id for s in sessions]
    attempts = db.scalars(select(Attempt).where(Attempt.session_id.in_(session_ids))).all() if session_ids else []

    buckets = [
        {"label": "0–2", "min": 0.0, "max": 2.0, "count": 0},
        {"label": "2–4", "min": 2.0, "max": 4.0, "count": 0},
        {"label": "4–6", "min": 4.0, "max": 6.0, "count": 0},
        {"label": "6–8", "min": 6.0, "max": 8.0, "count": 0},
        {"label": "8–10", "min": 8.0, "max": 10.01, "count": 0},
    ]
    scores = []
    review_required_count = 0
    for s in sessions:
        if s.status == "REVIEW_REQUIRED":
            review_required_count += 1
        sc = s.final_score if s.status == "COMPLETED" else s.ai_score
        if isinstance(sc, (int, float)):
            scores.append(float(sc))
            for b in buckets:
                if b["min"] <= sc < b["max"]:
                    b["count"] += 1
                    break

    outcomes = {
        lo.id: f"{lo.code}: {lo.description}"
        for lo in db.scalars(select(LearningOutcome).where(LearningOutcome.course_id == course.id)).all()
    }
    lo_scores: dict[str, list[float]] = defaultdict(list)
    term_stats: dict[str, dict] = {}
    cat_counts: dict[str, int] = defaultdict(int)

    for a in attempts:
        assess = a.assessment or {}
        q = a.question or {}
        sc = assess.get("score")
        if isinstance(sc, (int, float)):
            lo_ids = q.get("learning_outcome_ids") or ([q["learning_outcome_id"]] if q.get("learning_outcome_id") else [])
            for lid in lo_ids:
                lo_scores[lid].append(float(sc))
        term_block = assess.get("terminology") or {}
        for t in term_block.get("terms") or []:
            canonical = str(t.get("canonical_form") or t.get("term") or "").strip()
            if not canonical:
                continue
            cat = str(t.get("category") or "Other")
            cat_counts[cat] += 1
            entry = term_stats.setdefault(canonical, {"term": canonical, "category": cat, "count": 0, "needs_review_count": 0})
            entry["count"] += 1
            if t.get("needs_review"):
                entry["needs_review_count"] += 1

    lo_attainment = [
        {
            "lo_id": lid,
            "label": outcomes.get(lid, lid),
            "avg_score": round(sum(vals) / len(vals), 2),
            "count": len(vals),
        }
        for lid, vals in lo_scores.items()
    ]
    lo_attainment.sort(key=lambda x: x["label"])

    top_terminology = sorted(
        term_stats.values(),
        key=lambda x: (x["needs_review_count"], x["count"]),
        reverse=True,
    )[:12]

    return {
        "summary": {
            "total_sessions": len(sessions),
            "graded_count": len(scores),
            "avg_score": round(sum(scores) / len(scores), 2) if scores else None,
            "pass_rate": round(100 * sum(1 for sc in scores if sc >= 5.0) / len(scores), 1) if scores else None,
            "review_required_count": review_required_count,
        },
        "score_buckets": [{"label": b["label"], "count": b["count"]} for b in buckets],
        "lo_attainment": lo_attainment,
        "terminology_categories": [{"category": k, "count": v} for k, v in sorted(cat_counts.items(), key=lambda i: i[1], reverse=True)],
        "top_terminology": top_terminology,
    }
