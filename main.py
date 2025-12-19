from flask import Flask, render_template, request, session, redirect, url_for, jsonify, send_file
from flask_socketio import join_room, leave_room, send, SocketIO, emit
from functools import wraps
from datetime import datetime
import os
from cryptography.fernet import Fernet
from base64 import b64encode, b64decode
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from werkzeug.utils import secure_filename
import io
import json
from user_manager import UserManager
from room_manager import RoomManager
app = Flask(__name__)
app.config['SECRET_KEY'] = 'hjhjsdahhds'
socketio = SocketIO(app)
user_manager = UserManager()
room_manager = RoomManager()
rooms = {}
UPLOAD_DIR = 'rooms'
app.config['UPLOAD_FOLDER'] = UPLOAD_DIR
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

def login_required(f):

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('auth_page'))
        return f(*args, **kwargs)
    return decorated_function

def generate_room_key(room_code):
    current_time = datetime.now()
    time_string = f'{current_time.hour:02d}{current_time.minute:02d}'
    salt = room_code.encode()
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=100000)
    key = b64encode(kdf.derive(time_string.encode()))
    return key

def encrypt_message(message, key):
    f = Fernet(key)
    encrypted_message = f.encrypt(message.encode())
    return b64encode(encrypted_message).decode()

def decrypt_message(encrypted_message, key):
    try:
        f = Fernet(key)
        decrypted_message = f.decrypt(b64decode(encrypted_message))
        return decrypted_message.decode()
    except Exception as e:
        print(f'Decryption error: {e}')
        return '[Encrypted Message]'

def encrypt_file(file_data, key):
    f = Fernet(key)
    encrypted_data = f.encrypt(file_data)
    return encrypted_data

def decrypt_file(encrypted_data, key):
    try:
        f = Fernet(key)
        decrypted_data = f.decrypt(encrypted_data)
        return decrypted_data
    except Exception as e:
        print(f'File decryption error: {e}')
        return None

def get_available_filename(room_code):
    base_filename = os.path.join(UPLOAD_DIR, f'{room_code}.txt')
    if not os.path.exists(base_filename):
        return base_filename
    counter = 1
    while True:
        new_filename = os.path.join(UPLOAD_DIR, f'{room_code}{counter}.txt')
        if not os.path.exists(new_filename):
            return new_filename
        counter += 1

def log_message(room_code, content):
    if room_code not in rooms:
        return
    filename = rooms[room_code].get('log_file')
    if not filename:
        filename = get_available_filename(room_code)
        rooms[room_code]['log_file'] = filename
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(filename, 'a', encoding='utf-8') as f:
        f.write(f"[{timestamp}] {content['name']}: {content['encrypted_message']}\n")

def log_system_message(room_code, name, message):
    if room_code not in rooms:
        return
    filename = rooms[room_code].get('log_file')
    if not filename:
        filename = get_available_filename(room_code)
        rooms[room_code]['log_file'] = filename
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(filename, 'a', encoding='utf-8') as f:
        f.write(f'[{timestamp}] SYSTEM: {name} {message}\n')

def ensure_room_directories(room_code):
    room_dir = os.path.join(UPLOAD_DIR, room_code)
    files_dir = os.path.join(room_dir, 'files')
    logs_dir = os.path.join(room_dir, 'logs')
    for directory in [room_dir, files_dir, logs_dir]:
        if not os.path.exists(directory):
            os.makedirs(directory)
    return (files_dir, logs_dir)

@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('lobby'))
    return redirect(url_for('auth_page'))

@app.route('/auth')
def auth_page():
    if 'username' in session:
        return redirect(url_for('lobby'))
    return render_template('auth.html')

@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username')
    password = request.form.get('password')
    success, message, user_data = user_manager.authenticate(username, password)
    if success:
        session['username'] = username
        session['name'] = user_data['name']
        return redirect(url_for('lobby'))
    else:
        return render_template('auth.html', message=message, error=True)

@app.route('/signup', methods=['POST'])
def signup():
    username = request.form.get('username')
    password = request.form.get('password')
    confirm_password = request.form.get('confirm_password')
    name = request.form.get('name')
    dob = request.form.get('dob')
    if password != confirm_password:
        return render_template('auth.html', message='Passwords do not match.', error=True)
    success, message, recovery_code = user_manager.create_user(username, password, name, dob)
    if success:
        return render_template('auth.html', message=message, recovery_code=recovery_code, error=False)
    else:
        return render_template('auth.html', message=message, error=True)

@app.route('/forgot-password', methods=['POST'])
def forgot_password():
    username = request.form.get('username')
    dob = request.form.get('dob')
    recovery_code = request.form.get('recovery_code')
    new_password = request.form.get('new_password')
    success, message = user_manager.recover_password(username, dob, recovery_code, new_password)
    return render_template('auth.html', message=message, error=not success)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth_page'))

@app.route('/lobby')
@login_required
def lobby():
    username = session.get('username')
    user_rooms = room_manager.get_user_rooms(username)
    all_public_rooms = room_manager.list_public_rooms()
    public_rooms = [r for r in all_public_rooms if username not in room_manager.get_room(r['code']).get('members', [])]
    pending_rooms = []
    for room_code, room_data in room_manager.rooms.items():
        if username in room_data.get('pending_requests', []):
            pending_rooms.append(room_code)
    message = request.args.get('message')
    error = request.args.get('error') == 'true'
    return render_template('lobby.html', username=username, user_rooms=user_rooms, public_rooms=public_rooms, pending_rooms=pending_rooms, message=message, error=error)

@app.route('/create-room', methods=['POST'])
@login_required
def create_room():
    username = session.get('username')
    room_name = request.form.get('room_name')
    is_public = request.form.get('is_public') == 'on'
    success, message, room_code = room_manager.create_room(username, room_name, is_public)
    if success:
        room_key = generate_room_key(room_code)
        rooms[room_code] = {'members': 0, 'messages': [], 'log_file': None, 'encryption_key': room_key, 'member_names': set(), 'files': [], 'admin': username}
        return redirect(url_for('room_page', code=room_code))
    else:
        return redirect(url_for('lobby', message=message, error='true'))

@app.route('/request-join/<room_code>', methods=['POST'])
@login_required
def request_join(room_code):
    username = session.get('username')
    success, message = room_manager.request_join(room_code, username)
    if success and room_code in rooms:
        room_data = room_manager.get_room(room_code)
        if room_data:
            socketio.emit('join_request', {'username': username, 'room_code': room_code}, to=room_code)
    return redirect(url_for('lobby', message=message, error='false' if success else 'true'))

@app.route('/approve-join/<room_code>/<username>', methods=['POST'])
@login_required
def approve_join(room_code, username):
    admin_username = session.get('username')
    success, message = room_manager.approve_join(room_code, username, admin_username)
    if success:
        socketio.emit('join_approved', {'room_code': room_code, 'message': 'Your join request has been approved!'}, to=username)
    return jsonify({'success': success, 'message': message})

@app.route('/deny-join/<room_code>/<username>', methods=['POST'])
@login_required
def deny_join(room_code, username):
    admin_username = session.get('username')
    success, message = room_manager.deny_join(room_code, username, admin_username)
    if success:
        socketio.emit('join_denied', {'room_code': room_code, 'message': 'Your join request was denied.'}, to=username)
    return jsonify({'success': success, 'message': message})

@app.route('/get-pending-requests/<room_code>')
@login_required
def get_pending_requests(room_code):
    username = session.get('username')
    pending = room_manager.get_pending_requests(room_code, username)
    if pending is None:
        return (jsonify({'error': 'Unauthorized'}), 403)
    return jsonify({'pending_requests': pending})

@app.route('/room')
@login_required
def room_page():
    room_code = request.args.get('code')
    username = session.get('username')
    if not room_code or not room_manager.room_exists(room_code):
        return redirect(url_for('lobby', message='Room does not exist.', error='true'))
    if not room_manager.is_member(room_code, username):
        if room_manager.has_pending_request(room_code, username):
            return redirect(url_for('lobby', message='Your join request is pending approval.', error='true'))
        else:
            return redirect(url_for('lobby', message='You are not a member of this channel.', error='true'))
    if room_code not in rooms:
        room_key = generate_room_key(room_code)
        rooms[room_code] = {'members': 0, 'messages': [], 'log_file': None, 'encryption_key': room_key, 'member_names': set(), 'files': [], 'admin': room_manager.get_room(room_code)['admin']}
    session['room'] = room_code
    session['name'] = username
    decrypted_messages = []
    for msg in rooms[room_code]['messages']:
        if 'encrypted_message' in msg:
            decrypted_msg = decrypt_message(msg['encrypted_message'], rooms[room_code]['encryption_key'])
            decrypted_messages.append({'name': msg['name'], 'message': decrypted_msg})
        else:
            decrypted_messages.append(msg)
    is_admin = room_manager.is_admin(room_code, username)
    pending_requests = []
    if is_admin:
        pending_requests = room_manager.get_pending_requests(room_code, username) or []
    return render_template('room.html', code=room_code, messages=decrypted_messages, is_admin=is_admin, pending_requests=pending_requests)

@app.route('/get_room_stats')
@login_required
def get_room_stats():
    room_code = session.get('room')
    if room_code and room_code in rooms:
        return jsonify({'messages': len(rooms[room_code]['messages']), 'members': rooms[room_code]['members']})
    return jsonify({'messages': 0, 'members': 0})

@app.route('/upload', methods=['POST'])
@login_required
def upload_file():
    if 'file' not in request.files:
        return (jsonify({'error': 'No file part'}), 400)
    file = request.files['file']
    room_code = session.get('room')
    if not room_code or room_code not in rooms:
        return (jsonify({'error': 'Invalid room'}), 400)
    if file.filename == '':
        return (jsonify({'error': 'No selected file'}), 400)
    try:
        files_dir, _ = ensure_room_directories(room_code)
        filename = secure_filename(file.filename)
        base_name, extension = os.path.splitext(filename)
        counter = 1
        while os.path.exists(os.path.join(files_dir, filename)):
            filename = f'{base_name}_{counter}{extension}'
            counter += 1
        file_data = file.read()
        file_size = len(file_data)
        encrypted_data = encrypt_file(file_data, rooms[room_code]['encryption_key'])
        file_path = os.path.join(files_dir, filename)
        with open(file_path, 'wb') as f:
            f.write(encrypted_data)
        if 'files' not in rooms[room_code]:
            rooms[room_code]['files'] = []
        file_info = {'filename': filename, 'original_name': file.filename, 'uploaded_by': session.get('username'), 'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'size': file_size}
        rooms[room_code]['files'].append(file_info)
        socketio.emit('file_uploaded', file_info, to=room_code)
        return (jsonify({'success': True, 'filename': filename}), 200)
    except Exception as e:
        return (jsonify({'error': str(e)}), 500)

@app.route('/download/<filename>')
@login_required
def download_file(filename):
    room_code = session.get('room')
    if not room_code or room_code not in rooms:
        return (jsonify({'error': 'Invalid room'}), 400)
    files_dir, _ = ensure_room_directories(room_code)
    file_path = os.path.join(files_dir, filename)
    if not os.path.exists(file_path):
        return (jsonify({'error': 'File not found'}), 404)
    try:
        with open(file_path, 'rb') as f:
            encrypted_data = f.read()
        decrypted_data = decrypt_file(encrypted_data, rooms[room_code]['encryption_key'])
        if not decrypted_data:
            return (jsonify({'error': 'Decryption failed'}), 400)
        original_name = filename
        for file_info in rooms[room_code].get('files', []):
            if file_info['filename'] == filename:
                original_name = file_info['original_name']
                break
        return send_file(io.BytesIO(decrypted_data), download_name=original_name, as_attachment=True, mimetype='application/octet-stream')
    except Exception as e:
        return (jsonify({'error': str(e)}), 500)

@socketio.on('message')
def message(data):
    room_code = session.get('room')
    username = session.get('username')
    if room_code not in rooms:
        return
    if not room_manager.is_member(room_code, username):
        return
    encrypted_message = encrypt_message(data['data'], rooms[room_code]['encryption_key'])
    content = {'name': username, 'message': data['data'], 'encrypted_message': encrypted_message}
    send(content, to=room_code)
    rooms[room_code]['messages'].append(content)
    log_message(room_code, content)
    print(f'{username} sent an encrypted message')

@socketio.on('connect')
def connect(auth):
    room_code = session.get('room')
    username = session.get('username')
    if not room_code or not username:
        return
    if room_code not in rooms:
        leave_room(room_code)
        return
    if not room_manager.is_member(room_code, username):
        leave_room(room_code)
        return
    join_room(room_code)
    send({'name': username, 'message': 'has entered the room'}, to=room_code)
    rooms[room_code]['members'] += 1
    socketio.emit('member_update', {'count': rooms[room_code]['members']}, to=room_code)
    log_system_message(room_code, username, 'has entered the room')
    print(f'{username} joined room {room_code}')

@socketio.on('disconnect')
def disconnect():
    room_code = session.get('room')
    username = session.get('username')
    if not room_code or room_code not in rooms:
        return
    leave_room(room_code)
    rooms[room_code]['members'] -= 1
    if username in rooms[room_code]['member_names']:
        rooms[room_code]['member_names'].remove(username)
    socketio.emit('member_update', {'count': rooms[room_code]['members']}, to=room_code)
    log_system_message(room_code, username, 'has left the room')
    send({'name': username, 'message': 'has left the room'}, to=room_code)
    print(f'{username} has left the room {room_code}')
if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=2005, debug=True)
