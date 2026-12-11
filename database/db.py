from datetime import datetime, date
from bson import ObjectId
from pymongo import MongoClient, ASCENDING, TEXT
from config import MONGO_URI

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is None:
        if not MONGO_URI:
            raise RuntimeError("MONGO_URI is missing. Set it in .env")
        _client = MongoClient(MONGO_URI, tz_aware=True)
        _db = _client["smartlib_ai"]
        ensure_indexes(_db)
    return _db


def ensure_indexes(db):
    db.students.create_index("email", unique=True)
    db.books.create_index("isbn", unique=True, partialFilterExpression={"isbn": {"$type": "string", "$gt": ""}})
    db.books.create_index([("title", TEXT), ("author", TEXT), ("category", TEXT), ("description", TEXT)])
    db.borrowings.create_index("student_id")
    db.borrowings.create_index("book_id")
    db.reservations.create_index("student_id")
    db.reservations.create_index("book_id")


def serialize(doc):
    if doc is None:
        return None
    out = {}
    for k, v in doc.items():
        if k == "_id":
            out["id"] = str(v)
        elif isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, date):
            out[k] = v.isoformat()
        elif isinstance(v, list):
            out[k] = [serialize(x) if isinstance(x, dict) else (str(x) if isinstance(x, ObjectId) else (x.isoformat() if isinstance(x, (datetime, date)) else x)) for x in v]
        else:
            out[k] = v
    return out


def serialize_list(docs):
    return [serialize(d) for d in docs]


def valid_object_id(value):
    try:
        return ObjectId(value)
    except Exception:
        return None
