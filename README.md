# SmartLib AI — Agentic AI Based Library Management System

A complete Flask + MongoDB library system with a Gemini-powered AI librarian agent that can search books, check availability, recommend books, show due dates/fines, summarise books, and (with your confirmation) reserve books.

## Features

**Students:** register/login, browse & search books, filter by category, book details with availability & AI summary, borrow (max 3, 14 days), return with fine (Rs. 10/day overdue), reservations for out-of-stock books, history/fines dashboard, interest-based recommendations, AI chatbot with reservation confirmation.

**Admin:** dashboard with live MongoDB counts, add/edit/delete books, view students, borrowings & reservations, mark returned, cancel reservations.

**AI Agent:** manual Gemini function calling (`google-genai` SDK), 8 predefined tools only, student identity always from Flask session, at most 5 tool rounds, last-10-messages chat history in session, confirmation UI for reserving.

## Library rules

- Loan period: **14 days**
- Fine: **Rs. 10 per overdue day**
- Max **3 books** borrowed at a time
- Reserve only when **0 copies available**; no duplicate active reservation
- Categories: Programming, Artificial Intelligence, Machine Learning, Computer Science, Science, Mathematics, Fiction, History, Education, General Knowledge

## Setup

### 1. Create MongoDB Atlas database
1. Go to [cloud.mongodb.com](https://cloud.mongodb.com) → create a free cluster.
2. **Database Access** → add a database user (username/password — you will need these).
3. **Network Access** → Add IP Address `0.0.0.0/0` (allow from anywhere, for school/demo use) or your current IP.
4. **Clusters → Connect → Drivers** → copy the connection string, e.g.
   `mongodb+srv://<user>:<password>@cluster0.mongodb.net/?retryWrites=true&w=majority`
   The app uses database `smartlib_ai` automatically.

### 2. Get a Gemini API key
1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey) → **Create API key**.
2. Copy it into `.env` as `GEMINI_API_KEY`. (Without it the site still runs; only AI chat/summary show “AI is not configured”.)

### 3. Configure environment
```bash
cp .env.example .env
```
Fill in `.env` (never commit it):
```
MONGO_URI=mongodb+srv://...
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.5-flash
SECRET_KEY=<any long random string>
ADMIN_NAME=Your Name
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=<strong password>
```

### 4. Install & run
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py
python app.py
```
Open http://127.0.0.1:5000

Exact commands (macOS/Linux):
```bash
pip install -r requirements.txt
python seed.py
python app.py
```
Windows: use `python -m venv .venv`, `.venv\Scripts\activate`, same commands.

`seed.py` inserts 27 sample books (some with 0 available copies for testing reservations) and creates the admin from `ADMIN_*` vars. Running it twice creates no duplicates (checks ISBN/title and admin email).

## Demo flow

**Student:** Register (pick interests like “Machine Learning”) → Login → Dashboard → Browse Books → open a book → Borrow it → check Dashboard (due date) → History → Return it. Open an out-of-stock book (e.g. *Clean Code*) → Reserve. Go to AI Assistant and try: “Do you have a Python book?”, “Recommend a machine learning book for me”, “Which books have I borrowed?”, “When are my books due?”, “Reserve Introduction to Algorithms for me” (click Confirm), “What is the fine for late return?”, “Summarise Clean Code”.

**Admin:** Login with the `ADMIN_EMAIL`/`ADMIN_PASSWORD` from `.env` → `/admin` dashboard (live counts) → Books → Add/Edit/Delete → Borrowings (mark returned) → Reservations (cancel).

## Project structure

```
SmartLib-AI/
├── app.py                  # app factory, blueprint registration, 404 handler
├── config.py               # env loading, library rules, categories
├── seed.py                 # 27 books + admin (idempotent)
├── requirements.txt
├── .env.example / .gitignore
├── agents/
│   ├── tools.py            # 8 predefined MongoDB tools (student id injected by backend)
│   └── library_agent.py    # Gemini manual function-calling loop, max 5 rounds
├── database/db.py          # MongoClient, indexes, ObjectId/date serialisation
├── routes/
│   ├── auth_routes.py      # register/login/logout, login_required, admin_required
│   ├── student_routes.py   # home, books, borrow/return/reserve, history, chatbot page, summary
│   ├── admin_routes.py     # admin dashboard, book CRUD, students/borrowings/reservations
│   └── agent_routes.py     # POST /api/chat, POST /api/chat/confirm
├── templates/              # base + all pages (Jinja)
└── static/css/style.css, static/js/main.js, static/js/chatbot.js
```

## Routes

`/` · `/register` `/login` `/logout` · `/dashboard` · `/books` `/books/<id>` · `POST /books/<id>/borrow|reserve|summary` · `POST /borrowings/<id>/return` · `POST /reservations/<id>/cancel` · `/history` · `/chatbot` · `POST /api/chat` `POST /api/chat/confirm` · `/admin` `/admin/books` `/admin/books/add` `/admin/books/<id>/edit` `POST /admin/books/<id>/delete` `/admin/students` `/admin/borrowings` `/admin/reservations`

## Database

Database `smartlib_ai`; collections `books`, `students`, `borrowings`, `reservations` with the fields specified in the brief. Indexes: unique `students.email`, unique partial `books.isbn`, text index on title/author/category/description, `borrowings.student_id/book_id`, `reservations.student_id/book_id`. Borrow/return use atomic `find_one_and_update` with copy-count conditions so two students cannot take the last copy; returning marks the oldest pending reservation `ready`.

## Notes & honest status

- The app validates `MONGO_URI`/`SECRET_KEY` at startup with a clear error; a missing `GEMINI_API_KEY` only disables AI features.
- Secrets are never sent to the frontend.
- **Not tested live:** MongoDB Atlas and Gemini were not available in the build environment, so live borrow/reserve/chat against your Atlas cluster and Gemini key still need your `.env` values. Run `python seed.py` then `python app.py` and follow the demo flow above to verify end-to-end.
