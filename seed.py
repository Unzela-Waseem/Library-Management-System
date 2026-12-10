from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
import config
from database.db import get_db

config.validate_required_config()
db = get_db()

BOOKS = [
    ("Python Crash Course", "Eric Matthes", "Programming", "A hands-on introduction to Python covering variables, loops, functions, classes and popular libraries. Practical projects help beginners build real programs step by step.", "9781593279288", 5, 5, "P-01"),
    ("Automate the Boring Stuff with Python", "Al Sweigart", "Programming", "Teaches Python through practical automation tasks such as working with files, spreadsheets and web pages. Ideal for beginners who learn best by doing useful things quickly.", "9781595935452", 4, 4, "P-02"),
    ("Clean Code", "Robert C. Martin", "Programming", "A handbook of agile software craftsmanship that explains how to write readable, maintainable code. Covers naming, functions, comments and refactoring with many concrete examples.", "9780132350884", 3, 0, "P-03"),
    ("Introduction to Algorithms", "Thomas H. Cormen", "Computer Science", "The classic algorithms textbook covering sorting, data structures, dynamic programming and graph algorithms. Rigorous explanations with pseudocode make it a standard university reference.", "9780262033848", 2, 0, "CS-01"),
    ("Artificial Intelligence: A Modern Approach", "Stuart Russell and Peter Norvig", "Artificial Intelligence", "The leading AI textbook covering search, knowledge representation, machine learning and robotics. Balances theory with real-world applications and historical context.", "9780134610993", 3, 3, "AI-01"),
    ("Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow", "Aurélien Géron", "Machine Learning", "A practical guide to building machine learning systems using Python libraries. Includes end-to-end projects, from data preparation to training and deploying deep learning models.", "9781098125974", 4, 4, "ML-01"),
    ("Deep Learning", "Ian Goodfellow, Yoshua Bengio and Aaron Courville", "Machine Learning", "A comprehensive mathematical introduction to deep learning covering neural networks, optimisation and applications. Trusted reference for researchers and advanced practitioners.", "9780262035613", 2, 2, "ML-02"),
    ("Pattern Recognition and Machine Learning", "Christopher Bishop", "Machine Learning", "Explains probabilistic approaches to machine learning including Bayesian methods and neural networks. Clear mathematics with exercises suitable for graduate study.", "9780387310732", 2, 0, "ML-03"),
    ("The Pragmatic Programmer", "Andrew Hunt and David Thomas", "Programming", "Classic advice on software craftsmanship, from career and teamwork to coding techniques and automation. Remains influential for professional developers at every level.", "9780135957059", 3, 3, "P-04"),
    ("Eloquent JavaScript", "Marijn Haverbeke", "Programming", "A modern introduction to JavaScript covering language fundamentals, browser programming and functional style. Includes interactive exercises in every chapter.", "9781593279509", 4, 4, "P-05"),
    ("Learning React", "Alex Banks and Eve Porcello", "Programming", "Introduces React concepts such as components, hooks and state management through hands-on examples. Helps developers build modern interactive web interfaces.", "9781492051725", 3, 3, "P-06"),
    ("Node.js Design Patterns", "Mario Casciaro and Luciano Mammino", "Programming", "Explains scalable server-side JavaScript using proven design patterns for Node.js. Covers streams, events and microservices with practical code examples.", "9781839214110", 2, 2, "P-07"),
    ("Database System Concepts", "Abraham Silberschatz", "Computer Science", "Covers relational databases, SQL, transaction management and database design. Widely used textbook that blends theory with practical database administration.", "9780078022157", 3, 3, "CS-02"),
    ("Operating System Concepts", "Abraham Silberschatz", "Computer Science", "Introduces operating system principles including processes, memory management and file systems. Rich case studies illustrate concepts used in real systems.", "9781118063330", 3, 3, "CS-03"),
    ("Computer Networking: A Top-Down Approach", "James Kurose and Keith Ross", "Computer Science", "Explains networking from the application layer down to the link layer, covering TCP/IP, DNS and wireless networks. Accessible writing with many diagrams.", "9780133594140", 2, 0, "CS-04"),
    ("Calculus: Early Transcendentals", "James Stewart", "Mathematics", "A clear calculus textbook covering limits, derivatives, integrals and multivariable calculus. Worked examples and applications make concepts approachable for students.", "9781285741550", 4, 4, "M-01"),
    ("Linear Algebra and Its Applications", "David C. Lay", "Mathematics", "Introduces vectors, matrices, linear transformations and eigenvalues with geometric intuition. Essential background for machine learning and data science.", "9780321982384", 3, 3, "M-02"),
    ("Discrete Mathematics and Its Applications", "Kenneth Rosen", "Mathematics", "Covers logic, combinatorics, graph theory and number theory foundational to computer science. Many examples connect theory to computing problems.", "9780073383095", 2, 2, "M-03"),
    ("A Brief History of Time", "Stephen Hawking", "Science", "Explores cosmology, black holes and the nature of time for general readers. Hawking explains deep physics ideas without heavy mathematics.", "9780553380163", 5, 5, "S-01"),
    ("The Selfish Gene", "Richard Dawkins", "Science", "Presents evolution from the gene's-eye view and explains altruism and natural selection clearly. A landmark popular science book that changed how evolution is discussed.", "9780198788607", 3, 3, "S-02"),
    ("Sapiens: A Brief History of Humankind", "Yuval Noah Harari", "History", "Traces human history from ancient times to modern societies, examining myths, money and empires. A sweeping narrative about how shared stories shaped the world.", "9780062316097", 4, 0, "H-01"),
    ("Educated", "Tara Westover", "Education", "A memoir about growing up without formal schooling and later earning a PhD. It reflects on education, family loyalty and self-transformation.", "9780399590504", 3, 3, "E-01"),
    ("Atomic Habits", "James Clear", "General Knowledge", "Shows how small daily habits compound into remarkable results. Practical systems for building good habits and breaking bad ones using behavioural science.", "9780735211292", 6, 6, "G-01"),
    ("To Kill a Mockingbird", "Harper Lee", "Fiction", "A novel set in the American South following Scout Finch as her father Atticus defends an innocent man. Explores justice, conscience and childhood innocence.", "9780061120084", 4, 4, "F-01"),
    ("1984", "George Orwell", "Fiction", "A dystopian novel about a totalitarian society that controls truth and language. Orwell's warning about surveillance and power remains strikingly relevant.", "9780451524935", 5, 0, "F-02"),
    ("Pride and Prejudice", "Jane Austen", "Fiction", "Follows Elizabeth Bennet as she navigates love, class and reputation in Regency England. Witty dialogue and sharp social observation define the classic romance.", "9780141439518", 3, 3, "F-03"),
    ("The Alchemist", "Paulo Coelho", "Fiction", "A fable about Santiago, an Andalusian shepherd boy searching for treasure and his personal legend. Simple prose carries themes of dreams and perseverance.", "9780061122415", 4, 4, "F-04"),
]


def seed_books():
    now = datetime.now(timezone.utc)
    added = 0
    for title, author, category, description, isbn, total, available, shelf in BOOKS:
        existing = db.books.find_one({"$or": [{"isbn": isbn}, {"title": title}]})
        if existing:
            continue
        db.books.insert_one({
            "title": title, "author": author, "category": category, "description": description,
            "isbn": isbn, "total_copies": total, "available_copies": available, "shelf": shelf,
            "cover_url": "", "summary": "", "created_at": now, "updated_at": now,
        })
        added += 1
    print(f"Books: added {added}, skipped {len(BOOKS) - added} existing.")


def seed_admin():
    name, email, password = config.ADMIN_NAME, config.ADMIN_EMAIL.lower() if config.ADMIN_EMAIL else "", config.ADMIN_PASSWORD
    if not name or not email or not password:
        print("Admin skipped: ADMIN_NAME, ADMIN_EMAIL and ADMIN_PASSWORD must all be set in .env to create the admin account.")
        return
    if db.students.find_one({"email": email}):
        print(f"Admin skipped: a user with email {email} already exists.")
        return
    db.students.insert_one({
        "name": name, "email": email, "password_hash": generate_password_hash(password),
        "role": "admin", "interests": [], "created_at": datetime.now(timezone.utc),
    })
    print(f"Admin created: {email}")


if __name__ == "__main__":
    seed_books()
    seed_admin()
    print("Seeding complete.")
