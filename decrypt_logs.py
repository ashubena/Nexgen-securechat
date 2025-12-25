from cryptography.fernet import Fernet
from base64 import b64encode, b64decode
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import re
from datetime import datetime
import os

def generate_room_key(room_code, hour, minute):
    time_string = f'{hour:02d}{minute:02d}'
    salt = room_code.encode()
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=100000)
    key = b64encode(kdf.derive(time_string.encode()))
    return key

def decrypt_message(encrypted_message, key):
    try:
        f = Fernet(key)
        decrypted_message = f.decrypt(b64decode(encrypted_message))
        return decrypted_message.decode()
    except Exception as e:
        return f'[Decryption failed: {str(e)}]'

def decrypt_log_file(filename, room_code, creation_hour, creation_minute):
    if not os.path.exists(filename):
        print(f'File not found: {filename}')
        return
    key = generate_room_key(room_code, creation_hour, creation_minute)
    print(f'\nDecrypting {filename} with key generated from:')
    print(f'Room Code: {room_code}')
    print(f'Time: {creation_hour:02d}:{creation_minute:02d}')
    print('\nDecrypted messages:')
    print('-' * 50)
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            if not lines:
                print('File is empty')
                return
            for line in lines:
                timestamp_match = re.match('\\[(.*?)\\]', line)
                if timestamp_match:
                    timestamp = timestamp_match.group(1)
                    if 'SYSTEM:' in line:
                        print(line.strip())
                        continue
                    message_match = re.match('\\[(.*?)\\] (.*?): (.*)', line)
                    if message_match:
                        timestamp = message_match.group(1)
                        name = message_match.group(2)
                        encrypted_msg = message_match.group(3)
                        decrypted_msg = decrypt_message(encrypted_msg, key)
                        print(f'[{timestamp}] {name}: {decrypted_msg}')
    except Exception as e:
        print(f'Error reading/processing file: {str(e)}')

def main():
    print('Chat Log Decryption Tool')
    print('=' * 50)
    room_code = input('Enter room code (e.g., ABCD): ').strip().upper()
    creation_time = input('Enter room creation time (HH:MM): ').strip()
    try:
        hour, minute = map(int, creation_time.split(':'))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError('Invalid time')
    except ValueError:
        print('Invalid time format. Please use HH:MM (e.g., 14:30)')
        return
    base_file = f'rooms/{room_code}.txt'
    if os.path.exists(base_file):
        decrypt_log_file(base_file, room_code, hour, minute)
    else:
        print(f'No log file found at: {base_file}')
    counter = 1
    while True:
        numbered_file = f'rooms/{room_code}{counter}.txt'
        if not os.path.exists(numbered_file):
            break
        decrypt_log_file(numbered_file, room_code, hour, minute)
        counter += 1
    room_logs_dir = f'rooms/{room_code}/logs'
    if os.path.exists(room_logs_dir):
        for log_file in os.listdir(room_logs_dir):
            if log_file.endswith('.txt'):
                log_path = os.path.join(room_logs_dir, log_file)
                decrypt_log_file(log_path, room_code, hour, minute)
if __name__ == '__main__':
    main()
