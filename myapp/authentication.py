from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
import hashlib
import time

# Hardcoded credentials
USERNAME = 'admin'
PASSWORD = 'passwordiswrong'

class CustomTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return None

        try:
            token = auth_header.split(' ')[1]  # Assuming 'Token <token>'
        except IndexError:
            raise AuthenticationFailed('Invalid token header. No credentials provided.')

        # Validate the token
        if not self.validate_token(token):
            raise AuthenticationFailed('Invalid token.')

        # Return a mock user object and the token if successful
        return (self.get_user(), token)

    def validate_token(self, token):
        # Generate a token using the hardcoded username
        expected_token = self.generate_token(USERNAME)
        return token == expected_token

    def generate_token(self, username):
        """Generate a simple token."""
        timestamp = str(int(time.time()))
        token_str = f"{username}:{timestamp}"
        token = hashlib.sha256(token_str.encode()).hexdigest()
        return token

    def get_user(self):
        # Return a mock user object (you could create a real user object if needed)
        from django.contrib.auth.models import User
        user, created = User.objects.get_or_create(username=USERNAME)
        return user
