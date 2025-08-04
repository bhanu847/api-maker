import os
import cv2
import pytesseract
import numpy as np
import secrets
from flask import Flask, jsonify, request, send_from_directory, render_template, render_template_string
from flask_cors import CORS
from functools import wraps
from datetime import datetime

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = 'upload'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

api_users = {
    "admin-key": {
        "user": "admin",
        "role": "admin",
        "limit": 100,
        "requests": []
    },
    "demo-key": {
        "user": "demo",
        "role": "user",
        "limit": 10,
        "requests": []
    }
}

# Decorator for API key and rate limiting

def require_api_key(role_required=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            api_key = request.headers.get("x-api-key")
            user = api_users.get(api_key)
            if not user:
                return jsonify({"error": "Unauthorized"}), 401

            if role_required and user["role"] != role_required:
                return jsonify({"error": "Forbidden"}), 403

            now = datetime.utcnow()
            user["requests"] = [t for t in user["requests"] if (now - t).seconds < 3600]
            if len(user["requests"]) >= user["limit"]:
                return jsonify({"error": "Rate limit exceeded"}), 429

            user["requests"].append(now)
            return f(*args, **kwargs)
        return wrapper
    return decorator



def image_prepro(image_path):
    image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    _, processed_image = cv2.threshold(image, 150, 255, cv2.THRESH_BINARY_INV)
    return processed_image


@app.route('/upload', methods=['POST'])
@require_api_key()
def upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Filename is empty'}), 400

    file_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(file_path)

    processed_image = image_prepro(file_path)
    extracted_text = pytesseract.image_to_string(processed_image)

    return jsonify({'text': extracted_text})



@app.route('/upload/<filename>', methods=['GET'])
def get_upload_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)



@app.route('/create-key', methods=['POST'])
@require_api_key(role_required='admin')
def create_key():
    data = request.json or {}
    username = data.get("user")
    role = data.get("role", "user")
    limit = int(data.get("limit", 10))

    if not username:
        return jsonify({"error": "Username is required"}), 400

    new_key = secrets.token_hex(16)
    api_users[new_key] = {
        "user": username,
        "role": role,
        "limit": limit,
        "requests": []
    }

    return jsonify({
        "api_key": new_key,
        "user": username,
        "role": role,
        "limit": limit
    }), 201


@app.route('/get-key-form', methods=['GET'])
def get_key_form():
    return render_template('get_key_form.html')


@app.route('/get-key-form', methods=['POST'])
def submit_key_form():
    username = request.form.get('user')
    role = request.form.get('role', 'user')
    limit = int(request.form.get('limit', 10))

    if not username:
        return render_template('get_key_form.html', error="Username is required")

    new_key = secrets.token_hex(16)
    api_users[new_key] = {
        "user": username,
        "role": role,
        "limit": limit,
        "requests": []
    }

    return render_template('get_key_form.html', api_key=new_key)


@app.route('/')
def index():
    return """
    <h3>Welcome!</h3>
    <p>Visit <a href='/get-key-form'>/get-key-form</a> to request an API key.<br>
    Visit <a href='/upload-ui'>/upload-ui</a> to use the OCR tool.</p>
    """


UPLOAD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>OCR Upload</title>
    <style>
        body { font-family: Arial; background: #f4f4f4; padding: 20px; }
        form { background: #fff; padding: 20px; max-width: 400px; margin: auto; border-radius: 8px; box-shadow: 0 0 10px #ccc; }
        input, textarea, button { width: 100%; padding: 10px; margin: 10px 0; }
        textarea { height: 150px; }
    </style>
</head>
<body>
    <form method="post" enctype="multipart/form-data">
        <h2>Upload Image for OCR</h2>
        <input type="text" name="api_key" placeholder="Enter your API key" required />
        <input type="file" name="file" required />
        <button type="submit">Extract Text</button>
        {% if text %}<textarea readonly>{{ text }}</textarea>{% endif %}
        {% if error %}<div style="color:red">{{ error }}</div>{% endif %}
    </form>
</body>
</html>
"""

@app.route('/upload-ui', methods=['GET', 'POST'])
def upload_ui():
    if request.method == 'POST':
        file = request.files.get('file')
        api_key = request.form.get('api_key')

        if not file or file.filename == '':
            return render_template_string(UPLOAD_HTML, error="No file provided")

        if not api_key or api_key not in api_users:
            return render_template_string(UPLOAD_HTML, error="Invalid API Key")

        path = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(path)

        processed = image_prepro(path)
        extracted = pytesseract.image_to_string(processed)

        return render_template_string(UPLOAD_HTML, text=extracted)

    return render_template_string(UPLOAD_HTML)


if __name__ == '__main__':
    app.run(debug=True)


