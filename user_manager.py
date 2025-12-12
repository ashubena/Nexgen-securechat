import os
import json
import hashlib
import secrets
from datetime import datetime
from cryptography.fernet import Fernet
from base64 import b64encode, b64decode

class UserManager:

    def __init__(self, data_dir='data'):
        self.data_dir = data_dir
        self.users_file = os.path.join(data_dir, 'users.enc')
        if not os.path.exists(data_dir):
            os.makedirs(data_dir)
        self.key = self._get_or_create_key()
        self.cipher = Fernet(self.key)
        self.users = self._load_users()

    def _get_or_create_key(self):
        key_file = os.path.join(self.data_dir, '.key')
        if os.path.exists(key_file):
            with open(key_file, 'rb') as f:
                return f.read()
        else:
            key = Fernet.generate_key()
            with open(key_file, 'wb') as f:
                f.write(key)
            return key

    def _load_users(self):
        if not os.path.exists(self.users_file):
            return {}
        try:
            with open(self.users_file, 'rb') as f:
                encrypted_data = f.read()
            decrypted_data = self.cipher.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode())
        except Exception as e:
            print(f'Error loading users: {e}')
            return {}

    def _save_users(self):
        try:
            json_data = json.dumps(self.users, indent=2)
            encrypted_data = self.cipher.encrypt(json_data.encode())
            with open(self.users_file, 'wb') as f:
                f.write(encrypted_data)
            return True
        except Exception as e:
            print(f'Error saving users: {e}')
            return False

    def _hash_password(self, password, salt=None):
        if salt is None:
            salt = secrets.token_hex(16)
        password_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        hashed = b64encode(password_hash).decode()
        return f'{salt}${hashed}'

    def _verify_password(self, password, stored_hash):
        try:
            salt, hashed = stored_hash.split('$')
            computed_hash = self._hash_password(password, salt)
            return computed_hash == stored_hash
        except:
            return False

    def _generate_recovery_code(self):
        parts = [secrets.token_hex(2).upper() for _ in range(4)]
        return '-'.join(parts)

    def _hash_recovery_code(self, code):
        return hashlib.sha256(code.encode()).hexdigest()

    def create_user(self, username, password, name, dob):
        if not username or len(username) < 3:
            return (False, 'Username must be at least 3 characters.', None)
        if username in self.users:
            return (False, 'Username already exists.', None)
        if not password or len(password) < 8:
            return (False, 'Password must be at least 8 characters.', None)
        if not name:
            return (False, 'Name is required.', None)
        if not dob:
            return (False, 'Date of birth is required.', None)
        recovery_code = self._generate_recovery_code()
        recovery_hash = self._hash_recovery_code(recovery_code)
        self.users[username] = {'password_hash': self._hash_password(password), 'name': name, 'dob': dob, 'recovery_hash': recovery_hash, 'created_at': datetime.now().isoformat(), 'last_login': None}
        if self._save_users():
            return (True, 'Account created successfully!', recovery_code)
        else:
            del self.users[username]
            return (False, 'Error saving user data.', None)

    def authenticate(self, username, password):
        if username not in self.users:
            return (False, 'Invalid username or password.', None)
        user = self.users[username]
        if not self._verify_password(password, user['password_hash']):
            return (False, 'Invalid username or password.', None)
        user['last_login'] = datetime.now().isoformat()
        self._save_users()
        user_data = {'username': username, 'name': user['name'], 'created_at': user['created_at'], 'last_login': user['last_login']}
        return (True, 'Login successful!', user_data)

    def recover_password(self, username, dob, recovery_code, new_password):
        if username not in self.users:
            return (False, 'Invalid recovery credentials.')
        user = self.users[username]
        if user['dob'] != dob:
            return (False, 'Invalid recovery credentials.')
        recovery_hash = self._hash_recovery_code(recovery_code)
        if user['recovery_hash'] != recovery_hash:
            return (False, 'Invalid recovery credentials.')
        if not new_password or len(new_password) < 8:
            return (False, 'New password must be at least 8 characters.')
        user['password_hash'] = self._hash_password(new_password)
        if self._save_users():
            return (True, 'Password reset successfully!')
        else:
            return (False, 'Error updating password.')

    def get_user(self, username):
        if username not in self.users:
            return None
        user = self.users[username]
        return {'username': username, 'name': user['name'], 'created_at': user['created_at'], 'last_login': user.get('last_login')}

    def user_exists(self, username):
        return username in self.users
