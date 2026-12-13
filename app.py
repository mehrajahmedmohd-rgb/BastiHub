
import os
import json
import secrets
import sqlite3
import time
from pathlib import Path
from functools import wraps

from flask import (
    Flask,
    request,
    redirect,
    url_for,
    flash,
    render_template,
    session,
    jsonify
)

from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash

from database import initialize_database, get_connection


# ==========================================
# 1. FLASK APP CONFIGURATION
# ==========================================

app = Flask(__name__)

app.secret_key = os.environ.get("BASTIHUB_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError(
        "BASTIHUB_SECRET_KEY missing. "
        "Set the environment variable before starting Flask."
    )

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
ADMIN_CONFIG_FILE = BASE_DIR / "admin_config.json"

UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("BASTIHUB_HTTPS", "").lower() == "true"
)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

initialize_database()

# Community posts table
with get_connection() as connection:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Normal'
                CHECK(priority IN ('Normal', 'Important', 'Emergency')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


# ==========================================
# 2. FILE VALIDATION
# ==========================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


# ==========================================
# 3. ADMIN LOGIN PROTECTION
# ==========================================

def admin_required(view_function):
    @wraps(view_function)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))

        return view_function(*args, **kwargs)

    return wrapper


# ==========================================
# 4. INTRO PAGE
# ==========================================

@app.route("/")
def intro():
    return render_template("intro.html")


# ==========================================
# 5. HOMEPAGE
# ==========================================

@app.route("/home")
def home():
    return render_template("index.html")


# ==========================================
# 6. COMPLAINT REGISTRATION
# ==========================================

@app.route("/report", methods=["GET", "POST"])
def report():

    if request.method == "GET":
        return render_template("submit_complaint.html")

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    category = request.form.get("category", "").strip()
    location = request.form.get("location", "").strip()
    description = request.form.get("description", "").strip()

    valid_categories = {
        "Garbage",
        "Drainage",
        "Water Supply",
        "Electricity",
        "Roads",
        "Streetlights",
        "Sanitation",
        "Other"
    }

    if not all([name, phone, category, location, description]):
        flash("Please fill in all required fields.")
        return redirect(url_for("report"))

    if not phone.isdigit() or len(phone) != 10:
        flash("Please enter a valid 10-digit mobile number.")
        return redirect(url_for("report"))

    if category not in valid_categories:
        flash("Please select a valid complaint category.")
        return redirect(url_for("report"))

    # Optional complaint photo upload
    photo_path = None
    photo = request.files.get("photo")

    if photo and photo.filename:

        if not allowed_file(photo.filename):
            flash("Photo must be JPG, JPEG, PNG or WEBP.")
            return redirect(url_for("report"))

        safe_name = secure_filename(photo.filename)

        if not safe_name or "." not in safe_name:
            flash("Invalid photo filename.")
            return redirect(url_for("report"))

        extension = safe_name.rsplit(".", 1)[1].lower()
        saved_name = f"{secrets.token_hex(16)}.{extension}"

        try:
            photo.save(UPLOAD_FOLDER / saved_name)
        except OSError:
            app.logger.exception("Complaint photo upload failed.")
            flash("Could not save the photo. Please try again.")
            return redirect(url_for("report"))

        photo_path = f"uploads/{saved_name}"

    # Save complaint to SQLite
    complaint_id = "BH" + secrets.token_hex(4).upper()

    try:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO complaints (
                    complaint_id,
                    name,
                    phone,
                    category,
                    location,
                    description,
                    photo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    complaint_id,
                    name,
                    phone,
                    category,
                    location,
                    description,
                    photo_path
                )
            )

    except sqlite3.IntegrityError:
        if photo_path:
            uploaded_file = BASE_DIR / "static" / photo_path
            uploaded_file.unlink(missing_ok=True)

        app.logger.exception("Complaint database insert failed.")
        flash("Complaint could not be saved. Please try again.")
        return redirect(url_for("report"))

    return render_template(
        "complaint_success.html",
        complaint_id=complaint_id
    )


# ==========================================
# 7. ADMIN LOGIN
# ==========================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        try:
            with open(
                ADMIN_CONFIG_FILE, "r", encoding="utf-8"
            ) as file:
                admin_config = json.load(file)

            expected_username = admin_config.get("username", "")
            password_hash = admin_config.get("password_hash", "")

            username_valid = (
                bool(expected_username)
                and secrets.compare_digest(
                    username, expected_username
                )
            )

            password_valid = (
                bool(password_hash)
                and check_password_hash(password_hash, password)
            )

            if username_valid and password_valid:
                session.clear()
                session["is_admin"] = True
                session.permanent = False

                return redirect(url_for("admin_dashboard"))

        except (OSError, ValueError, TypeError):
            app.logger.exception(
                "Could not load BastiHub admin configuration."
            )

        flash("Invalid admin username or password.")

    return render_template("admin_login.html")


# ==========================================
# 8. ADMIN DASHBOARD
# ==========================================


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    with get_connection() as connection:
        complaints = connection.execute(
            """
            SELECT complaint_id, name, phone, category,
                   location, description, photo
            FROM complaints
            ORDER BY rowid DESC
            """
        ).fetchall()

    return render_template(
        "admin_dashboard.html",
        complaints=complaints
    )


# ==========================================
# 9. ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


# ==========================================
# 10. FILE SIZE ERROR
# ==========================================

@app.errorhandler(413)
def file_too_large(error):
    flash("Photo is too large. Maximum allowed size is 5 MB.")
    return redirect(url_for("report"))


# ==========================================
# 11. RUN SERVER
# ==========================================


# ==========================================
# COMMUNITY FEED — PUBLIC
# ==========================================

@app.route("/community")
def community():
    with get_connection() as connection:
        posts = connection.execute("""
            SELECT id, title, caption, image, created_at
            FROM community_posts
            ORDER BY id DESC
        """).fetchall()

    return render_template("community.html", posts=posts)


# ==========================================
# ADMIN — CREATE COMMUNITY POSTS
# ==========================================

@app.route("/admin/community", methods=["GET", "POST"])
@admin_required
def admin_community():

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        caption = request.form.get("caption", "").strip()
        photo = request.files.get("photo")
        image_path = None

        if not title or not caption:
            flash("Please enter both title and description.")
            return redirect(url_for("admin_community"))

        if len(title) > 150 or len(caption) > 3000:
            flash("Title or description is too long.")
            return redirect(url_for("admin_community"))

        if photo and photo.filename:
            if not allowed_file(photo.filename):
                flash("Use JPG, JPEG, PNG or WEBP images only.")
                return redirect(url_for("admin_community"))

            safe_name = secure_filename(photo.filename)

            if not safe_name or "." not in safe_name:
                flash("Invalid image filename.")
                return redirect(url_for("admin_community"))

            extension = safe_name.rsplit(".", 1)[1].lower()
            saved_name = f"{secrets.token_hex(16)}.{extension}"

            try:
                photo.save(UPLOAD_FOLDER / saved_name)
                image_path = f"uploads/{saved_name}"
            except OSError:
                app.logger.exception("Community image upload failed.")
                flash("Could not upload image.")
                return redirect(url_for("admin_community"))

        try:
            with get_connection() as connection:
                connection.execute("""
                    INSERT INTO community_posts (title, caption, image)
                    VALUES (?, ?, ?)
                """, (title, caption, image_path))

        except sqlite3.Error:
            if image_path:
                (BASE_DIR / "static" / image_path).unlink(
                    missing_ok=True
                )

            app.logger.exception("Could not save community post.")
            flash("Post could not be published.")
            return redirect(url_for("admin_community"))

        flash("Community post published successfully!")
        return redirect(url_for("admin_community"))

    with get_connection() as connection:
        posts = connection.execute("""
            SELECT id, title, caption, image, created_at
            FROM community_posts
            ORDER BY id DESC
        """).fetchall()

    return render_template("admin_community.html", posts=posts)


# ==========================================
# ADMIN — DELETE COMMUNITY POSTS
# ==========================================

@app.route("/admin/community/delete/<int:post_id>", methods=["POST"])
@admin_required
def delete_community_post(post_id):

    with get_connection() as connection:
        post = connection.execute("""
            SELECT image FROM community_posts WHERE id = ?
        """, (post_id,)).fetchone()

        if post is None:
            flash("Post not found.")
            return redirect(url_for("admin_community"))

        connection.execute("""
            DELETE FROM community_posts WHERE id = ?
        """, (post_id,))

    if post[0]:
        (BASE_DIR / "static" / post[0]).unlink(missing_ok=True)

    flash("Community post deleted.")
    return redirect(url_for("admin_community"))



# ==============================
# COMMUNITY ANNOUNCEMENTS
# ==============================

@app.route("/announcements")
def announcements():
    with get_connection() as connection:
        all_announcements = connection.execute("""
            SELECT id, title, message, priority, created_at
            FROM announcements
            ORDER BY
                CASE priority
                    WHEN 'Emergency' THEN 1
                    WHEN 'Important' THEN 2
                    ELSE 3
                END,
                id DESC
        """).fetchall()

    return render_template(
        "announcements.html",
        announcements=all_announcements
    )


@app.route("/admin/announcements", methods=["GET", "POST"])
@admin_required
def admin_announcements():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        message = request.form.get("message", "").strip()
        priority = request.form.get("priority", "Normal").strip()

        if not title or not message:
            flash("Please enter the title and announcement message.")
            return redirect(url_for("admin_announcements"))

        if len(title) > 150 or len(message) > 3000:
            flash("Title or message is too long.")
            return redirect(url_for("admin_announcements"))

        if priority not in ("Normal", "Important", "Emergency"):
            flash("Invalid announcement priority.")
            return redirect(url_for("admin_announcements"))

        with get_connection() as connection:
            connection.execute("""
                INSERT INTO announcements (title, message, priority)
                VALUES (?, ?, ?)
            """, (title, message, priority))

        flash("Announcement published successfully!")
        return redirect(url_for("admin_announcements"))

    with get_connection() as connection:
        all_announcements = connection.execute("""
            SELECT id, title, message, priority, created_at
            FROM announcements
            ORDER BY id DESC
        """).fetchall()

    return render_template(
        "admin_announcements.html",
        announcements=all_announcements
    )


@app.route("/admin/announcements/delete/<int:announcement_id>",
           methods=["POST"])
@admin_required
def delete_announcement(announcement_id):
    with get_connection() as connection:
        cursor = connection.execute("""
            DELETE FROM announcements WHERE id = ?
        """, (announcement_id,))

        deleted = cursor.rowcount

    if deleted:
        flash("Announcement deleted successfully!")
    else:
        flash("Announcement not found.")

    return redirect(url_for("admin_announcements"))


# ==========================================
# COMMUNITY COMMENTS — DATABASE
# ==========================================

with get_connection() as connection:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            name TEXT NOT NULL DEFAULT 'Guest',
            comment TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id)
                REFERENCES community_posts(id)
                ON DELETE CASCADE
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_community_comments_post_id
        ON community_comments(post_id, id)
    """)


# ==========================================
# COMMUNITY COMMENTS — GET COMMENTS
# ==========================================

@app.route(
    "/api/community/<int:post_id>/comments",
    methods=["GET"]
)
def get_community_comments(post_id):

    with get_connection() as connection:

        # Check whether the post exists
        post = connection.execute("""
            SELECT id
            FROM community_posts
            WHERE id = ?
        """, (post_id,)).fetchone()

        if post is None:
            return jsonify({
                "success": False,
                "error": "Community post not found."
            }), 404

        comments = connection.execute("""
            SELECT id, name, comment, created_at
            FROM community_comments
            WHERE post_id = ?
            ORDER BY id DESC
            LIMIT 100
        """, (post_id,)).fetchall()

    return jsonify({
        "success": True,
        "comments": [
            {
                "id": row[0],
                "name": row[1],
                "comment": row[2],
                "created_at": str(row[3])
            }
            for row in comments
        ]
    })


# ==========================================
# COMMUNITY COMMENTS — ADD COMMENT
# ==========================================

@app.route(
    "/api/community/<int:post_id>/comments",
    methods=["POST"]
)
def add_community_comment(post_id):

    # Read JSON request
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Invalid request."
        }), 400

    name = str(data.get("name", "Guest")).strip()
    comment = str(data.get("comment", "")).strip()

    # Validate name
    if not name:
        name = "Guest"

    if len(name) > 40:
        return jsonify({
            "success": False,
            "error": "Name must be 40 characters or fewer."
        }), 400

    # Validate comment
    if not comment:
        return jsonify({
            "success": False,
            "error": "Please enter a comment."
        }), 400

    if len(comment) > 1000:
        return jsonify({
            "success": False,
            "error": "Comment must be 1000 characters or fewer."
        }), 400

    # Basic per-session rate limit
    now = time.time()
    last_comment_time = session.get(
        "last_community_comment_time", 0
    )

    if now - last_comment_time < 3:
        return jsonify({
            "success": False,
            "error": "Please wait a few seconds before commenting again."
        }), 429

    # Check post and save comment
    with get_connection() as connection:

        post = connection.execute("""
            SELECT id
            FROM community_posts
            WHERE id = ?
        """, (post_id,)).fetchone()

        if post is None:
            return jsonify({
                "success": False,
                "error": "Community post not found."
            }), 404

        cursor = connection.execute("""
            INSERT INTO community_comments (
                post_id,
                name,
                comment
            )
            VALUES (?, ?, ?)
        """, (post_id, name, comment))

        comment_id = cursor.lastrowid

        saved_comment = connection.execute("""
            SELECT id, name, comment, created_at
            FROM community_comments
            WHERE id = ?
        """, (comment_id,)).fetchone()

    # Update session cooldown
    session["last_community_comment_time"] = now

    return jsonify({
        "success": True,
        "message": "Comment added successfully!",
        "comment": {
            "id": saved_comment[0],
            "name": saved_comment[1],
            "comment": saved_comment[2],
            "created_at": str(saved_comment[3])
        }
    }), 201


if __name__ == "__main__":
    app.run(debug=True)