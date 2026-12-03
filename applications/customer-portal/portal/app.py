from datetime import timedelta

from flask_wtf.csrf import CSRFProtect
import os
from datetime import timedelta

import requests
from flask_wtf.csrf import CSRFProtect

from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

app = Flask(__name__)

app.secret_key = os.environ["PORTAL_SECRET_KEY"]

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    ),
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
    WTF_CSRF_TIME_LIMIT=3600,
)

csrf = CSRFProtect(app)


AUTH_SERVICE_URL = os.environ.get(
    "AUTH_SERVICE_URL",
    "http://authentication-service:5001"
)

BACKEND_API_URL = os.environ.get(
    "BACKEND_API_URL",
    "http://backend-api:5002"
)

REQUEST_TIMEOUT = 30


def get_auth_headers():
    token = session.get("access_token")

    return {
        "Authorization": f"Bearer {token}"
    }


def require_login():
    if not session.get("access_token"):
        flash("Please log in to continue.", "error")
        return redirect(url_for("login"))

    return None


def handle_expired_session(response):
    if response.status_code == 401:
        session.clear()
        flash("Your session has expired. Please log in again.", "error")
        return True

    return False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        try:
            response = requests.post(
                f"{AUTH_SERVICE_URL}/auth/register",
                json={
                    "username": username,
                    "email": email,
                    "password": password,
                },
                timeout=10,
            )

            if response.status_code == 201:
                flash(
                    "Account created successfully. Please log in.",
                    "success"
                )
                return redirect(url_for("login"))

            message = response.json().get(
                "error",
                "Registration failed."
            )
            flash(message, "error")

        except requests.RequestException:
            flash(
                "Authentication service is currently unavailable.",
                "error"
            )

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        try:
            response = requests.post(
                f"{AUTH_SERVICE_URL}/auth/login",
                json={
                    "username": username,
                    "password": password,
                },
                timeout=10,
            )

            if response.status_code == 200:
                data = response.json()

                session.clear()
                session.permanent = True
                session["access_token"] = data["access_token"]
                session["username"] = username

                flash("Login successful.", "success")
                return redirect(url_for("profile"))

            flash("Invalid username or password.", "error")

        except requests.RequestException:
            flash(
                "Authentication service is currently unavailable.",
                "error"
            )

    return render_template("login.html")


@app.route("/profile")
def profile():
    login_redirect = require_login()

    if login_redirect:
        return login_redirect

    try:
        response = requests.get(
            f"{BACKEND_API_URL}/api/profile",
            headers=get_auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if handle_expired_session(response):
            return redirect(url_for("login"))

        if response.status_code == 200:
            return render_template(
                "profile.html",
                profile=response.json(),
                username=session.get("username"),
            )

        flash("Unable to retrieve your profile.", "error")

    except requests.RequestException:
        flash("Backend API is currently unavailable.", "error")

    return redirect(url_for("index"))


# ---------------------------------------------
# DOCUMENT MANAGEMENT
# ---------------------------------------------

@app.route("/documents")
def documents():
    login_redirect = require_login()

    if login_redirect:
        return login_redirect

    try:
        response = requests.get(
            f"{BACKEND_API_URL}/api/documents",
            headers=get_auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if handle_expired_session(response):
            return redirect(url_for("login"))

        if response.status_code == 200:
            data = response.json()

            return render_template(
                "documents.html",
                documents=data.get("documents", []),
            )

        flash("Unable to retrieve your documents.", "error")

    except requests.RequestException:
        flash("Document service is currently unavailable.", "error")

    return render_template("documents.html", documents=[])


@app.route("/documents/upload", methods=["POST"])
def upload_document():
    login_redirect = require_login()

    if login_redirect:
        return login_redirect

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        flash("Please select a document to upload.", "error")
        return redirect(url_for("documents"))

    try:
        response = requests.post(
            f"{BACKEND_API_URL}/api/documents",
            headers=get_auth_headers(),
            files={
                "file": (
                    uploaded_file.filename,
                    uploaded_file.stream,
                    uploaded_file.content_type,
                )
            },
            timeout=REQUEST_TIMEOUT,
        )

        if handle_expired_session(response):
            return redirect(url_for("login"))

        if response.status_code == 201:
            flash("Document uploaded successfully.", "success")
        else:
            message = response.json().get(
                "error",
                "Document upload failed."
            )
            flash(message, "error")

    except requests.RequestException:
        flash("Document service is currently unavailable.", "error")

    return redirect(url_for("documents"))


@app.route("/documents/<document_id>/download")
def download_document(document_id):
    login_redirect = require_login()

    if login_redirect:
        return login_redirect

    try:
        response = requests.get(
            f"{BACKEND_API_URL}/api/documents/{document_id}",
            headers=get_auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if handle_expired_session(response):
            return redirect(url_for("login"))

        if response.status_code != 200:
            flash("Unable to download this document.", "error")
            return redirect(url_for("documents"))

        download_response = Response(
            response.content,
            status=200,
            content_type=response.headers.get(
                "Content-Type",
                "application/octet-stream"
            ),
        )

        content_disposition = response.headers.get(
            "Content-Disposition"
        )

        if content_disposition:
            download_response.headers["Content-Disposition"] = (
                content_disposition
            )

        return download_response

    except requests.RequestException:
        flash("Document service is currently unavailable.", "error")
        return redirect(url_for("documents"))


@app.route("/documents/<document_id>/delete", methods=["POST"])
def delete_document(document_id):
    login_redirect = require_login()

    if login_redirect:
        return login_redirect

    try:
        response = requests.delete(
            f"{BACKEND_API_URL}/api/documents/{document_id}",
            headers=get_auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if handle_expired_session(response):
            return redirect(url_for("login"))

        if response.status_code == 200:
            flash("Document deleted successfully.", "success")
        else:
            message = response.json().get(
                "error",
                "Document deletion failed."
            )
            flash(message, "error")

    except requests.RequestException:
        flash("Document service is currently unavailable.", "error")

    return redirect(url_for("documents"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return {
        "status": "healthy",
        "service": "customer-portal",
    }, 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
