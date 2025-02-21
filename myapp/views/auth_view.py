from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.authtoken.models import Token
import hashlib
import time
from django.http import JsonResponse
from django.views import View
from django.conf import settings
import requests
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator


# Hardcoded credentials
USERNAME = 'admin'
PASSWORD = 'passwordiswrong'

class LoginView(APIView):
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')

        if username == USERNAME and password == PASSWORD:
            # Generate a token
            token = self.generate_token(username)
            return Response({'token': token}, status=status.HTTP_200_OK)
        else:
            return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)

    def generate_token(self, username):
        """Generate a simple token."""
        timestamp = str(int(time.time()))
        token_str = f"{username}:{timestamp}"
        token = hashlib.sha256(token_str.encode()).hexdigest()
        return token
    

@method_decorator(csrf_exempt, name='dispatch')  # Disable CSRF for this API
class OAuth2TokenView(View):
    def post(self, request):
        # OAuth2 token URL
        token_url = "http://127.0.0.1:8000/o/token/"

        # Get username and password from request
        username = request.POST.get("username")
        password = request.POST.get("password")

        # OAuth2 parameters
        data = {
            "grant_type": "password",
            "client_id": settings.CLIENT_ID,
            "client_secret": settings.CLIENT_SECRET,
            "username": username,
            "password": password,
        }

        # Request token from OAuth2 provider
        response = requests.post(token_url, data=data)

        return JsonResponse(response.json(), status=response.status_code)