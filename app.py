import os
import sqlite3
import hashlib
import io
from flask import Flask, render_template, request, flash, redirect, url_for, g
from PIL import Image

# --- App Configuration ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key_123'
DATABASE = 'users.db' 

# --- Database Functions ---

def get_db():
    """Opens a new database connection if one doesn't exist in the context."""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row  # This lets us access columns by name
    return db

@app.teardown_appcontext
def close_db(exception):
    """Closes the database again at the end of the request."""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    """Initializes the database and creates the 'users' table if it doesn't exist."""
    
    if not os.path.exists('schema.sql'):
        with open('schema.sql', 'w') as f:
            f.write("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                face_hash TEXT NOT NULL,
                fingerprint_hash TEXT NOT NULL
            );
            """)
            
    with app.app_context():
        db = get_db()
        with app.open_resource('schema.sql', mode='r') as f:
            db.cursor().executescript(f.read())
        db.commit()

# --- Hashing Function ---

def hash_image(image_file):
    """Reads an image file and returns its SHA-256 hash."""
    try:
        img = Image.open(image_file.stream)
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        image_bytes = buf.getvalue()
        sha256 = hashlib.sha256()
        sha256.update(image_bytes)
        return sha256.hexdigest()
    except Exception as e:
        print(f"Error hashing image: {e}")
        return None

# === Routes ===

@app.route('/')
@app.route('/home')
def home():
    """Renders the home page."""
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Handles user registration."""
    if request.method == 'POST':
        username = request.form['username']
        face_file = request.files.get('face_image')
        fingerprint_file = request.files.get('fingerprint_image')

        if not username or not face_file or not fingerprint_file:
            flash('All fields are required!', 'error')
            return redirect(url_for('register'))

        face_hash = hash_image(face_file)
        fingerprint_hash = hash_image(fingerprint_file)

        if not face_hash or not fingerprint_hash:
            flash('Error processing images. Please try again.', 'error')
            return redirect(url_for('register'))

        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (username, face_hash, fingerprint_hash) VALUES (?, ?, ?)",
                (username, face_hash, fingerprint_hash)
            )
            db.commit()
            flash(f"User '{username}' registered successfully!", 'success')
            return redirect(url_for('home'))
        except sqlite3.IntegrityError:
            flash(f"Username '{username}' already exists. Please choose another.", 'error')
            return redirect(url_for('register'))
        except Exception as e:
            flash(f"An error occurred: {e}", 'error')
            return redirect(url_for('register'))

    return render_template('register.html')


# === NEW VERIFICATION ROUTE ===
@app.route('/verify', methods=['GET', 'POST'])
def verify():
    """Handles Fused Face and Fingerprint Verification."""
    
    if request.method == 'POST':
        username = request.form['username']
        face_file = request.files.get('face_image')
        fingerprint_file = request.files.get('fingerprint_image')

        if not username or not face_file or not fingerprint_file:
            flash('All three fields are required!', 'error')
            return redirect(url_for('verify'))

        # Hash both uploaded images
        uploaded_face_hash = hash_image(face_file)
        uploaded_fingerprint_hash = hash_image(fingerprint_file)

        if not uploaded_face_hash or not uploaded_fingerprint_hash:
            flash('Error processing uploaded images.', 'error')
            return redirect(url_for('verify'))

        db = get_db()
        user = db.execute(
            "SELECT face_hash, fingerprint_hash FROM users WHERE username = ?", (username,)
        ).fetchone()

        if user is None:
            flash('Username not found.', 'error')
            return redirect(url_for('verify'))

        # Fused logic
        face_match = (user['face_hash'] == uploaded_face_hash)
        fingerprint_match = (user['fingerprint_hash'] == uploaded_fingerprint_hash)

        if face_match and fingerprint_match:
            flash('Verification Successful! Both face and fingerprint match.', 'success')
        elif face_match and not fingerprint_match:
            flash('Verification Failed. Fingerprint does not match.', 'error')
        elif not face_match and fingerprint_match:
            flash('Verification Failed. Face does not match.', 'error')
        else:
            flash('Verification Failed. Both face and fingerprint do not match.', 'error')
        
        return redirect(url_for('verify'))

    # For GET requests, show the new verify page
    return render_template('verify.html')
# === OLD /face and /fingerprint routes are GONE ===


@app.route('/about')
def about():
    """Renders the about page."""
    return render_template('about.html')

# === Main ===
if __name__ == '__main__':
    init_db() # Set up the database
    app.run(debug=True, port=8090)