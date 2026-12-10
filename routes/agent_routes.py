from flask import Blueprint, request, jsonify, session, abort
from routes.auth_routes import login_required
from agents.library_agent import chat_with_agent
from agents.tools import reserve_book_for_student

agent_bp = Blueprint("agent", __name__)


def _require_login_api():
    if not session.get("user_id"):
        return jsonify({"error": "Please log in to use the AI assistant."}), 401
    return None


@agent_bp.route("/api/chat", methods=["POST"])
def api_chat():
    err = _require_login_api()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Message is required."}), 400
    history = session.get("chat_history", []) or []
    result = chat_with_agent(message, session["user_id"], history)
    reply = result.get("reply", "")
    confirmation = result.get("confirmation")
    if confirmation:
        session["pending_action"] = confirmation
    else:
        session.pop("pending_action", None)
    new_history = history + [{"role": "user", "text": message}, {"role": "model", "text": reply}]
    session["chat_history"] = new_history[-10:]
    session.modified = True
    return jsonify({"reply": reply, "confirmation": confirmation})


@agent_bp.route("/api/chat/confirm", methods=["POST"])
def api_chat_confirm():
    err = _require_login_api()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    confirm = data.get("confirm")
    pending = session.pop("pending_action", None)
    if not pending:
        return jsonify({"reply": "There is no pending action to confirm.", "confirmation": None})
    if not confirm:
        reply = "Reservation cancelled. Let me know if you need anything else."
        history = session.get("chat_history", [])
        session["chat_history"] = (history + [{"role": "model", "text": reply}])[-10:]
        session.modified = True
        return jsonify({"reply": reply, "confirmation": None})
    if pending.get("action") == "reserve_book":
        # student_id always from session, never from browser/model
        result = reserve_book_for_student(session["user_id"], pending.get("book_title", ""))
        reply = result.get("message", "Done.")
        history = session.get("chat_history", [])
        session["chat_history"] = (history + [{"role": "model", "text": reply}])[-10:]
        session.modified = True
        return jsonify({"reply": reply, "confirmation": None, "result": result})
    return jsonify({"reply": "Unknown action.", "confirmation": None})
