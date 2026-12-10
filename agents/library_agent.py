import json
from datetime import datetime, timezone
from bson import ObjectId
from google import genai
from google.genai import types
from config import GEMINI_API_KEY, GEMINI_MODEL, gemini_configured
from database.db import get_db, serialize
from agents import tools

SYSTEM_INSTRUCTION = """You are SmartLib AI assistant for a library. Be friendly and concise.
Use the provided tools to get real data. Never invent books, availability, history, due dates, or fines.
If a tool finds nothing, say so politely and suggest a related category or different search.
Student identity is handled by the backend; do not ask for a student id.
For reserving, call reserve_book tool — the backend will ask the student to confirm before completing.
Always answer based only on tool results."""

TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="search_books",
        description="Search books by keyword in title, author, category or description. Optionally filter by category.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "query": types.Schema(type=types.Type.STRING, description="Search keyword, e.g. Python"),
                "category": types.Schema(type=types.Type.STRING, description="Optional category filter"),
            },
            required=["query"],
        ),
    ),
    types.FunctionDeclaration(
        name="check_book_availability",
        description="Check if a specific book title is available and how many copies exist.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"book_title": types.Schema(type=types.Type.STRING, description="Book title to check")},
            required=["book_title"],
        ),
    ),
    types.FunctionDeclaration(
        name="recommend_books",
        description="Recommend books for the logged-in student based on interests and borrowing history.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="get_borrowing_history",
        description="Get the logged-in student's borrowing history.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="reserve_book",
        description="Reserve an unavailable book for the logged-in student. Requires user confirmation in UI.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"book_title": types.Schema(type=types.Type.STRING, description="Title of book to reserve")},
            required=["book_title"],
        ),
    ),
    types.FunctionDeclaration(
        name="check_due_dates",
        description="Get upcoming due dates and overdue fines for the logged-in student.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="get_library_information",
        description="Get library rules: loan period, fine, borrow limit, categories.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"topic": types.Schema(type=types.Type.STRING, description="Topic e.g. fine, loan, reservation, categories")},
        ),
    ),
    types.FunctionDeclaration(
        name="generate_book_summary",
        description="Get book description data to summarise a book. Use for summarise requests.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"book_title": types.Schema(type=types.Type.STRING, description="Book title to summarise")},
            required=["book_title"],
        ),
    ),
]


def _run_tool(name, args, student_id):
    args = args or {}
    if name == "search_books":
        return tools.search_books(args.get("query", ""), args.get("category"))
    if name == "check_book_availability":
        return tools.check_book_availability(args.get("book_title", ""))
    if name == "recommend_books":
        return tools.recommend_books(student_id)
    if name == "get_borrowing_history":
        return tools.get_borrowing_history(student_id)
    if name == "reserve_book":
        return {"pending_confirmation": True, "book_title": args.get("book_title", ""), "action": "reserve_book"}
    if name == "check_due_dates":
        return tools.check_due_dates(student_id)
    if name == "get_library_information":
        return tools.get_library_information(args.get("topic", ""))
    if name == "generate_book_summary":
        info = tools.generate_book_summary(args.get("book_title", ""))
        # If Gemini available and no stored summary, generate and save
        if info.get("found") and not info.get("existing_summary") and info.get("description"):
            try:
                summary = _generate_summary_text(info)
                if summary:
                    db = get_db()
                    db.books.update_one({"_id": ObjectId(info["book_id"])}, {"$set": {"summary": summary, "updated_at": datetime.now(timezone.utc)}})
                    info["summary"] = summary
                else:
                    info["summary"] = info.get("existing_summary", "")
            except Exception:
                info["summary"] = info.get("existing_summary", "")
        elif info.get("found"):
            info["summary"] = info.get("existing_summary", "")
        return info
    return {"error": f"Unknown tool {name}"}


def _generate_summary_text(info):
    if not gemini_configured():
        return ""
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = (
        "Write a short 3-4 sentence summary of this book using ONLY the description below. "
        "Do not invent facts not in the description.\n\n"
        f"Title: {info.get('title')}\nAuthor: {info.get('author')}\nCategory: {info.get('category')}\nDescription: {info.get('description')}"
    )
    resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    return (resp.text or "").strip()


def generate_summary_for_book(book):
    """Used by book details page. Returns (summary, error_message_or_None)."""
    if book.get("summary"):
        return book["summary"], None
    if not gemini_configured():
        return "", "AI is not configured. Add GEMINI_API_KEY to .env to enable AI summaries."
    info = {
        "title": book.get("title", ""),
        "author": book.get("author", ""),
        "category": book.get("category", ""),
        "description": book.get("description", ""),
    }
    if not info["description"].strip():
        return "", "No description available to summarise."
    try:
        summary = _generate_summary_text(info)
        if summary:
            db = get_db()
            db.books.update_one({"_id": book["_id"]}, {"$set": {"summary": summary, "updated_at": datetime.now(timezone.utc)}})
            return summary, None
        return "", "AI could not generate a summary right now. Please try again."
    except Exception:
        return "", "AI summary is temporarily unavailable. Please try again later."


def chat_with_agent(user_message, student_id, history):
    """
    Returns dict: {"reply": str, "confirmation": {...} or None}
    history: list of {"role": "user"/"model", "text": str}
    """
    if not gemini_configured():
        return {"reply": "AI is not configured. Add GEMINI_API_KEY to your .env file to enable the AI assistant. You can still browse, borrow and reserve books normally.", "confirmation": None}

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception:
        return {"reply": "AI assistant is temporarily unavailable. Please try again later.", "confirmation": None}

    contents = []
    for h in (history or [])[-10:]:
        role = "model" if h.get("role") == "model" else "user"
        contents.append(types.Content(role=role, parts=[types.Part(text=h.get("text", ""))]))
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))

    confirmation = None

    try:
        for round_no in range(5):
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
                ),
            )

            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    # Try candidates path
                    try:
                        text = response.candidates[0].content.parts[0].text.strip()
                    except Exception:
                        text = ""
                return {"reply": text or "I could not find an answer for that. Try asking about books, your due dates, or recommendations.", "confirmation": confirmation}

            # Check for reserve confirmation first
            for fc in function_calls:
                if fc.name == "reserve_book":
                    book_title = (fc.args or {}).get("book_title", "")
                    # Verify book exists and is unavailable via tool logic (without reserving)
                    avail = tools.check_book_availability(book_title)
                    if not avail.get("found"):
                        confirmation = None
                        contents.append(response.candidates[0].content)
                        func_response = types.Part.from_function_response(
                            name="reserve_book",
                            response={"result": json.dumps({"success": False, "message": avail.get("message", "Book not found.")})},
                        )
                        contents.append(types.Content(role="user", parts=[func_response]))
                        break
                    if avail.get("available"):
                        confirmation = None
                        contents.append(response.candidates[0].content)
                        func_response = types.Part.from_function_response(
                            name="reserve_book",
                            response={"result": json.dumps({"success": False, "message": f"'{book_title}' is available, so you can borrow it directly.", "book": avail.get("book")})},
                        )
                        contents.append(types.Content(role="user", parts=[func_response]))
                        break
                    confirmation = {"action": "reserve_book", "book_title": avail["book"]["title"], "book_id": avail["book"]["id"]}
                    reply = f"I can reserve '{avail['book']['title']}' for you. Please confirm below."
                    return {"reply": reply, "confirmation": confirmation}

            # Normal tool execution
            contents.append(response.candidates[0].content)
            function_response_parts = []
            for fc in function_calls:
                result = _run_tool(fc.name, dict(fc.args or {}), student_id)
                # Serialize safely
                result_str = json.dumps(result, default=str)
                function_response_parts.append(
                    types.Part.from_function_response(name=fc.name, response={"result": result_str})
                )
            contents.append(types.Content(role="user", parts=function_response_parts))
            confirmation = None
        return {"reply": "I took too many steps to answer that. Please try a simpler question.", "confirmation": confirmation}
    except Exception as e:
        return {"reply": "The AI assistant hit an error. Please try again in a moment. You can still use search, borrow and reserve from the Books page.", "confirmation": None}
