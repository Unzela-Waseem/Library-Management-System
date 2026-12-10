from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from bson import ObjectId
from database.db import get_db, serialize, serialize_list, valid_object_id
from routes.auth_routes import admin_required
from routes.student_routes import return_logic, cancel_reservation_logic, refresh_overdue, fine_for
from config import CATEGORIES

admin_bp = Blueprint("admin", __name__)


def _parse_book_form(form):
    title = (form.get("title") or "").strip()
    author = (form.get("author") or "").strip()
    category = (form.get("category") or "").strip()
    description = (form.get("description") or "").strip()
    isbn = (form.get("isbn") or "").strip()
    shelf = (form.get("shelf") or "").strip()
    cover_url = (form.get("cover_url") or "").strip()
    try:
        total = int(form.get("total_copies") or 0)
    except ValueError:
        total = -1
    try:
        available_raw = form.get("available_copies")
        available = int(available_raw) if available_raw not in (None, "") else None
    except ValueError:
        available = -999
    return title, author, category, description, isbn, shelf, cover_url, total, available


@admin_bp.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    refresh_overdue(db)
    total_books = db.books.count_documents({})
    total_students = db.students.count_documents({"role": "student"})
    currently_borrowed = db.borrowings.count_documents({"status": {"$in": ["borrowed", "overdue"]}})
    # sum available copies
    agg = list(db.books.aggregate([{"$group": {"_id": None, "total": {"$sum": "$available_copies"}}}]))
    available_copies = agg[0]["total"] if agg else 0
    pending_res = db.reservations.count_documents({"status": "pending"})
    recent_b = list(db.borrowings.find({}).sort("issue_date", -1).limit(8))
    recent = []
    for b in recent_b:
        row = serialize(b)
        bk = db.books.find_one({"_id": b.get("book_id")})
        st = db.students.find_one({"_id": b.get("student_id")})
        row["book_title"] = bk.get("title", "Unknown") if bk else "Unknown book"
        row["student_name"] = st.get("name", "Unknown") if st else "Unknown student"
        recent.append(row)
    return render_template("admin_dashboard.html", total_books=total_books, total_students=total_students, currently_borrowed=currently_borrowed, available_copies=available_copies, pending_reservations=pending_res, recent=recent)


@admin_bp.route("/admin/books")
@admin_required
def admin_books():
    db = get_db()
    books = serialize_list(list(db.books.find({}).sort("title", 1)))
    return render_template("admin_books.html", books=books)


@admin_bp.route("/admin/books/add", methods=["GET", "POST"])
@admin_required
def add_book():
    if request.method == "POST":
        title, author, category, description, isbn, shelf, cover_url, total, available = _parse_book_form(request.form)
        if not title or not author or not category:
            flash("Title, author and category are required.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form=request.form)
        if category not in CATEGORIES:
            flash("Please choose a valid category.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form=request.form)
        if total < 0:
            flash("Total copies must be 0 or more.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form=request.form)
        if available is None:
            available = total
        if available < 0 or available > total:
            flash("Available copies must be between 0 and total copies.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form=request.form)
        db = get_db()
        if isbn and db.books.find_one({"isbn": isbn}):
            flash("A book with this ISBN already exists.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form=request.form)
        now = datetime.now(timezone.utc)
        db.books.insert_one({
            "title": title, "author": author, "category": category, "description": description,
            "isbn": isbn, "total_copies": total, "available_copies": available, "shelf": shelf,
            "cover_url": cover_url, "summary": "", "created_at": now, "updated_at": now,
        })
        flash(f"Book '{title}' added.", "success")
        return redirect(url_for("admin.admin_books"))
    return render_template("admin_book_form.html", categories=CATEGORIES, book=None, form={})


@admin_bp.route("/admin/books/<book_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_book(book_id):
    db = get_db()
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    book = db.books.find_one({"_id": oid})
    if not book:
        abort(404)
    if request.method == "POST":
        title, author, category, description, isbn, shelf, cover_url, total, available = _parse_book_form(request.form)
        if not title or not author or not category:
            flash("Title, author and category are required.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        if category not in CATEGORIES:
            flash("Please choose a valid category.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        if total < 0:
            flash("Total copies must be 0 or more.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        borrowed_out = book.get("total_copies", 0) - book.get("available_copies", 0)
        if total < borrowed_out:
            flash(f"Total copies cannot be less than copies currently borrowed ({borrowed_out}).", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        if available is None:
            available = total - borrowed_out
            if available < 0:
                available = 0
        if available < 0 or available > total:
            flash("Available copies must be between 0 and total copies.", "error")
            return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        if isbn and isbn != book.get("isbn"):
            dup = db.books.find_one({"isbn": isbn, "_id": {"$ne": oid}})
            if dup:
                flash("A book with this ISBN already exists.", "error")
                return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form=request.form)
        db.books.update_one({"_id": oid}, {"$set": {
            "title": title, "author": author, "category": category, "description": description,
            "isbn": isbn, "total_copies": total, "available_copies": available, "shelf": shelf,
            "cover_url": cover_url, "updated_at": datetime.now(timezone.utc),
        }})
        flash(f"Book '{title}' updated.", "success")
        return redirect(url_for("admin.admin_books"))
    return render_template("admin_book_form.html", categories=CATEGORIES, book=serialize(book), form={})


@admin_bp.route("/admin/books/<book_id>/delete", methods=["POST"])
@admin_required
def delete_book(book_id):
    db = get_db()
    oid = valid_object_id(book_id)
    if not oid:
        abort(404)
    book = db.books.find_one({"_id": oid})
    if not book:
        abort(404)
    db.books.delete_one({"_id": oid})
    flash(f"Book '{book.get('title')}' deleted.", "success")
    return redirect(url_for("admin.admin_books"))


@admin_bp.route("/admin/students")
@admin_required
def admin_students():
    db = get_db()
    students = serialize_list(list(db.students.find({}).sort("created_at", -1)))
    for s in students:
        s.pop("password_hash", None)
    return render_template("admin_students.html", students=students)


@admin_bp.route("/admin/borrowings")
@admin_required
def admin_borrowings():
    db = get_db()
    refresh_overdue(db)
    rows = []
    for b in db.borrowings.find({}).sort("issue_date", -1):
        row = serialize(b)
        bk = db.books.find_one({"_id": b.get("book_id")})
        st = db.students.find_one({"_id": b.get("student_id")})
        row["book_title"] = bk.get("title", "Unknown") if bk else "Unknown book"
        row["student_name"] = st.get("name", "Unknown") if st else "Unknown student"
        row["student_email"] = st.get("email", "") if st else ""
        row["fine_display"] = fine_for(b)
        rows.append(row)
    return render_template("admin_borrowings.html", borrowings=rows)


@admin_bp.route("/admin/borrowings/<borrowing_id>/return", methods=["POST"])
@admin_required
def admin_return(borrowing_id):
    ok, msg, _f = return_logic(borrowing_id, None)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin.admin_borrowings"))


@admin_bp.route("/admin/reservations")
@admin_required
def admin_reservations():
    db = get_db()
    rows = []
    for r in db.reservations.find({}).sort("reserved_at", -1):
        row = serialize(r)
        bk = db.books.find_one({"_id": r.get("book_id")})
        st = db.students.find_one({"_id": r.get("student_id")})
        row["book_title"] = bk.get("title", "Unknown") if bk else "Unknown book"
        row["student_name"] = st.get("name", "Unknown") if st else "Unknown student"
        rows.append(row)
    return render_template("admin_reservations.html", reservations=rows)


@admin_bp.route("/admin/reservations/<reservation_id>/cancel", methods=["POST"])
@admin_required
def admin_cancel_reservation(reservation_id):
    ok, msg = cancel_reservation_logic(reservation_id, None)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin.admin_reservations"))
