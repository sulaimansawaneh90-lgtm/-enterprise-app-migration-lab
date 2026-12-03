import os
from functools import wraps

import jwt
import psycopg
import requests
from flask import Flask, jsonify, request, Response

app = Flask(__name__)

SECRET_KEY = os.environ["JWT_SECRET_KEY"]
DATABASE_URL = os.environ["DATABASE_URL"]
DOCUMENT_STORAGE_URL = os.environ["DOCUMENT_STORAGE_URL"].rstrip("/")

DOCUMENT_STORAGE_TIMEOUT = 30


def get_db_connection():
    return psycopg.connect(DATABASE_URL)


def require_authentication(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        authorization = request.headers.get("Authorization", "")

        scheme, separator, token = authorization.partition(" ")

        if not separator or scheme.lower() != "bearer" or not token:
            return jsonify({"error": "Bearer token required"}), 401

        try:
            payload = jwt.decode(
                token,
                SECRET_KEY,
                algorithms=["HS256"],
                options={"require": ["exp", "sub"]}
            )

            request.user_id = int(payload["sub"])

        except (jwt.InvalidTokenError, ValueError, TypeError):
            return jsonify({"error": "Invalid or expired token"}), 401

        return function(*args, **kwargs)

    return wrapper


def document_storage_headers():
    authorization = request.headers.get("Authorization")

    return {
        "Authorization": authorization
    }


def handle_document_storage_error(error):
    app.logger.error("Document Storage request failed: %s", error)

    return jsonify({
        "error": "Document Storage service is unavailable"
    }), 503


@app.get("/health")
def health():
    try:
        with get_db_connection() as conn:
            conn.execute("SELECT 1")

        return jsonify({
            "status": "healthy",
            "service": "backend-api"
        }), 200

    except Exception:
        app.logger.exception("Backend health check failed")

        return jsonify({
            "status": "unhealthy",
            "service": "backend-api"
        }), 503


@app.get("/api/profile")
@require_authentication
def profile():
    try:
        with get_db_connection() as conn:
            user = conn.execute(
                """
                SELECT id, username, email, created_at
                FROM users
                WHERE id = %s
                """,
                (request.user_id,)
            ).fetchone()

        if not user:
            return jsonify({"error": "User not found"}), 404

        return jsonify({
            "id": user[0],
            "username": user[1],
            "email": user[2],
            "created_at": user[3].isoformat()
        }), 200

    except Exception:
        app.logger.exception("Profile retrieval failed")

        return jsonify({
            "error": "Unable to retrieve profile"
        }), 500


# --------------------------------------------------
# DOCUMENT STORAGE INTEGRATION
# --------------------------------------------------


@app.get("/api/documents")
@require_authentication
def list_documents():
    try:
        storage_response = requests.get(
            f"{DOCUMENT_STORAGE_URL}/documents",
            headers=document_storage_headers(),
            timeout=DOCUMENT_STORAGE_TIMEOUT
        )

        return Response(
            storage_response.content,
            status=storage_response.status_code,
            content_type=storage_response.headers.get(
                "Content-Type",
                "application/json"
            )
        )

    except requests.RequestException as error:
        return handle_document_storage_error(error)


@app.post("/api/documents")
@require_authentication
def upload_document():
    uploaded_file = request.files.get("file")

    if not uploaded_file:
        return jsonify({"error": "No file provided"}), 400

    try:
        storage_response = requests.post(
            f"{DOCUMENT_STORAGE_URL}/documents",
            headers=document_storage_headers(),
            files={
                "file": (
                    uploaded_file.filename,
                    uploaded_file.stream,
                    uploaded_file.content_type
                )
            },
            timeout=DOCUMENT_STORAGE_TIMEOUT
        )

        return Response(
            storage_response.content,
            status=storage_response.status_code,
            content_type=storage_response.headers.get(
                "Content-Type",
                "application/json"
            )
        )

    except requests.RequestException as error:
        return handle_document_storage_error(error)


@app.get("/api/documents/<document_id>")
@require_authentication
def download_document(document_id):
    try:
        storage_response = requests.get(
            f"{DOCUMENT_STORAGE_URL}/documents/{document_id}",
            headers=document_storage_headers(),
            timeout=DOCUMENT_STORAGE_TIMEOUT
        )

        response = Response(
            storage_response.content,
            status=storage_response.status_code,
            content_type=storage_response.headers.get(
                "Content-Type",
                "application/octet-stream"
            )
        )

        content_disposition = storage_response.headers.get(
            "Content-Disposition"
        )

        if content_disposition:
            response.headers["Content-Disposition"] = content_disposition

        return response

    except requests.RequestException as error:
        return handle_document_storage_error(error)


@app.delete("/api/documents/<document_id>")
@require_authentication
def delete_document(document_id):
    try:
        storage_response = requests.delete(
            f"{DOCUMENT_STORAGE_URL}/documents/{document_id}",
            headers=document_storage_headers(),
            timeout=DOCUMENT_STORAGE_TIMEOUT
        )

        return Response(
            storage_response.content,
            status=storage_response.status_code,
            content_type=storage_response.headers.get(
                "Content-Type",
                "application/json"
            )
        )

    except requests.RequestException as error:
        return handle_document_storage_error(error)


if __name__ == "__main__":
    app.run(port=5002)
