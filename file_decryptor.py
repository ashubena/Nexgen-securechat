from cryptography.fernet import Fernet
from base64 import b64encode, b64decode
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import os
import json
from datetime import datetime
import colorama
from colorama import Fore, Style
colorama.init()
ROOMS_DIR = 'rooms'

def print_colored(text, color=Fore.GREEN, style=Style.NORMAL):
    print(f'{style}{color}{text}{Style.RESET_ALL}')

def generate_key(room_code, hour, minute):
    try:
        time_string = f'{int(hour):02d}{int(minute):02d}'
        salt = room_code.encode()
        kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=100000)
        key = b64encode(kdf.derive(time_string.encode()))
        return key
    except Exception as e:
        print_colored(f'Error generating key: {e}', Fore.RED)
        return None

def decrypt_file(encrypted_data, key):
    try:
        f = Fernet(key)
        decrypted_data = f.decrypt(encrypted_data)
        return decrypted_data
    except Exception as e:
        print_colored(f'Decryption error: {e}', Fore.RED)
        return None

def get_room_files(room_code):
    room_dir = os.path.join(ROOMS_DIR, room_code)
    files_dir = os.path.join(room_dir, 'files')
    if not os.path.exists(files_dir):
        print_colored(f'No directory found for room {room_code}!', Fore.RED)
        return ([], None)
    metadata_path = os.path.join(files_dir, 'room_info.json')
    room_info = None
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, 'r') as f:
                room_info = json.load(f)
        except:
            print_colored('Warning: Could not read room metadata', Fore.YELLOW)
    files = []
    for f in os.listdir(files_dir):
        if f != 'room_info.json' and os.path.isfile(os.path.join(files_dir, f)):
            files.append(f)
    return (files, room_info)

def save_decrypted_file(decrypted_data, room_code, original_filename):
    output_dir = os.path.join(ROOMS_DIR, room_code, 'decrypted')
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    base_name, ext = os.path.splitext(original_filename)
    new_filename = f'{base_name}_decrypted{ext}'
    output_path = os.path.join(output_dir, new_filename)
    with open(output_path, 'wb') as f:
        f.write(decrypted_data)
    return output_path

def main():
    print_colored('\n=== Encrypted File Decryptor ===', style=Style.BRIGHT)
    print_colored('--------------------------------')
    while True:
        room_code = input('\nEnter room code (e.g., ABCD): ').strip().upper()
        if len(room_code) == 4 and room_code.isalpha():
            break
        print_colored('Invalid room code! Please enter 4 letters.', Fore.RED)
    files, room_info = get_room_files(room_code)
    if not files:
        return
    while True:
        time_str = input('Enter room creation time (HH:MM): ').strip()
        try:
            hour, minute = map(int, time_str.split(':'))
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                break
            raise ValueError
        except:
            print_colored('Invalid time format! Please use HH:MM (e.g., 14:30)', Fore.RED)
    key = generate_key(room_code, hour, minute)
    if not key:
        return
    print_colored('\nAvailable files:', style=Style.BRIGHT)
    print_colored('----------------')
    for i, filename in enumerate(files, 1):
        file_info = next((f for f in room_info['files'] if f['filename'] == filename), None) if room_info else None
        if file_info:
            print(f"{i}. {filename} (Uploaded by: {file_info['uploaded_by']} at {file_info['timestamp']})")
        else:
            print(f'{i}. {filename}')
    while True:
        try:
            choice = input('\nEnter file number to decrypt (0 to exit): ')
            if choice.lower() == 'q' or choice == '0':
                return
            choice = int(choice)
            if 1 <= choice <= len(files):
                break
            print_colored(f'Please enter a number between 1 and {len(files)}', Fore.YELLOW)
        except ValueError:
            print_colored('Please enter a valid number!', Fore.RED)
    selected_file = files[choice - 1]
    file_path = os.path.join(ROOMS_DIR, room_code, 'files', selected_file)
    print_colored(f'\nDecrypting {selected_file}...', Fore.CYAN)
    try:
        with open(file_path, 'rb') as f:
            encrypted_data = f.read()
        decrypted_data = decrypt_file(encrypted_data, key)
        if not decrypted_data:
            print_colored('Decryption failed! Check your room code and time.', Fore.RED)
            return
        output_path = save_decrypted_file(decrypted_data, room_code, selected_file)
        print_colored(f'\nSuccess! Decrypted file saved as: {output_path}', Fore.GREEN, Style.BRIGHT)
    except Exception as e:
        print_colored(f'\nError: {str(e)}', Fore.RED)
if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print_colored('\nDecryption cancelled by user.', Fore.YELLOW)
    except Exception as e:
        print_colored(f'\nUnexpected error: {str(e)}', Fore.RED)
