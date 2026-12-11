from flask import Flask, render_template
from config import SECRET_KEY, validate_required_config
from database.db import get_db
from routes.auth_routes import auth_bp
from routes.student_routes import student_bp
from routes.admin_routes import admin_bp
from routes.agent_routes import agent_bp

validate_required_config()

app = Flask(__name__)
app.secret_key = SECRET_KEY

app.register_blueprint(auth_bp)
app.register_blueprint(student_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(agent_bp)


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


# Ensure indexes when DB is reachable (lazy MongoClient otherwise)
try:
    get_db()
except Exception as e:
    print(f"Warning: database not reachable at startup: {e}")


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)

