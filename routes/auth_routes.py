import re
from datetime import datetime, timezone
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from bson import ObjectId
from database.db import get_db
from config import CATEGORIES

auth_bp = Blueprint("auth", __name__)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("auth.login"))
        # Check role in database (session alone is not trusted for admin)
        db = get_db()
        try:
            user = db.students.find_one({"_id": ObjectId(session["user_id"])})
        except Exception:
            user = None
        if not user or user.get("role") != "admin":
            flash("Admin access required.", "error")
            return redirect(url_for("auth.login"))
        session["role"] = "admin"
        return f(*args, **kwargs)
    return decorated


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    db = get_db()
    try:
        return db.students.find_one({"_id": ObjectId(uid)})
    except Exception:
        return None


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        interests = request.form.getlist("interests")
        interests = [i for i in interests if i in CATEGORIES]
        if not name:
            flash("Name is required.", "error")
            return render_template("register.html", categories=CATEGORIES, form=request.form)
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Please enter a valid email address.", "error")
            return render_template("register.html", categories=CATEGORIES, form=request.form)
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("register.html", categories=CATEGORIES, form=request.form)
        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("register.html", categories=CATEGORIES, form=request.form)
        db = get_db()
        if db.students.find_one({"email": email}):
            flash("An account with this email already exists. Please log in.", "error")
            return render_template("register.html", categories=CATEGORIES, form=request.form)
        db.students.insert_one({
            "name": name,
            "email": email,
            "password_hash": generate_password_hash(password),
            "role": "student",
            "interests": interests,
            "created_at": datetime.now(timezone.utc),
        })
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("register.html", categories=CATEGORIES, form={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html")
        db = get_db()
        user = db.students.find_one({"email": email})
        if not user or not check_password_hash(user.get("password_hash", ""), password):
            flash("Invalid email or password.", "error")
            return render_template("login.html")
        session.clear()
        session["user_id"] = str(user["_id"])
        session["user_name"] = user.get("name", "")
        session["user_email"] = user.get("email", "")
        session["role"] = user.get("role", "student")
        session["chat_history"] = []
        flash(f"Welcome back, {user.get('name')}.", "success")
        if user.get("role") == "admin":
            return redirect(url_for("admin.admin_dashboard"))
        return redirect(url_for("student.dashboard"))
    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("student.index"))
