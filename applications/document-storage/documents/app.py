import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import jwt
from flask import Flask, request, jsonify, send_file
from werkzeug.utils import secure_filename


app = Flask(__name__)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
STORAGE_PATH = Path(os.getenv("STORAGE_PATH", "/app/storage"))

MAX_FILE_SIZE = 10 * 1024 * 1024

app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE

ALLOWED_EXTENSIONS = {
    ".txt",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".csv",
    ".docx",
    ".xlsx",
}


# --------------------------------------------------
# Authentication
# --------------------------------------------------

def get_authenticated_user():
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        return None

    parts = auth_header.split()

    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None

    try:
        payload = jwt.decode(
            parts[1],
            JWT_SECRET_KEY,
            algorithms=["HS256"],
        )

        user_id = payload.get("sub")

        if not user_id:
            return None

        return str(user_id)

    except jwt.InvalidTokenError:
        return None


def require_authentication():
    user_id = get_authenticated_user()

    if not user_id:
        return None, jsonify({
            "error": "Invalid or missing authentication"
        }), 401

    return user_id, None, None


# --------------------------------------------------
# File validation
# --------------------------------------------------

def allowed_file(filename):
    extension = Path(filename).suffix.lower()

    return extension in ALLOWED_EXTENSIONS


def validate_file_content(file_path, extension):
    with open(file_path, "rb") as file:
        header = file.read(16)

    signatures = {
        ".pdf": b"%PDF-",
        ".png": b"\x89PNG\r\n\x1a\n",
        ".jpg": b"\xff\xd8\xff",
        ".jpeg": b"\xff\xd8\xff",
        ".xlsx": b"PK\x03\x04",
        ".docx": b"PK\x03\x04",
    }

    if extension in signatures:
        return header.startswith(signatures[extension])

    if extension in {".txt", ".csv"}:
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                file.read()

            return True

        except UnicodeDecodeError:
            return False

    return False


# --------------------------------------------------
# Storage
# --------------------------------------------------

def get_user_storage(user_id):
    user_directory = STORAGE_PATH / str(user_id)

    user_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    return user_directory


def get_metadata_path(user_id):
    return get_user_storage(user_id) / "metadata.json"


def load_metadata(user_id):
    metadata_path = get_metadata_path(user_id)

    if not metadata_path.exists():
        return {}

    try:
        with open(metadata_path, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        return {}


def save_metadata(user_id, metadata):
    metadata_path = get_metadata_path(user_id)

    # Create a temporary file in the same directory.
    # This allows atomic replacement.
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=metadata_path.parent,
        delete=False,
        suffix=".tmp",
    ) as temporary_file:

        json.dump(
            metadata,
            temporary_file,
            indent=4,
        )

        temporary_path = Path(temporary_file.name)

    # Atomically replace the existing metadata file.
    temporary_path.replace(metadata_path)


# --------------------------------------------------
# Health
# --------------------------------------------------

@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "document-storage",
        "status": "healthy",
    }), 200


# --------------------------------------------------
# Upload
# --------------------------------------------------

@app.route("/documents", methods=["POST"])
def upload_document():

    user_id, error_response, status_code = require_authentication()

    if error_response:
        return error_response, status_code

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    uploaded_file = request.files["file"]

    if not uploaded_file.filename:
        return jsonify({"error": "Filename is required"}), 400

    filename = secure_filename(uploaded_file.filename)

    if not filename:
        return jsonify({"error": "Invalid filename"}), 400

    if not allowed_file(filename):
        return jsonify({
            "error": "File type not allowed",
            "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
        }), 400

    user_directory = get_user_storage(user_id)

    document_id = str(uuid.uuid4())

    final_path = user_directory / document_id

    # Save upload to a temporary file first.
    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            dir=user_directory,
            delete=False,
            suffix=".upload",
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            uploaded_file.save(temporary_path)

        file_size = temporary_path.stat().st_size

        if file_size > MAX_FILE_SIZE:
            temporary_path.unlink(missing_ok=True)

            return jsonify({
                "error": "File exceeds the maximum allowed size of 10 MB"
            }), 413

        extension = Path(filename).suffix.lower()

        if not validate_file_content(
            temporary_path,
            extension,
        ):

            temporary_path.unlink(missing_ok=True)

            return jsonify({
                "error": "File content does not match the permitted file type"
            }), 400

        # Atomically move the validated temporary file
        # to its permanent UUID-based location.
        temporary_path.replace(final_path)

        metadata = load_metadata(user_id)

        document_metadata = {
            "document_id": document_id,
            "user_id": user_id,
            "filename": filename,
            "size_bytes": file_size,
            "uploaded_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        metadata[document_id] = document_metadata

        save_metadata(
            user_id,
            metadata,
        )

        return jsonify({
            "message": "Document uploaded successfully",
            "document_id": document_id,
            "filename": filename,
            "size_bytes": file_size,
        }), 201

    except Exception:

        if temporary_path and temporary_path.exists():
            temporary_path.unlink(missing_ok=True)

        # Remove the final file if metadata processing failed.
        if final_path.exists():
            final_path.unlink(missing_ok=True)

        app.logger.exception("Document upload failed")

        return jsonify({
            "error": "Document upload failed"
        }), 500


# --------------------------------------------------
# List documents
# --------------------------------------------------

@app.route("/documents", methods=["GET"])
def list_documents():

    user_id, error_response, status_code = require_authentication()

    if error_response:
        return error_response, status_code

    metadata = load_metadata(user_id)

    return jsonify({
        "count": len(metadata),
        "documents": list(metadata.values()),
    }), 200


# --------------------------------------------------
# Download
# --------------------------------------------------

@app.route("/documents/<document_id>", methods=["GET"])
def download_document(document_id):

    user_id, error_response, status_code = require_authentication()

    if error_response:
        return error_response, status_code

    try:
        uuid.UUID(document_id)

    except ValueError:
        return jsonify({
            "error": "Invalid document ID"
        }), 400

    metadata = load_metadata(user_id)

    document_metadata = metadata.get(document_id)

    if not document_metadata:
        return jsonify({
            "error": "Document not found"
        }), 404

    file_path = get_user_storage(user_id) / document_id

    if not file_path.exists():
        return jsonify({
            "error": "Document file not found"
        }), 404

    return send_file(
        file_path,
        as_attachment=True,
        download_name=document_metadata["filename"],
    )


# --------------------------------------------------
# Delete
# --------------------------------------------------

@app.route("/documents/<document_id>", methods=["DELETE"])
def delete_document(document_id):

    user_id, error_response, status_code = require_authentication()

    if error_response:
        return error_response, status_code

    try:
        uuid.UUID(document_id)

    except ValueError:
        return jsonify({
            "error": "Invalid document ID"
        }), 400

    metadata = load_metadata(user_id)

    if document_id not in metadata:
        return jsonify({
            "error": "Document not found"
        }), 404

    file_path = get_user_storage(user_id) / document_id

    if file_path.exists():
        file_path.unlink()

    del metadata[document_id]

    save_metadata(
        user_id,
        metadata,
    )

    return jsonify({
        "message": "Document deleted successfully",
        "document_id": document_id,
    }), 200


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5003,
        debug=False,
    )
