import os
import json
import random
from string import ascii_uppercase
from datetime import datetime
from cryptography.fernet import Fernet

class RoomManager:

    def __init__(self, data_dir='data'):
        self.data_dir = data_dir
        self.rooms_file = os.path.join(data_dir, 'rooms.json')
        if not os.path.exists(data_dir):
            os.makedirs(data_dir)
        self.rooms = self._load_rooms()

    def _load_rooms(self):
        if not os.path.exists(self.rooms_file):
            return {}
        try:
            with open(self.rooms_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f'Error loading rooms: {e}')
            return {}

    def _save_rooms(self):
        try:
            with open(self.rooms_file, 'w') as f:
                json.dump(self.rooms, f, indent=2)
            return True
        except Exception as e:
            print(f'Error saving rooms: {e}')
            return False

    def _generate_room_code(self, length=4):
        while True:
            code = ''.join((random.choice(ascii_uppercase) for _ in range(length)))
            if code not in self.rooms:
                return code

    def create_room(self, admin_username, room_name=None, is_public=True):
        code = self._generate_room_code()
        self.rooms[code] = {'code': code, 'name': room_name or f'Channel-{code}', 'admin': admin_username, 'members': [admin_username], 'pending_requests': [], 'created_at': datetime.now().isoformat(), 'is_public': is_public, 'active': True}
        if self._save_rooms():
            return (True, 'Room created successfully!', code)
        else:
            del self.rooms[code]
            return (False, 'Error creating room.', None)

    def list_public_rooms(self):
        public_rooms = []
        for code, room in self.rooms.items():
            if room.get('is_public', True) and room.get('active', True):
                public_rooms.append({'code': code, 'name': room['name'], 'admin': room['admin'], 'member_count': len(room.get('members', [])), 'created_at': room['created_at']})
        public_rooms.sort(key=lambda x: x['created_at'], reverse=True)
        return public_rooms

    def get_room(self, room_code):
        return self.rooms.get(room_code)

    def room_exists(self, room_code):
        return room_code in self.rooms

    def is_admin(self, room_code, username):
        if room_code not in self.rooms:
            return False
        return self.rooms[room_code]['admin'] == username

    def is_member(self, room_code, username):
        if room_code not in self.rooms:
            return False
        return username in self.rooms[room_code].get('members', [])

    def has_pending_request(self, room_code, username):
        if room_code not in self.rooms:
            return False
        return username in self.rooms[room_code].get('pending_requests', [])

    def request_join(self, room_code, username):
        if room_code not in self.rooms:
            return (False, 'Room does not exist.')
        room = self.rooms[room_code]
        if username in room.get('members', []):
            return (False, 'You are already a member of this channel.')
        if username in room.get('pending_requests', []):
            return (False, 'You already have a pending request for this channel.')
        if 'pending_requests' not in room:
            room['pending_requests'] = []
        room['pending_requests'].append(username)
        if self._save_rooms():
            return (True, 'Join request sent! Waiting for admin approval.')
        else:
            room['pending_requests'].remove(username)
            return (False, 'Error sending join request.')

    def approve_join(self, room_code, username, admin_username):
        if room_code not in self.rooms:
            return (False, 'Room does not exist.')
        room = self.rooms[room_code]
        if room['admin'] != admin_username:
            return (False, 'Only the channel admin can approve requests.')
        if username not in room.get('pending_requests', []):
            return (False, 'No pending request from this user.')
        room['pending_requests'].remove(username)
        if 'members' not in room:
            room['members'] = []
        room['members'].append(username)
        if self._save_rooms():
            return (True, f'User {username} approved and added to channel.')
        else:
            return (False, 'Error approving request.')

    def deny_join(self, room_code, username, admin_username):
        if room_code not in self.rooms:
            return (False, 'Room does not exist.')
        room = self.rooms[room_code]
        if room['admin'] != admin_username:
            return (False, 'Only the channel admin can deny requests.')
        if username not in room.get('pending_requests', []):
            return (False, 'No pending request from this user.')
        room['pending_requests'].remove(username)
        if self._save_rooms():
            return (True, f'Join request from {username} denied.')
        else:
            return (False, 'Error denying request.')

    def get_pending_requests(self, room_code, admin_username):
        if room_code not in self.rooms:
            return None
        room = self.rooms[room_code]
        if room['admin'] != admin_username:
            return None
        return room.get('pending_requests', [])

    def get_user_rooms(self, username):
        user_rooms = []
        for code, room in self.rooms.items():
            if username in room.get('members', []):
                user_rooms.append({'code': code, 'name': room['name'], 'is_admin': room['admin'] == username, 'member_count': len(room.get('members', [])), 'pending_count': len(room.get('pending_requests', []))})
        return user_rooms

    def remove_member(self, room_code, username):
        if room_code in self.rooms:
            room = self.rooms[room_code]
            if username in room.get('members', []):
                if room['admin'] != username:
                    room['members'].remove(username)
                    self._save_rooms()

    def close_room(self, room_code, admin_username):
        if room_code not in self.rooms:
            return (False, 'Room does not exist.')
        room = self.rooms[room_code]
        if room['admin'] != admin_username:
            return (False, 'Only the channel admin can close the room.')
        room['active'] = False
        if self._save_rooms():
            return (True, 'Room closed successfully.')
        else:
            return (False, 'Error closing room.')
