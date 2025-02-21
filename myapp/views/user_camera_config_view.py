from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from myapp.models import UserCameraConfig

class GetUserPreferences(APIView):
    permission_classes = [IsAuthenticated]  # Ensure user is logged in

    def get(self, request):
        user_prefs = UserCameraConfig.objects.filter(user=request.user, is_active=True)
        data = [
            {
                "config_name": pref.config_name,
                "display_type": pref.display_type,
                "is_active": pref.is_active,
            }
            for pref in user_prefs
        ]
        return Response({"preferences": data}, status=200)

class SaveUserPreferences(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        preferences = request.data.get("preferences", [])

        for pref in preferences:
            config_name = pref.get("config_name")
            display_type = pref.get("display_type")
            is_active = pref.get("is_active", True)

            obj, created = UserCameraConfig.objects.update_or_create(
                user=user, config_name=config_name,
                defaults={"display_type": display_type, "is_active": is_active}
            )

        return Response({"message": "Preferences updated successfully"}, status=200)
