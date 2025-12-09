
---

# AI-Powered Healthcare Symptom Checker

Educational tool — not a medical diagnosis.

This project is a lightweight healthcare assistant built using Flask and Gemini AI. It analyzes user symptoms, suggests possible medical conditions, recommends next steps, detects emergencies, and supports user login with a medical profile system.

---

## Features

### AI Symptom Analysis

* Uses Google Gemini AI (Flash 2.5 model).
* Suggests probable medical conditions.
* Provides recommended next steps.
* Always includes an educational disclaimer.
* Parses and normalizes AI output into strict JSON.

### Emergency Detection

Automatically detects critical symptoms such as:

* chest pain
* unconsciousness
* difficulty breathing
* severe bleeding

If found, the system immediately responds with emergency instructions.

### User Authentication and Profiles

* Register, login, logout.
* Passwords hashed securely.
* User profile fields include:

  * name
  * age
  * sex
  * chronic illness
  * emergency contact

### Personal Medical History (Backend)

For logged-in users:

* Every symptom check is stored.
* Includes summary and timestamp.
* Data saved in SQLite database (`data/app.db`).

### Local History (Frontend)

For non-logged-in users:

* Stores last 5 queries using localStorage.
* No backend storage required.

### Frontend

* Clean and responsive layout.
* Pure HTML, CSS, JavaScript.
* Loader animation and proper input validation.

### Minimal and Organized Folder Structure

```
project/
│── app.py
│── requirements.txt
│── README.md
│── data/
│   └── app.db
│── apikey/
│   └── gemini_key.txt   (ignored by .gitignore)
│── static/
│   ├── style.css
│   └── script.js
│── templates/
│   └── index.html
```

---

## Tech Stack

### Backend

* Python
* Flask
* SQLite
* Google Gemini (google-generativeai)

### Frontend

* HTML
* CSS
* JavaScript

### Security

* Password hashing (werkzeug.security)
* Session authentication
* Secure .gitignore for API keys

---

## Installation

### 1. Clone the repository

```
git clone <repository_url>
cd project
```

### 2. Install dependencies

```
pip install -r requirements.txt
```

### 3. Add Gemini API Key

Create:

```
apikey/gemini_key.txt
```

Paste your key inside the file.

The `.gitignore` already hides this folder.

### 4. Initialize database

The database initializes automatically on first run.

### 5. Run the application

```
python app.py
```

The application runs on:

```
http://127.0.0.1:5002
```

---

## API Endpoints

### POST /auth/register

Registers a new user.

Example request:

```json
{
  "username": "test",
  "password": "abc123",
  "name": "User",
  "age": 22,
  "sex": "female",
  "chronic": "",
  "emergency_contact": ""
}
```

---

### POST /auth/login

Logs the user in.

---

### POST /auth/logout

Logs the user out.

---

### GET /auth/me

Fetch authenticated user details.

### POST /auth/me

Update user profile fields.

---

### POST /api/check

Analyzes symptoms using Gemini.

Example request:

```json
{
  "symptoms": "fever, headache, fatigue"
}
```

Example response:

```json
{
  "conditions": ["Common Cold", "Viral Fever"],
  "next_steps": ["Rest", "Hydration", "Paracetamol if needed"],
  "disclaimer": "This is not a medical diagnosis. For educational purposes only."
}
```

---

## How It Works

1. User submits symptom text.
2. Backend checks for emergency keywords.
3. Gemini API is called with a strict JSON instruction prompt.
4. Output is parsed, validated, and normalized.
5. Result returned to frontend in clean JSON.
6. Result stored locally (for guests) or in database (for logged-in users).

---

## Limitations

* Not a real medical diagnostic system.
* Requires stable internet connection for Gemini API.
* AI output may occasionally need normalization fallback.

---

## Future Improvements

* Multi-language support.
* Severity scoring system.
* Visual charts of user history.
* Downloadable reports.

---

