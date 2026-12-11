import re
from datetime import datetime, timezone, timedelta
from bson import ObjectId
from database.db import get_db, serialize, serialize_list
from config import LOAN_DAYS, FINE_PER_DAY, MAX_BORROW_LIMIT, CATEGORIES


def _student_oid(student_id):
    try:
        return ObjectId(str(student_id))
    except Exception:
        return None


def _book_public(book):
    return {
        "id": str(book.get("_id")),
        "title": book.get("title", ""),
        "author": book.get("author", ""),
        "category": book.get("category", ""),
        "description": book.get("description", ""),
        "isbn": book.get("isbn", ""),
        "total_copies": book.get("total_copies", 0),
        "available_copies": book.get("available_copies", 0),
        "shelf": book.get("shelf", ""),
        "cover_url": book.get("cover_url", ""),
    }


def _find_book_by_title(title):
    if not title or not isinstance(title, str) or not title.strip():
        return None
    db = get_db()
    t = title.strip()
    book = db.books.find_one({"title": {"$regex": f"^{re.escape(t)}$", "$options": "i"}})
    if book:
        return book
    return db.books.find_one({"title": {"$regex": re.escape(t), "$options": "i"}})


def search_books(query, category=None):
    if query is None:
        query = ""
    if not isinstance(query, str):
        query = str(query)
    query = query.strip()
    db = get_db()
    filt = {}
    if query:
        pattern = re.escape(query)
        filt["$or"] = [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"author": {"$regex": pattern, "$options": "i"}},
            {"category": {"$regex": pattern, "$options": "i"}},
            {"description": {"$regex": pattern, "$options": "i"}},
        ]
    if category and isinstance(category, str) and category.strip():
        filt["category"] = {"$regex": f"^{re.escape(category.strip())}$", "$options": "i"}
    try:
        docs = list(db.books.find(filt).limit(10))
    except Exception:
        docs = list(db.books.find(filt).limit(10))
    return {"count": len(docs), "books": [_book_public(b) for b in docs]}


def check_book_availability(book_title):
    if not book_title or not isinstance(book_title, str):
        return {"found": False, "message": "Please provide a book title."}
    book = _find_book_by_title(book_title)
    if not book:
        return {"found": False, "message": f"I could not find a book matching '{book_title}'. Try a different title or browse categories."}
    return {"found": True, "book": _book_public(book), "available": book.get("available_copies", 0) > 0}


def recommend_books_for_student(student_id):
    db = get_db()
    sid = _student_oid(student_id)
    result = _recommend_books_impl(db, sid)
    return result


def _recommend_books_impl(db, sid):
    student = db.students.find_one({"_id": sid}) if sid else None
    interests = (student.get("interests") or []) if student else []
    borrowed_book_ids = set()
    borrowed_categories = []
    if sid:
        for b in db.borrowings.find({"student_id": sid}):
            borrowed_book_ids.add(b.get("book_id"))
            bk = db.books.find_one({"_id": b.get("book_id")})
            if bk and bk.get("category") and bk["category"] not in borrowed_categories:
                borrowed_categories.append(bk["category"])
    preferred = []
    for c in borrowed_categories + list(interests):
        if c not in preferred:
            preferred.append(c)
    books = []
    if preferred:
        for cat in preferred:
            for bk in db.books.find({"category": cat, "available_copies": {"$gt": 0}}).limit(10):
                if bk["_id"] not in borrowed_book_ids and bk not in books:
                    books.append(bk)
                if len(books) >= 8:
                    break
            if len(books) >= 8:
                break
    if not books:
        for bk in db.books.find({"available_copies": {"$gt": 0}}).limit(8):
            if bk["_id"] not in borrowed_book_ids:
                books.append(bk)
    return {"count": len(books), "books": [_book_public(b) for b in books[:8]], "based_on": preferred}


def recommend_books(student_id=None, *args, **kwargs):
    # Gemini-facing: student identity is injected by backend, never from model args.
    sid = student_id or kwargs.get("student_id")
    return recommend_books_for_student(sid)


def get_borrowing_history_for_student(student_id):
    db = get_db()
    sid = _student_oid(student_id)
    if not sid:
        return {"count": 0, "borrowings": []}
    items = []
    for b in db.borrowings.find({"student_id": sid}).sort("issue_date", -1):
        book = db.books.find_one({"_id": b.get("book_id")})
        row = serialize(b)
        row["book_title"] = book.get("title", "Unknown book") if book else "Unknown book"
        row["book_author"] = book.get("author", "") if book else ""
        items.append(row)
    return {"count": len(items), "borrowings": items}


def get_borrowing_history(student_id=None, *args, **kwargs):
    sid = student_id or kwargs.get("student_id")
    return get_borrowing_history_for_student(sid)


def check_due_dates_for_student(student_id):
    db = get_db()
    sid = _student_oid(student_id)
    now = datetime.now(timezone.utc)
    items = []
    if sid:
        for b in db.borrowings.find({"student_id": sid, "status": {"$in": ["borrowed", "overdue"]}}):
            book = db.books.find_one({"_id": b.get("book_id")})
            due = b.get("due_date")
            if due is not None and due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
            days_left = None
            fine = b.get("fine", 0) or 0
            if due:
                delta = (due - now).days
                days_left = delta
                if delta < 0:
                    fine = abs(delta + (0 if due.time() == now.time() else 0)) * FINE_PER_DAY
                    # simpler: ceil overdue days
                    overdue_days = (now - due).days
                    if (now - due).seconds > 0:
                        overdue_days += 1 if overdue_days == 0 else 0
                    # Use date difference approximation consistent with return logic
                    overdue_days = max(0, (now.date() - due.date()).days)
                    fine = overdue_days * FINE_PER_DAY
            items.append({
                "id": str(b.get("_id")),
                "book_title": book.get("title", "Unknown book") if book else "Unknown book",
                "due_date": due.isoformat() if due else None,
                "days_left": days_left,
                "status": b.get("status"),
                "fine_if_returned_now": fine if days_left is not None and days_left < 0 else 0,
            })
    return {"count": len(items), "due_dates": items}


def check_due_dates(student_id=None, *args, **kwargs):
    sid = student_id or kwargs.get("student_id")
    return check_due_dates_for_student(sid)


def get_library_information(topic=None):
    if topic is None:
        topic = ""
    topic_str = str(topic).lower()
    info = {
        "loan_period_days": LOAN_DAYS,
        "fine_per_day_rs": FINE_PER_DAY,
        "max_books_at_a_time": MAX_BORROW_LIMIT,
        "categories": CATEGORIES,
        "reservation_rule": "You can reserve only a book with 0 available copies. No duplicate active reservation for the same book.",
        "return_rule": "Return the book by its due date to avoid fines. Fine is Rs. 10 per overdue day.",
    }
    if "fine" in topic_str or "late" in topic_str or "overdue" in topic_str:
        info["answer"] = f"The fine is Rs. {FINE_PER_DAY} per overdue day. Loans are {LOAN_DAYS} days."
    elif "borrow" in topic_str or "loan" in topic_str or "limit" in topic_str or "how many" in topic_str:
        info["answer"] = f"You can borrow up to {MAX_BORROW_LIMIT} books at a time. Each loan is {LOAN_DAYS} days."
    elif "reserve" in topic_str:
        info["answer"] = info["reservation_rule"]
    elif "categor" in topic_str:
        info["answer"] = "Categories are: " + ", ".join(CATEGORIES)
    else:
        info["answer"] = f"Loan period is {LOAN_DAYS} days, fine is Rs. {FINE_PER_DAY} per overdue day, and you may borrow up to {MAX_BORROW_LIMIT} books at a time."
    return info


def reserve_book_for_student(student_id, book_title):
    if not book_title or not isinstance(book_title, str) or not book_title.strip():
        return {"success": False, "message": "Please provide a book title to reserve."}
    db = get_db()
    sid = _student_oid(student_id)
    if not sid:
        return {"success": False, "message": "You must be logged in to reserve a book."}
    book = _find_book_by_title(book_title)
    if not book:
        return {"success": False, "message": f"I could not find '{book_title}'. Please check the title."}
    if book.get("available_copies", 0) > 0:
        return {"success": False, "message": f"'{book.get('title')}' is available right now, so you can borrow it directly instead of reserving.", "book": _book_public(book)}
    existing = db.reservations.find_one({"student_id": sid, "book_id": book["_id"], "status": {"$in": ["pending", "ready"]}})
    if existing:
        return {"success": False, "message": f"You already have an active reservation for '{book.get('title')}'.", "book": _book_public(book)}
    doc = {
        "student_id": sid,
        "book_id": book["_id"],
        "reserved_at": datetime.now(timezone.utc),
        "status": "pending",
    }
    rid = db.reservations.insert_one(doc).inserted_id
    return {"success": True, "message": f"Reserved '{book.get('title')}'. We will mark it ready when a copy becomes available.", "reservation_id": str(rid), "book": _book_public(book)}


def reserve_book(student_id=None, book_title=None, *args, **kwargs):
    # Backend wrapper: agent route supplies student_id from session separately.
    sid = student_id or kwargs.get("student_id")
    title = book_title or kwargs.get("book_title") or kwargs.get("title")
    return reserve_book_for_student(sid, title)


def generate_book_summary(book_title):
    """Return stored description / existing summary; actual Gemini generation is handled by agent layer to avoid circular imports."""
    if not book_title or not isinstance(book_title, str):
        return {"found": False, "message": "Please provide a book title."}
    book = _find_book_by_title(book_title)
    if not book:
        return {"found": False, "message": f"I could not find '{book_title}'."}
    return {
        "found": True,
        "book_id": str(book["_id"]),
        "title": book.get("title"),
        "description": book.get("description", ""),
        "existing_summary": book.get("summary", "") or "",
        "author": book.get("author", ""),
        "category": book.get("category", ""),
    }
