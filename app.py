import os
import secrets
from collections import deque
from threading import Lock
from time import monotonic
from flask import session
import io
import json
import sqlite3
import uuid
from pathlib import Path
from contextlib import closing
from dotenv import load_dotenv
from flask import Flask, request, render_template, url_for, abort, send_from_directory
from PIL import Image, ImageOps
from werkzeug.utils import secure_filename
import vision

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')
app = Flask(__name__)
LIMIT = 5 * 1024**2
app.config.update(MAX_CONTENT_LENGTH=LIMIT + 65536, TRUSTED_HOSTS=['localhost', '127.0.0.1'])
PUBLIC = os.getenv('PUBLIC_APP') == '1' or bool(os.getenv('RENDER'))
app.config.update(SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32),
                  SESSION_COOKIE_SECURE=PUBLIC, SESSION_COOKIE_SAMESITE='Lax',
                  PUBLIC_APP=PUBLIC)
if PUBLIC:
    app.config['TRUSTED_HOSTS'] = None
requests_window = deque()
lock = Lock()


def visitor():
    if not app.config['PUBLIC_APP']:
        return 'local'
    if 'visitor' not in session:
        session['visitor'] = secrets.token_hex(24)
        session.permanent = True
    return session['visitor']


def quota_available():
    # The Render blueprint uses one process. Cap aggregate AI calls across visitors.
    if not app.config['PUBLIC_APP']:
        return True
    now = monotonic()
    with lock:
        while requests_window and requests_window[0][0] <= now - 60:
            requests_window.popleft()
        if len(requests_window) >= 12 or sum(v == visitor() for _, v in requests_window) >= 5:
            return False
        requests_window.append((now, visitor()))
        return True


DATA = ROOT / 'database'
NONLEAF = 'The uploaded image does not appear to contain a plant leaf. Please upload a clear image of a leaf.'


def connect():
    db = sqlite3.connect(DATA / 'plant_disease.db')
    db.row_factory = sqlite3.Row
    return db


def initialize():
    (DATA / 'images').mkdir(exist_ok=True, parents=True)
    with closing(connect()) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS analysis_history (
            id INTEGER PRIMARY KEY, image_filename TEXT UNIQUE, plant_name TEXT,
            health_status TEXT, disease_name TEXT, confidence TEXT, symptoms TEXT,
            causes TEXT, treatment TEXT, prevention TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')

        columns = [r[1] for r in db.execute('PRAGMA table_info(analysis_history)')]
        if 'owner' not in columns:
            db.execute("ALTER TABLE analysis_history ADD COLUMN owner TEXT DEFAULT 'local'")
        db.execute("CREATE INDEX IF NOT EXISTS by_owner ON analysis_history(owner,id)")
        db.commit()


initialize()


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.after_request
def privacy(response):
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    return response


@app.before_request
def protect():
    if request.method == 'POST' and request.headers.get('X-Leaf-App') != '1':
        abort(403)


@app.errorhandler(413)
def oversized(_=None):
    return {'error': 'Choose an image of 5 MB or less.'}, 413


@app.errorhandler(vision.ServiceError)
def unavailable(exc):
    return {'error': str(exc)}, 503


@app.get('/')
def home():
    return render_template('index.html')


@app.get('/about')
def about():
    return render_template('about.html')


@app.get('/history')
def history():
    with closing(connect()) as db:
        rows = db.execute('SELECT id,created_at,plant_name,disease_name,health_status,confidence FROM analysis_history WHERE owner=? ORDER BY id DESC', (visitor(),)).fetchall()
    return render_template('history.html', rows=rows)


def record(num):
    with closing(connect()) as db:
        row = db.execute('SELECT * FROM analysis_history WHERE id=? AND owner=?', (num, visitor())).fetchone()
    if not row:
        abort(404)
    report = {k: row[k] for k in vision.FIELDS}
    for k in vision.LISTS:
        report[k] = json.loads(row['causes' if k == 'possible_causes' else k])
    return row, report


@app.get('/result/<int:num>')
def result(num):
    row, report = record(num)
    return render_template('result.html', row=row, report=report, languages=vision.LANGS)


@app.get('/image/<int:num>')
def image(num):
    row, _ = record(num)
    return send_from_directory(DATA / 'images', row['image_filename'])


@app.post('/translate/<int:num>/<lang>')
def translate(num, lang):
    if lang not in vision.LANGS:
        abort(400)
    _, report = record(num)
    if lang != 'en' and not quota_available():
        return {'error': 'Too many AI requests. Try again in one minute.'}, 429
    return report if lang == 'en' else vision.translate(report, lang)


@app.post('/analyze')
def analyze():
    file = request.files.get('image')
    if not file:
        return {'error': 'Please select a leaf image.'}, 400
    suffix = Path(secure_filename(file.filename)).suffix.lower()
    formats = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG'}
    if suffix not in formats:
        return {'error': 'Use a JPG, JPEG or PNG image.'}, 400
    raw = file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        return oversized()
    try:
        with Image.open(io.BytesIO(raw), formats=['JPEG', 'PNG']) as img:
            if img.format != formats[suffix] or img.width * img.height > 20000000 or getattr(img, 'is_animated', False):
                raise ValueError
            img.thumbnail((1280, 1280))
            clean = ImageOps.exif_transpose(img).convert('RGB')
            clean.info.clear()
            buf = io.BytesIO()
            clean.save(buf, 'JPEG', quality=88)
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError, OverflowError):
        return {'error': 'Use a valid still JPEG or PNG up to 20 megapixels with the correct extension.'}, 400
    photo = buf.getvalue()
    if not quota_available():
        return {'error': 'Too many AI requests. Try again in one minute.'}, 429
    report = vision.generate(vision.PROMPT, photo)
    if report is None:
        return {'error': NONLEAF}, 422
    path = DATA / 'images' / (uuid.uuid4().hex + '.jpg')
    try:
        path.write_bytes(photo)
        values = [visitor(), path.name] + [report[k] for k in vision.FIELDS]
        values.extend(json.dumps(report[k]) for k in vision.LISTS)
        with closing(connect()) as db, db:
            num = db.execute('''INSERT INTO analysis_history
                (owner,image_filename,plant_name,health_status,disease_name,confidence,symptoms,causes,treatment,prevention)
                VALUES (?,?,?,?,?,?,?,?,?,?)''', values).lastrowid
    except (OSError, sqlite3.Error):
        path.unlink(missing_ok=True)
        return {'error': 'Could not save the report. Check disk space and permissions.'}, 500
    return {'url': url_for('result', num=num)}


if __name__ == '__main__':
    app.run(host='127.0.0.1', debug=False)
