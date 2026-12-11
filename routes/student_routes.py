import re
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from bson import ObjectId
from database.db import get_db, serialize, serialize_list, valid_object_id
from routes.auth_routes import login_required, current_user
from config import CATEGORIES, LOAN_DAYS, FINE_PER_DAY, MAX_BORROW_LIMIT, gemini_configured
from agents.tools import recommend_books_for_student

student_bp = Blueprint("student", __name__)


def refresh_overdue(db, student_id=None):
    now = datetime.now(timezone.utc)
    filt = {"status": "borrowed", "due_date": {"$lt": now}}
    if student_id:
        try:
            filt["student_id"] = ObjectId(str(student_id))
        except Exception:
            return
    db.borrowings.update_many(filt, {"$set": {"status": "overdue"}})


def fine_for(borrowing):
    if borrowing.get("return_date"):
        due = borrowing.get("due_date")
        ret = borrowing.get("return_date")
        if due is not None and due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if ret is not None and ret.tzinfo is None:
            ret = ret.replace(tzinfo=timezone.utc)
        if due and ret and ret > due:
            days = (ret.date() - due.date()).days
            return max(0, days) * FINE_PER_DAY
        return borrowing.get("fine", 0) or 0
    # not returned
    if borrowing.get("status") in ("borrowed", "overdue"):
        due = borrowing.get("due_date")
        if due is not None and due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if due and datetime.now(timezone.utc) > due:
            days = (datetime.now(timezone.utc).date() - due.date()).days
            return max(0, days) * FINE_PER_DAY
    return borrowing.get("fine", 0) or 0


def mark_ready_reservation(db, book_id):
    res = db.reservations.find_one({"book_id": book_id, "status": "pending"}, sort=[("reserved_at", 1)])
    if res:
        db.reservations.update_one({"_id": res["_id"]}, {"$set": {"status": "ready"}})


def borrow_logic(student_id, book_id):
    db = get_db()
    refresh_overdue(db, student_id)
    try:
        sid = ObjectId(str(student_id)); bid = ObjectId(str(book_id))
    except Exception:
        return False, "Invalid book."
    active = db.borrowings.count_documents({"student_id": sid, "status": {"$in": ["borrowed", "overdue"]}})
    if active >= MAX_BORROW_LIMIT:
        return False, f"You already have {MAX_BORROW_LIMIT} books. Return one before borrowing another."
    # Atomic decrement only if a copy is available
    book = db.books.find_one_and_update(
        {"_id": bid, "available_copies": {"$gt": 0}},
        {"$inc": {"available_copies": -1}, "$set": {"updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if not book:
        existing = db.books.find_one({"_id": bid})
        if not existing:
            return False, "Book not found."
        return False, "No copies available. You can reserve this book."
    now = datetime.now(timezone.utc)
    db.borrowings.insert_one({
        "student_id": sid, "book_id": bid,
        "issue_date": now, "due_date": now + timedelta(days=LOAN_DAYS),
        "return_date": None, "status": "borrowed", "fine": 0,
    })
    return True, f"You borrowed '{book.get('title')}'. Due in {LOAN_DAYS} days."


def return_logic(borrowing_id, student_id=None):
    db = get_db()
    try:
        bor_id = ObjectId(str(borrowing_id))
    except Exception:
        return False, "Invalid borrowing record.", 0
    borrowing = db.borrowings.find_one({"_id": bor_id})
    if not borrowing:
        return False, "Borrowing record not found.", 0
    if student_id and str(borrowing.get("student_id")) != str(student_id):
        return False, "You can only return your own books.", 0
    if borrowing.get("status") == "returned":
        return False, "This book has already been returned.", borrowing.get("fine", 0) or 0
    now = datetime.now(timezone.utc)
    due = borrowing.get("due_date")
    if due is not None and due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    fine = 0
    if due and now > due:
        fine = max(0, (now.date() - due.date()).days) * FINE_PER_DAY
    db.borrowings.update_one({"_id": bor_id}, {"$set": {"return_date": now, "status": "returned", "fine": fine}})
    # Atomic increment, never above total_copies
    book_doc = db.books.find_one({"_id": borrowing.get("book_id")})
    if book_doc:
        db.books.find_one_and_update(
            {"_id": book_doc["_id"], "available_copies": {"$lt": book_doc.get("total_copies", 0)}},
            {"$inc": {"available_copies": 1}, "$set": {"updated_at": now}},
        )
        refreshed = db.books.find_one({"_id": book_doc["_id"]})
        if refreshed and refreshed.get("available_copies", 0) > 0:
            mark_ready_reservation(db, borrowing.get("book_id"))
    return True, (f"Returned successfully. Fine: Rs. {fine}" if fine else "Returned successfully. No fine."), fine


def cancel_reservation_logic(reservation_id, student_id=None):
    db = get_db()
    try:
        rid = ObjectId(str(reservation_id))
    except Exception:
        return False, "Invalid reservation."
    res = db.reservations.find_one({"_id": rid})
    if not res:
        return False, "Reservation not found."
    if student_id and str(res.get("student_id")) != str(student_id):
        return False, "You can only cancel your own reservations."
    if res.get("status") in ("cancelled", "completed"):
        return False, "This reservation is already closed."
    db.reservations.update_one({"_id": rid}, {"$set": {"status": "cancelled"}})
    return True, "Reservation cancelled."


def _enrich_borrowings(db, borrowings):
    out = []
    for b in borrowings:
        row = serialize(b)
        book = db.books.find_one({"_id": b.get("book_id")})
        row["book_title"] = book.get("title", "Unknown") if book else "Unknown book"
        row["book_author"] = book.get("author", "") if book else ""
        row["book_id_str"] = str(b.get("book_id"))
        row["fine_display"] = fine_for(b)
        out.append(row)
    return out


@student_bp.route("/")
def index():
    db = get_db()
    featured = serialize_list(list(db.books.find({"available_copies": {"$gt": 0}}).limit(8)))
    cats_with_counts = []
    for c in CATEGORIES:
        cnt = db.books.count_documents({"category": c})
        cats_with_counts.append({"name": c, "count": cnt})
    recs = []
    if session.get("user_id"):
        try:
            recs = recommend_books_for_student(session["user_id"]).get("books", [])[:4]
        except Exception:
            recs = []
    if not recs:
        recs = featured[:4]
    return render_template("index.html", featured=featured, categories=cats_with_counts, recommendations=recs)


@student_bp.route("/collections")
def collections():
    db = get_db()
    cats_with_counts = []
    for c in CATEGORIES:
        cnt = db.books.count_documents({"category": c})
        sample_books = serialize_list(list(db.books.find({"category": c}).limit(3)))
        cats_with_counts.append({"name": c, "count": cnt, "samples": sample_books})
    return render_template("collections.html", collections=cats_with_counts)


@student_bp.route("/events")
def events():
    return render_template("events.html")


@student_bp.route("/journal")
def journal():
    return render_template("journal.html")


@student_bp.route("/about")
def about():
    return render_template("about.html")


@student_bp.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = session["user_id"]
    refresh_overdue(db, uid)
    sid = ObjectId(uid)
    active = list(db.borrowings.find({"student_id": sid, "status": {"$in": ["borrowed", "overdue"]}}).sort("due_date", 1))
    reservations = list(db.reservations.find({"student_id": sid, "status": {"$in": ["pending", "ready"]}}).sort("reserved_at", -1))
    res_books = []
    for r in reservations:
        row = serialize(r)
        bk = db.books.find_one({"_id": r.get("book_id")})
        row["book_title"] = bk.get("title", "Unknown") if bk else "Unknown book"
        res_books.append(row)
    recs = recommend_books_for_student(uid).get("books", [])
    recent = _enrich_borrowings(db, list(db.borrowings.find({"student_id": sid}).sort("issue_date", -1).limit(5)))
    total_fine = sum(fine_for(b) for b in active)
    return render_template("student_dashboard.html", active=_enrich_borrowings(db, active), reservations=res_books, recommendations=recs, recent=recent, total_fine=total_fine, max_limit=MAX_BORROW_LIMIT)


@student_bp.route("/books")
def books():
    db = get_db()
    q = (request.args.get("q") or "").strip()
    cat = (request.args.get("category") or "").strip()
    filt = {}
    if q:
        pattern = re.escape(q)
        filt["$or"] = [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"author": {"$regex": pattern, "$options": "i"}},
            {"category": {"$regex": pattern, "$options": "i"}},
            {"description": {"$regex": pattern, "$options": "i"}},
        ]
    if cat:
        filt["category"] = cat
    all_books = serialize_list(list(db.books.find(filt).sort("title", 1)))
    return render_template("books.html", books=all_books, categories=CATEGORIES, q=q, category=cat)


@student_bp.route("/books/<book_id>")
def book_details(book_id):
    db = get_db()
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    book = db.books.find_one({"_id": oid})
    if not book:
        abort(404)
    book_s = serialize(book)
    user_borrowed = False
    has_reservation = False
    if session.get("user_id"):
        sid = ObjectId(session["user_id"])
        user_borrowed = bool(db.borrowings.find_one({"student_id": sid, "book_id": oid, "status": {"$in": ["borrowed", "overdue"]}}))
        has_reservation = bool(db.reservations.find_one({"student_id": sid, "book_id": oid, "status": {"$in": ["pending", "ready"]}}))
    return render_template("book_details.html", book=book_s, categories=CATEGORIES, user_borrowed=user_borrowed, has_reservation=has_reservation, ai_configured=gemini_configured())


@student_bp.route("/books/<book_id>/borrow", methods=["POST"])
@login_required
def borrow(book_id):
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    ok, msg = borrow_logic(session["user_id"], book_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("student.book_details", book_id=book_id))


@student_bp.route("/borrowings/<borrowing_id>/return", methods=["POST"])
@login_required
def return_book(borrowing_id):
    ok, msg, _fine = return_logic(borrowing_id, session["user_id"])
    flash(msg, "success" if ok else "error")
    return redirect(url_for("student.history"))


@student_bp.route("/books/<book_id>/reserve", methods=["POST"])
@login_required
def reserve(book_id):
    db = get_db()
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    book = db.books.find_one({"_id": oid})
    if not book:
        abort(404)
    if book.get("available_copies", 0) > 0:
        flash("This book is available. Borrow it directly instead of reserving.", "error")
        return redirect(url_for("student.book_details", book_id=book_id))
    sid = ObjectId(session["user_id"])
    existing = db.reservations.find_one({"student_id": sid, "book_id": oid, "status": {"$in": ["pending", "ready"]}})
    if existing:
        flash("You already have an active reservation for this book.", "error")
        return redirect(url_for("student.book_details", book_id=book_id))
    db.reservations.insert_one({"student_id": sid, "book_id": oid, "reserved_at": datetime.now(timezone.utc), "status": "pending"})
    flash(f"Reserved '{book.get('title')}'.", "success")
    return redirect(url_for("student.history"))


@student_bp.route("/reservations/<reservation_id>/cancel", methods=["POST"])
@login_required
def cancel_reservation(reservation_id):
    ok, msg = cancel_reservation_logic(reservation_id, session["user_id"])
    flash(msg, "success" if ok else "error")
    return redirect(url_for("student.history"))


@student_bp.route("/history")
@login_required
def history():
    db = get_db()
    uid = session["user_id"]
    refresh_overdue(db, uid)
    sid = ObjectId(uid)
    borrowings = _enrich_borrowings(db, list(db.borrowings.find({"student_id": sid}).sort("issue_date", -1)))
    reservations_raw = list(db.reservations.find({"student_id": sid}).sort("reserved_at", -1))
    reservations = []
    for r in reservations_raw:
        row = serialize(r)
        bk = db.books.find_one({"_id": r.get("book_id")})
        row["book_title"] = bk.get("title", "Unknown") if bk else "Unknown book"
        reservations.append(row)
    total_fine_active = sum(b["fine_display"] for b in borrowings if b.get("status") in ("borrowed", "overdue"))
    return render_template("borrowing_history.html", borrowings=borrowings, reservations=reservations, total_fine_active=total_fine_active)


@student_bp.route("/chatbot")
@login_required
def chatbot():
    return render_template("chatbot.html", ai_configured=gemini_configured())


@student_bp.route("/books/<book_id>/summary", methods=["POST"])
@login_required
def book_summary(book_id):
    db = get_db()
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    book = db.books.find_one({"_id": oid})
    if not book:
        abort(404)
    from agents.library_agent import generate_summary_for_book
    summary, err = generate_summary_for_book(book)
    if err:
        flash(err, "error")
    else:
        flash("AI summary generated.", "success")
    return redirect(url_for("student.book_details", book_id=book_id))
