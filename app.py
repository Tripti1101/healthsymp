# app.py
import os
import json
import sqlite3
import requests
from flask import Flask, request, jsonify, send_from_directory, session, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# change this to a secure random value in real deployments
app.secret_key = os.environ.get("FLASK_SECRET", "change-this-secret-in-prod")

# Try importing the Gemini SDK (optional)
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except Exception:
    GENAI_AVAILABLE = False
    genai = None

def load_gemini_key():
    try:
        with open("apikey/gemini_key.txt", "r") as f:
            return f.read().strip()
    except Exception:
        return os.environ.get("GEMINI_API_KEY")

GEMINI_API_KEY = load_gemini_key()
if GENAI_AVAILABLE and GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
    except Exception:
        # ignore configure errors for now; call_gemini_llm will show a helpful message
        pass

# -------------------------
# Simple emergency check
# -------------------------
EMERGENCY_KEYWORDS = [
    "chest pain", "severe chest pain", "shortness of breath",
    "difficulty breathing", "severe bleeding", "loss of consciousness",
    "unconscious", "severe abdominal pain", "sudden weakness", "slurred speech"
]

def contains_emergency(text: str) -> bool:
    text = (text or "").lower()
    return any(kw in text for kw in EMERGENCY_KEYWORDS)

# -------------------------
# Prompt template
# -------------------------
PROMPT_TEMPLATE = """
You are a medical-information assistant for educational use only.
User Symptoms: "{symptoms}"

Task:
1) Suggest 2-4 possible conditions.
2) Suggest 3-6 simple next steps.
3) ALWAYS include: "This is not a medical diagnosis. For educational purposes only."
4) Output ONLY valid JSON with keys: conditions, next_steps, disclaimer.

Example:
{{
  "conditions": ["Condition A", "Condition B"],
  "next_steps": ["Step 1", "Step 2"],
  "disclaimer": "This is not a medical diagnosis. For educational purposes only."
}}
"""

# -------------------------
# Normalizer
# -------------------------
def normalize_output(candidate):
    """Return a canonical dict with keys: conditions (list), next_steps (list), disclaimer (str)."""
    if not isinstance(candidate, dict):
        return {
            "conditions": [str(candidate)[:300]],
            "next_steps": [],
            "disclaimer": "This is not a medical diagnosis. For educational purposes only."
        }
    conditions = candidate.get("conditions", [])
    next_steps = candidate.get("next_steps", [])
    disclaimer = candidate.get(
        "disclaimer",
        "This is not a medical diagnosis. For educational purposes only."
    )
    if not isinstance(conditions, list):
        conditions = [str(conditions)]
    if not isinstance(next_steps, list):
        next_steps = [str(next_steps)]
    # keep strings in conditions (frontend expects list of strings)
    conditions = [c if isinstance(c, str) else (c.get("name") if isinstance(c, dict) else str(c)) for c in conditions]
    return {
        "conditions": conditions,
        "next_steps": next_steps,
        "disclaimer": disclaimer
    }

# -------------------------
# Gemini call (SDK if available, otherwise REST fallback)
# -------------------------
def call_gemini_llm(symptoms: str):
    # Check API key / SDK availability
    if not GEMINI_API_KEY:
        return {"error": "Gemini API key not configured. Put key in apikey/gemini_key.txt or set GEMINI_API_KEY env var."}

    prompt = PROMPT_TEMPLATE.replace("{symptoms}", symptoms)

    # Try SDK first (if available)
    if GENAI_AVAILABLE:
        try:
            model = genai.GenerativeModel('gemini-2.5-flash')
            resp = model.generate_content(prompt)
            # SDK response may have .text or nested structure
            text = None
            if hasattr(resp, "text") and resp.text:
                text = resp.text
            else:
                # try to stringify common shapes
                try:
                    text = json.dumps(resp.__dict__)
                except Exception:
                    text = str(resp)
        except Exception as e:
            # best-effort extract details
            details = None
            try:
                details = getattr(e, "response", None) or getattr(e, "args", None) or str(e)
            except Exception:
                details = str(e)
            return {"error": "Gemini call failed", "details": str(details)}

    else:
        # SDK not installed -> use HTTP REST call
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent?key={GEMINI_API_KEY}"
            body = {"contents": [{"parts": [{"text": prompt}]}]}
            resp = requests.post(url, json=body, timeout=20)
        except requests.RequestException as e:
            return {"error": "Network request to Gemini failed.", "details": str(e)}

        # parse response JSON if possible
        try:
            data = resp.json()
        except Exception:
            return {"error": "Gemini returned non-JSON response.", "details": resp.text}

        if resp.status_code >= 400:
            # Extract readable error message
            try:
                # common shape: {"error": {"message":"..."}}
                if isinstance(data, dict) and "error" in data:
                    err_obj = data["error"]
                    if isinstance(err_obj, dict) and "message" in err_obj:
                        return {"error": "Gemini API error", "details": err_obj.get("message", json.dumps(err_obj, indent=2))}
                return {"error": "Gemini API error", "details": json.dumps(data, indent=2)}
            except Exception:
                return {"error": "Gemini API error", "details": str(data)}

        # Normal REST path: attempt to extract assistant text
        text = None
        try:
            candidates = data.get("candidates")
            if isinstance(candidates, list) and candidates:
                content = candidates[0].get("content", {}) if isinstance(candidates[0], dict) else {}
                parts = content.get("parts", []) if isinstance(content, dict) else []
                if isinstance(parts, list) and parts:
                    text = parts[0].get("text")
        except Exception:
            text = None

        if not text:
            # fallback: stringify response for debugging
            return {"error": "Unable to extract assistant text from Gemini response.", "details": json.dumps(data, indent=2)}

    # At this point we have `text` (string) from either SDK or REST, attempt to parse JSON out of it
    if not text:
        return {"error": "Empty response from Gemini."}

    # Try full JSON parse
    try:
        parsed = json.loads(text)
        return normalize_output(parsed)
    except Exception:
        pass

    # Try to find JSON substring
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start:end+1]
        try:
            parsed = json.loads(candidate)
            return normalize_output(parsed)
        except Exception:
            pass

    # Nothing JSON-parsable — return raw text as fallback
    return {
        "conditions": [text.strip()[:300]],
        "next_steps": [],
        "disclaimer": "This is not a medical diagnosis. For educational purposes only."
    }

# -------------------------
# Database (SQLite) helpers
# -------------------------
DB_PATH = "data/app.db"

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        db = g._database = sqlite3.connect(DB_PATH, check_same_thread=False)
        db.row_factory = sqlite3.Row
    return db

def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        name TEXT,
        age INTEGER,
        sex TEXT,
        chronic TEXT,
        emergency_contact TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        symptoms TEXT NOT NULL,
        result_summary TEXT,
        raw_result TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );
    """)
    db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    row = query_db("SELECT * FROM users WHERE id = ?", (uid,), one=True)
    if not row:
        return None
    user = dict(row)
    user.pop("password_hash", None)
    return user

# -------------------------
# Auth routes
# -------------------------
@app.route("/auth/register", methods=["POST"])
def auth_register():
    data = request.get_json() or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""

    if not username or not password:
        return jsonify({"error": "username and password required"}), 400

    if query_db("SELECT id FROM users WHERE username = ?", (username,), one=True):
        return jsonify({"error": "username already exists"}), 400

    pw_hash = generate_password_hash(password)
    db = get_db()
    cur = db.execute("""
        INSERT INTO users (username, password_hash, name, age, sex, chronic, emergency_contact)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (username, pw_hash, data.get("name"), data.get("age"), data.get("sex"),
          data.get("chronic"), data.get("emergency_contact")))
    db.commit()

    session["user_id"] = cur.lastrowid
    return jsonify({"ok": True, "user": {"id": cur.lastrowid, "username": username}})

@app.route("/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json() or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""

    row = query_db("SELECT * FROM users WHERE username = ?", (username,), one=True)
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "invalid username/password"}), 401

    session["user_id"] = row["id"]
    return jsonify({"ok": True, "user": {"id": row["id"], "username": username}})

@app.route("/auth/logout", methods=["POST"])
def auth_logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})

@app.route("/auth/me", methods=["GET", "POST"])
def auth_me():
    user = current_user()
    if not user:
        return jsonify({"error": "not authenticated"}), 401

    if request.method == "GET":
        return jsonify({"user": user})

    data = request.get_json() or {}
    db = get_db()
    db.execute("""
      UPDATE users SET name=?, age=?, sex=?, chronic=?, emergency_contact=? WHERE id=?
    """, (data.get("name"), data.get("age"), data.get("sex"),
          data.get("chronic"), data.get("emergency_contact"), user["id"]))
    db.commit()

    return jsonify({"ok": True})

# -------------------------
# History fetch
# -------------------------
@app.route("/auth/history", methods=["GET"])
def auth_history():
    user = current_user()
    if not user:
        return jsonify({"error": "not authenticated"}), 401
    rows = query_db("SELECT * FROM history WHERE user_id = ? ORDER BY created_at DESC LIMIT 100", (user["id"],))
    return jsonify({"history": [dict(r) for r in rows]})

# -------------------------
# Serve index
# -------------------------
@app.route("/")
def serve_index():
    return send_from_directory("templates", "index.html")

# -------------------------
# Main API: /api/check
# -------------------------
@app.route("/api/check", methods=["POST"])
def api_check():
    if not request.is_json:
        return jsonify({"error": "Expected JSON body with 'symptoms'."}), 400

    symptoms = request.json.get("symptoms", "")
    if not isinstance(symptoms, str) or not symptoms.strip():
        return jsonify({"error": "Symptoms cannot be empty."}), 400
    symptoms = symptoms.strip()

    # Emergency rule-based
    if contains_emergency(symptoms):
        out = {
            "conditions": ["Possible medical emergency"],
            "next_steps": [
                "Seek immediate medical attention.",
                "Call emergency services."
            ],
            "disclaimer": "This is not a medical diagnosis. For educational purposes only."
        }
        # save to history if logged in
        user = current_user()
        if user:
            db = get_db()
            db.execute("INSERT INTO history (user_id, symptoms, result_summary, raw_result) VALUES (?,?,?,?)",
                       (user["id"], symptoms, ", ".join(out.get("conditions", [])), json.dumps(out)))
            db.commit()
        return jsonify(out), 200

    # Call LLM
    output = call_gemini_llm(symptoms)

    # If there was an error from LLM, return 502 with details (JSON)
    if isinstance(output, dict) and output.get("error"):
        err = {"error": output.get("error")}
        if output.get("details"):
            err["details"] = output.get("details")
        if output.get("raw"):
            err["raw"] = output.get("raw")
        return jsonify(err), 502

    # Normalize and return
    final = normalize_output(output)

    # Save per-user history if logged in
    user = current_user()
    try:
        if user:
            db = get_db()
            # summary: comma-joined condition names
            summary = ", ".join([c if isinstance(c, str) else str(c) for c in final.get("conditions", [])])
            db.execute("INSERT INTO history (user_id, symptoms, result_summary, raw_result) VALUES (?,?,?,?)",
                       (user["id"], symptoms, summary, json.dumps(final)))
            db.commit()
    except Exception:
        # don't crash on history save errors
        pass

    return jsonify(final), 200

# -------------------------
# Global JSON error handler
# -------------------------
@app.errorhandler(Exception)
def handle_unexpected_error(e):
    try:
        msg = str(e)
    except Exception:
        msg = "Unknown server error"
    return jsonify({"error": "Internal server error", "details": msg}), 500

# -------------------------
# Init DB + run
# -------------------------
if __name__ == "__main__":
    with app.app_context():
        init_db()
    # run on 5002 by default (safe if 5000 busy); change port if you prefer
    app.run(host="0.0.0.0", port=5002, debug=False)
