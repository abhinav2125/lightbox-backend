from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from django.urls import resolve

class TokenAuthMiddleware(MiddlewareMixin):
    def process_request(self, request):
        # Exclude certain paths from the middleware
        excluded_paths = ['/api/v1/login', '/api/v1/camera-status/live-view/']
        current_path = request.path_info

        # Skip token authentication for excluded paths
        if current_path in excluded_paths:
            return None

        # Check for the token in the request headers
        token = request.headers.get('Authorization')
        if not token or not self.is_valid_token(token):
            return JsonResponse({'error': 'Unauthorized'}, status=401)

    def is_valid_token(self, token):
        # Implement token validation logic, for simplicity, accept any non-empty token
        return bool(token)
