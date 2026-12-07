import os, sqlite3, uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, abort, flash, send_from_directory
from werkzeug.utils import secure_filename
from PIL import Image, UnidentifiedImageError
from engine import generate_image, EngineUnavailable

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("STUDIO_DATA_DIR", BASE / "private_data"))
UPLOADS = DATA / "uploads"
OUTPUTS = DATA / "outputs"
for folder in (DATA, UPLOADS, OUTPUTS):
    folder.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("STUDIO_SECRET_KEY", "CHANGE-ME-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
DB = DATA / "studio.sqlite3"
ALLOWED = {".png", ".jpg", ".jpeg", ".webp"}

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS images (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, prompt TEXT NOT NULL,
            created_at TEXT NOT NULL, status TEXT NOT NULL, error TEXT
        )""")
init_db()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("authenticated"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def validate_image(file_storage):
    if not file_storage or not file_storage.filename:
        raise ValueError("Upload both reference images.")
    ext = Path(secure_filename(file_storage.filename)).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError("Use PNG, JPG, JPEG, or WEBP images.")
    name = f"{uuid.uuid4().hex}{ext}"
    path = UPLOADS / name
    file_storage.save(path)
    try:
        with Image.open(path) as im:
            im.verify()
    except (UnidentifiedImageError, OSError):
        path.unlink(missing_ok=True)
        raise ValueError("That upload is not a valid image.")
    return path

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        configured = os.environ.get("STUDIO_PASSWORD")
        if not configured:
            flash("Set STUDIO_PASSWORD in your environment before logging in.")
        elif request.form.get("password", "") == configured:
            session.clear()
            session["authenticated"] = True
            return redirect(url_for("index"))
        else:
            flash("Incorrect password.")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def index():
    with db() as c:
        images = c.execute("SELECT * FROM images ORDER BY created_at DESC").fetchall()
    return render_template("index.html", images=images, engine=os.environ.get("IMAGE_ENGINE", "disabled"))

@app.route("/generate", methods=["POST"])
@login_required
def generate():
    prompt = request.form.get("prompt", "").strip()
    negative_prompt = request.form.get("negative_prompt", "").strip()
    if not prompt:
        flash("Enter a prompt first.")
        return redirect(url_for("index"))
    if len(prompt) > 4000 or len(negative_prompt) > 2000:
        flash("Prompt is too long.")
        return redirect(url_for("index"))
    if request.form.get("consent") != "yes":
        flash("Confirm you have rights and consent to use the uploaded reference images.")
        return redirect(url_for("index"))

    face_path = body_path = None
    image_id = uuid.uuid4().hex
    try:
        face_path = validate_image(request.files.get("face_reference"))
        body_path = validate_image(request.files.get("body_reference"))
        # Synchronous starter; CPU diffusion can time out. Use a dedicated worker
        # if the selected hosting environment supports long-running jobs.
        result_path = generate_image(
            face_reference=face_path,
            composition_reference=body_path,
            prompt=prompt,
            negative_prompt=negative_prompt,
            output_dir=OUTPUTS,
            image_id=image_id,
        )
        with db() as c:
            c.execute("INSERT INTO images VALUES (?, ?, ?, ?, ?, ?)",
                      (image_id, result_path.name, prompt,
                       datetime.now(timezone.utc).isoformat(), "complete", None))
        flash("Image generated.")
    except (ValueError, EngineUnavailable) as e:
        flash(str(e))
    except Exception:
        app.logger.exception("Generation failed")
        flash("Generation failed. Check the web app error log; private details are not shown here.")
    finally:
        for p in (face_path, body_path):
            if p:
                p.unlink(missing_ok=True)
    return redirect(url_for("index"))

@app.route("/image/<image_id>")
@login_required
def image(image_id):
    with db() as c:
        row = c.execute("SELECT filename FROM images WHERE id=?", (image_id,)).fetchone()
    if not row:
        abort(404)
    return send_from_directory(OUTPUTS, row["filename"], as_attachment=False)

@app.route("/delete/<image_id>", methods=["POST"])
@login_required
def delete_image(image_id):
    with db() as c:
        row = c.execute("SELECT filename FROM images WHERE id=?", (image_id,)).fetchone()
        if row:
            (OUTPUTS / row["filename"]).unlink(missing_ok=True)
            c.execute("DELETE FROM images WHERE id=?", (image_id,))
    flash("Image deleted.")
    return redirect(url_for("index"))

@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response

if __name__ == "__main__":
    app.run(debug=True)
