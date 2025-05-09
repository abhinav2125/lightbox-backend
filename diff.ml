```diff
--- camera-app-backend-main/myapp/views/__init__.py
+++ camera-app-backend-main/myapp/views/__init__.py
@@ -1,3 +1,8 @@
+# Empty __init__.py to make 'myapp/views' a package
+
+# from .getCameraInfoView import CameraInfoView
+# from .lightControlViews import TurnOffAllLights, TurnOnLight, TurnOffLight
+# from .camera_config_view import CameraSettingsView, SetCameraConfigView, BatchSetCameraConfigView, CameraControlView, CameraControlViewTest
 from django.shortcuts import render

 # myapp/views.py
```
```diff
--- camera-app-backend-main/myapp/views/capture_view.py
+++ camera-app-backend-main/myapp/views/capture_view.py
@@ -39,7 +39,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "The 'mount_point' parameter is required.",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -50,7 +50,7 @@
                 return Response({
                     "success": False,
                     "msg": f"mount_point {mount_point} is not found in the database.",
-                    "data": {}
+                    "data": {},
                 }, status=status.HTTP_404_NOT_FOUND)
             
             # Get the image suffix from request data
@@ -58,7 +58,7 @@
             if not image_suffix:
                 return Response({
                     "success": False,
-                    "msg": "image_suffix is required.",
+                    "msg": "The 'image_suffix' parameter is required.",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -103,13 +103,19 @@
             if event_type == gp.GP_EVENT_FILE_ADDED:
                 camera_file_path = event_data
                 camera_file = camera.file_get(camera_file_path.folder, camera_file_path.name, gp.GP_FILE_TYPE_NORMAL)
-                camera_file.save(image_filepath)
-                file_info = {
-                    "success": True,
-                    "msg": "Image captured.",
-                    "data": {
-                        "filename": image_filename,
-                        "path": mount_point + self.CAPTURE_DIR
+                try:
+                    camera_file.save(image_filepath)
+                    file_info = {
+                        "success": True,
+                        "msg": "Image captured and saved successfully.",
+                        "data": {
+                            "filename": image_filename,
+                            "path": mount_point + self.CAPTURE_DIR
+                        }
+                    }
+                except gp.GPhoto2Error as e:
+                    file_info = {
+                        "success": False,
+                        "msg": f"Failed to save image to disk: {e}",
+                        "data": {},
                     }
                 }
             else:
@@ -617,7 +623,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "The 'mount_point' parameter is required.",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -686,7 +692,13 @@
                         # Retrieve and save image
                         camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                         camera_file.save(image_filepath)
-                        camera.file_delete(event_data.folder, event_data.name)
+                        try:
+                            # Delete file from camera after successful download
+                            camera.file_delete(event_data.folder, event_data.name)
+                            logging.info(f"Deleted image {event_data.name} from camera.")
+                        except gp.GPhoto2Error as e:
+                            # Log the error but continue, don't break the loop
+                            logging.error(f"Error deleting image from camera: {e}")
                         # logging.info(f"Captured image stored on camera: {event_data.folder}/{event_data.name}")
                         break
                     else:
```
```diff
--- camera-app-backend-main/myapp/views/capture_view_test.py
+++ camera-app-backend-main/myapp/views/capture_view_test.py
@@ -100,7 +100,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "The 'mount_point' parameter is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -111,7 +111,7 @@
                 return Response({
                     "success": False,
                     "msg": f"mount_point {mount_point} is not found in the database.",
-                    "data": {}
+                    "data": {},
                 }, status=status.HTTP_404_NOT_FOUND)
             
             # Get the image suffix from request data
@@ -119,7 +119,7 @@
             if not image_suffix:
                 return Response({
                     "success": False,
-                    "msg": "image_suffix is required.",
+                    "msg": "The 'image_suffix' parameter is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -163,7 +163,13 @@
             if event_type == gp.GP_EVENT_FILE_ADDED:
                 camera_file_path = event_data
                 camera_file = camera.file_get(camera_file_path.folder, camera_file_path.name, gp.GP_FILE_TYPE_NORMAL)
-                camera_file.save(image_filepath)
+                try:
+                    camera_file.save(image_filepath)
+                except gp.GPhoto2Error as e:
+                    file_info = {
+                        "success": False,
+                        "msg": f"Failed to save image to disk: {e}",
+                        "data": {},
+                    }
                 file_info = {
                     "success": True,
                     "msg": "Image captured.",
@@ -320,7 +326,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "mount_point is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -387,7 +393,13 @@
                         # Retrieve and save image
                         camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                         camera_file.save(image_filepath)
-                        camera.file_delete(event_data.folder, event_data.name)
+                        try:
+                            camera.file_delete(event_data.folder, event_data.name)  # Delete from camera SD card
+                            logging.info(f"Deleted image {event_data.name} from camera.")
+                        except gp.GPhoto2Error as e:
+                            # Log the error but continue, don't break the loop
+                            logging.error(f"Error deleting image from camera: {e}")
+
                         # logging.info(f"Captured image stored on camera: {event_data.folder}/{event_data.name}")
                         break
                     else:
@@ -450,7 +462,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "mount_point is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -490,7 +502,10 @@
                     image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)
                     camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                     camera_file.save(image_filepath)
-                    camera.file_delete(event_data.folder, event_data.name)
+                    try:
+                        camera.file_delete(event_data.folder, event_data.name)
+                    except gp.GPhoto2Error as e:
+                        logging.error(f"Error deleting image from camera: {e}")
                     break
                 else:
                     print("No image event detected, retrying...")
@@ -541,7 +556,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "mount_point is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -579,7 +594,10 @@
                     image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)
                     camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                     camera_file.save(image_filepath)
-                    camera.file_delete(event_data.folder, event_data.name)
+                    try:
+                        camera.file_delete(event_data.folder, event_data.name) #delete from camera sd card
+                    except gp.GPhoto2Error as e:
+                        logging.error(f"Error deleting image from camera: {e}")
                     break
                 else:
                     print("No image event detected, retrying...")
```
```diff
--- camera-app-backend-main/myapp/views/disk_info_view.py
+++ camera-app-backend-main/myapp/views/disk_info_view.py
@@ -16,7 +16,7 @@
             if not device:
                 data = {
                     'success': False,
-                    'msg': "MountedDevice not found.",
+                    'msg': "MountedDevice not found",
                     'data': {}
                 }
                 return Response(data, status=status.HTTP_404_NOT_FOUND)
```
```diff
--- camera-app-backend-main/myapp/views/file_management_view.py
+++ camera-app-backend-main/myapp/views/file_management_view.py
@@ -47,7 +47,7 @@
         if not path:
             data = {
                 "success": False,
-                "msg": "Path is required",
+                "msg": "The 'path' parameter is required.",
                 "data": {}
             }
             return Response(data, status=status.HTTP_400_BAD_REQUEST)
@@ -56,7 +56,7 @@
         if not os.path.ismount(path):
             data = {
                 "success": False,
-                "msg": f"Path {path} is not a mounted device",
+                "msg": f"The path '{path}' is not a mounted device.",
                 "data": {}
             }
             return Response(data, status=status.HTTP_400_BAD_REQUEST)
@@ -66,7 +66,7 @@
             serializer.save()
             data = {
                 "success": True,
-                "msg": "Device path stored successfully.",
+                "msg": "Device path stored successfully",
                 "data": serializer.data
             }
             return Response(data, status=status.HTTP_201_CREATED)
@@ -99,7 +99,7 @@
 
             data = {
                 "success": True,
-                "msg": "Device path retrieved successfully.",
+                "msg": "Device path retrieved successfully",
                 "data": device_data
             }
             return Response(data, status=status.HTTP_200_OK)
@@ -120,7 +120,7 @@
         if not path:
             data = {
                 "success": False,
-                "msg": "Path is required",
+                "msg": "The 'path' parameter is required.",
                 "data": {}
             }
             return Response(data, status=status.HTTP_400_BAD_REQUEST)
@@ -129,7 +129,7 @@
         if not os.path.ismount(path):
             data = {
                 "success": False,
-                "msg": f"Path {path} is not a mounted device",
+                "msg": f"Path '{path}' is not a mounted device.",
                 "data": {}
             }
             return Response(data, status=status.HTTP_400_BAD_REQUEST)
@@ -139,7 +139,7 @@
             serializer.save()
             data = {
                 "success": True,
-                "msg": "Device path updated successfully.",
+                "msg": "Device path updated successfully",
                 "data": serializer.data
             }
             return Response(data, status=status.HTTP_200_OK)
@@ -157,7 +157,7 @@
             device.delete()
             data = {
                 "success": True,
-                "msg": "Device path deleted successfully.",
+                "msg": "Device path deleted successfully",
                 "data": {}
             }
             return Response(data, status=status.HTTP_204_NO_CONTENT)
```
```diff
--- camera-app-backend-main/myapp/views/getCameraInfoView.py
+++ camera-app-backend-main/myapp/views/getCameraInfoView.py
@@ -28,7 +28,7 @@
             # Prepare the response data
             data = {
                 'camera_summary': camera_info,
-                'settings': settings
+                'camera_settings': settings
             }

             return Response(data, status=status.HTTP_200_OK)
```
```diff
--- camera-app-backend-main/myapp/views/lightControlViews.py
+++ camera-app-backend-main/myapp/views/lightControlViews.py
@@ -12,7 +12,11 @@
 class TurnOffAllLights(APIView):
     def post(self, request):
         try:
-            pins = [4, 18, 27, 22, 3, 17, 23, 2, 24]
+            # Fetch all LightPin objects from the database
+            pins = LightPin.objects.all()
+            # Extract pin numbers into a list of integers
+            pin_numbers = [pin.pin_number for pin in pins]
+            # Turn off each light using its pin number
             for pin in pins:
                 subprocess.run(["pinctrl", "set", str(pin), "op", "dh"])
             return Response({"message": "All lights turned off."}, status=status.HTTP_200_OK)
```
```diff
--- camera-app-backend-main/myapp/views/light_control_view.py
+++ camera-app-backend-main/myapp/views/light_control_view.py
@@ -12,7 +12,7 @@
     def get(self, request):
         pins = LightPin.objects.all()
         serializer = LightPinSerializer(pins, many=True)
-        return Response({"success": True, "msg": "Pins retrieved successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
+        return Response({"success": True, "msg": "Pins retrieved successfully", "data": serializer.data}, status=status.HTTP_200_OK)

     def post(self, request):
         serializer = LightPinSerializer(data=request.data)
@@ -20,10 +20,10 @@
             pin_number = serializer.validated_data['pin_number']
             if LightPin.objects.filter(pin_number=pin_number).exists():
                 return Response({"success": False, "msg": f"Pin {pin_number} is already in use.", "data": {}}, status=status.HTTP_400_BAD_REQUEST)
-            serializer.save()
+            serializer.save() # Save the validated data to create a new LightPin instance in the database.
             return Response({"success": True, "msg": "Pin created successfully.", "data": serializer.data}, status=status.HTTP_201_CREATED)
         return Response({"success": False, "msg": "There was an error while creating the record.", "data": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

-class LightPinDetailView(APIView):
+class LightPinDetailView(APIView): #APIView is used for creating class-based views in Django REST framework.
     def get(self, request, pk):
         try:
             pin = LightPin.objects.get(pk=pk)
@@ -177,7 +177,11 @@
 class TurnOffAllLights(APIView):
     def post(self, request):
         try:
+            # Fetch all LightPin objects from the database
             pins = LightPin.objects.all()
+            # Extract pin numbers into a list of integers
+            pin_numbers = [pin.pin_number for pin in pins]
+            # Turn off each light using its pin number
             for pin in pins:
                 subprocess.run(["pinctrl", "set", str(pin.pin_number), "op", "dh"])
             return Response({
```
```diff
--- camera-app-backend-main/myapp/views/live_and_click_view.py
+++ camera-app-backend-main/myapp/views/live_and_click_view.py
@@ -30,7 +30,7 @@
             camera = gp.Camera()
             gp.check_result(gp.gp_camera_init(camera))
             logging.debug("Camera initialized successfully.")
-
+# config = camera.get_config()
             # Configure the camera
             config = gp.check_result(gp.gp_camera_get_config(camera))
             OK, capture_size_class = gp.gp_widget_get_child_by_name(config, 'capturesizeclass')
```
```diff
--- camera-app-backend-main/myapp/views/live_view_view.py
+++ camera-app-backend-main/myapp/views/live_view_view.py
@@ -24,6 +24,7 @@
                 logging.error(f"Error initializing camera: {e}")
                 return Response({'error': 'Camera is not connected or an error occurred during initialization.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

+            # config = camera.get_config()
             # Configure the camera
             config = gp.check_result(gp.gp_camera_get_config(camera))
             OK, image_format = gp.gp_widget_get_child_by_name(config, 'imageformat')
```
```diff
--- camera-app-backend-main/myapp/views/show_images_view.py
+++ camera-app-backend-main/myapp/views/show_images_view.py
@@ -14,7 +14,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "The 'mount_point' parameter is required.",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -25,7 +25,7 @@
             if not os.path.exists(capture_dir):
                 return Response({
                     "success": False,
-                    "msg": f"Directory {capture_dir} does not exist.",
+                    "msg": f"Directory '{capture_dir}' does not exist.",
                     "data": {}
                 }, status=status.HTTP_404_NOT_FOUND)

```
```diff
--- camera-app-backend-main/myapp/views/user_camera_config_view.py
+++ camera-app-backend-main/myapp/views/user_camera_config_view.py
@@ -30,7 +30,7 @@
             display_type = pref.get("display_type")
             is_active = pref.get("is_active", True)

-            obj, created = UserCameraConfig.objects.update_or_create(
+            UserCameraConfig.objects.update_or_create( #Use update_or_create to either update an existing record or create a new one if it doesn't exist.
                 user=user, config_name=config_name,
                 defaults={"display_type": display_type, "is_active": is_active}
             )
```
```diff
--- camera-app-backend-main/manage.py
+++ camera-app-backend-main/manage.py
@@ -10,10 +10,10 @@
     try:
         from django.core.management import execute_from_command_line
     except ImportError as exc:
-        raise ImportError(
+        raise ImportError( #Custom error message if Django is not found
             "Couldn't import Django. Are you sure it's installed and "
             "available on your PYTHONPATH environment variable? Did you "
-            "forget to activate a virtual environment?"
+            "forget to activate a virtual environment?",
         ) from exc
     execute_from_command_line(sys.argv)


```
```diff
--- camera-app-backend-main/myapp/admin.py
+++ camera-app-backend-main/myapp/admin.py
@@ -3,7 +3,7 @@
 from .models import LightPin, MountedDevice, UserCameraConfig

 # Register your models here.
-
+#Admin panel configurations for LightPin, MountedDevice, UserCameraConfig models.
 # Option 1: Simple Registration (No Customization)
 admin.site.register(LightPin)
 admin.site.register(MountedDevice)
```
```diff
--- camera-app-backend-main/myapp/apps.py
+++ camera-app-backend-main/myapp/apps.py
@@ -2,6 +2,7 @@


 class MyappConfig(AppConfig):
+    #default_auto_field is set to 'django.db.models.BigAutoField' for auto-incrementing primary keys.
     default_auto_field = 'django.db.models.BigAutoField'
     name = 'myapp'
```
```diff
--- camera-app-backend-main/myapp/authentication.py
+++ camera-app-backend-main/myapp/authentication.py
@@ -6,10 +6,12 @@
 import time

 # Hardcoded credentials
+#These are placeholder credentials and should be replaced with a more secure authentication mechanism.
 USERNAME = 'admin'
 PASSWORD = 'passwordiswrong'

 class CustomTokenAuthentication(BaseAuthentication):
+    #Custom authentication class that checks for a token in the 'Authorization' header.
     def authenticate(self, request):
         auth_header = request.headers.get('Authorization')
         if not auth_header:
@@ -25,11 +27,13 @@
         return (self.get_user(), token)

     def validate_token(self, token):
+        #Token validation logic. In this case, it generates an expected token and compares it with the provided token.
         # Generate a token using the hardcoded username
         expected_token = self.generate_token(USERNAME)
         return token == expected_token

     def generate_token(self, username):
+        #Token generation logic. For simplicity, it creates a SHA256 hash of username and timestamp.
         """Generate a simple token."""
         timestamp = str(int(time.time()))
         token_str = f"{username}:{timestamp}"
@@ -37,6 +41,7 @@
         return token

     def get_user(self):
+        #Retrieves or creates a user with the hardcoded username. In a real application, user retrieval would be based on token validation.
         # Return a mock user object (you could create a real user object if needed)
         from django.contrib.auth.models import User
         user, created = User.objects.get_or_create(username=USERNAME)
```
```diff
--- camera-app-backend-main/myapp/migrations/0001_initial.py
+++ camera-app-backend-main/myapp/migrations/0001_initial.py
@@ -6,6 +6,7 @@
 
 class Migration(migrations.Migration):
 
+    #Dependencies for this migration. In this case, there are no dependencies.
     initial = True

     dependencies = [
@@ -14,14 +15,17 @@
     operations = [
         migrations.CreateModel(
             name='LightPin',
+            #Model fields definition
             fields=[
                 ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
-                ('pin_number', models.IntegerField(unique=True)),
-                ('description', models.CharField(blank=True, max_length=255, null=True)),
+                ('pin_number', models.IntegerField(unique=True)), # IntegerField to store pin numbers, ensures uniqueness
+                ('description', models.CharField(blank=True, max_length=255, null=True)), #CharField for pin descriptions, can be blank or null
             ],
         ),
         migrations.CreateModel(
             name='MountedDevice',
+            #Model for mounted devices, defining fields for device path, status, name, and type.
+            #CharField is used for text fields with a maximum length, and unique=True ensures path uniqueness.
             fields=[
                 ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                 ('path', models.CharField(max_length=255, unique=True)),
```
```diff
--- camera-app-backend-main/myapp/migrations/0002_usercameraconfig.py
+++ camera-app-backend-main/myapp/migrations/0002_usercameraconfig.py
@@ -8,6 +8,7 @@

     dependencies = [
         ('myapp', '0001_initial'),
+        #Dependency on the built-in AUTH_USER_MODEL setting, allowing association with user accounts.
         migrations.swappable_dependency(settings.AUTH_USER_MODEL),
     ]

@@ -15,9 +16,11 @@
         migrations.CreateModel(
             name='UserCameraConfig',
             fields=[
+                #Fields for the UserCameraConfig model, including config_name, display_type, is_active, and timestamps.
                 ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
-                ('config_name', models.CharField(max_length=255)),
-                ('display_type', models.CharField(choices=[('slider', 'Slider'), ('dropdown', 'Dropdown'), ('text', 'Text')], max_length=50)),
+                ('config_name', models.CharField(max_length=255)), #CharField for storing camera configuration names
+                ('display_type', models.CharField(max_length=50, choices=[('slider', 'Slider'), ('dropdown', 'Dropdown'), ('text', 'Text')])), #CharField with choices for display types, limiting input to specified options.
+                #BooleanField to track if the configuration is active, with a default value of True.
                 ('is_active', models.BooleanField(default=True)),
                 ('created_at', models.DateTimeField(auto_now_add=True)),
                 ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
```
```diff
--- camera-app-backend-main/myapp/migrations/__init__.py
+++ camera-app-backend-main/myapp/migrations/__init__.py
@@ -1 +1 @@
+# Empty __init__.py file to make 'migrations' directory as a Python package.
```
```diff
--- camera-app-backend-main/myapp/models.py
+++ camera-app-backend-main/myapp/models.py
@@ -3,11 +3,13 @@
 from django.contrib.auth.models import User

 # Create your models here.
+#Model representing light pins, with fields for pin number and description.
 class LightPin(models.Model):
-    pin_number = models.IntegerField(unique=True)
-    description = models.CharField(max_length=255, blank=True, null=True)
+    pin_number = models.IntegerField(unique=True) # Pin number for light control, must be unique
+    description = models.CharField(max_length=255, blank=True, null=True) # Optional description for the light pin

     def __str__(self):
+        #Unicode representation for LightPin instances, showing pin number and description.
         return f"Pin {self.pin_number}: {self.description or 'No description'}"

 class MountedDevice(models.Model):
@@ -18,11 +20,13 @@
     type = models.CharField(max_length=50)  # e.g., 'NFS', 'local', etc.

     def __str__(self):
+        #Unicode representation for MountedDevice instances, showing name, type, and path.
         return f"{self.name} ({self.type}) - {self.path}"
-    
+
 class UserCameraConfig(models.Model):
+    #Model to store user-specific camera configurations, linked to Django's User model.
     user = models.ForeignKey(User, on_delete=models.CASCADE)
-    config_name = models.CharField(max_length=255)  # Camera setting name
+    config_name = models.CharField(max_length=255)  # Camera setting name. CharField for storing camera configuration names
     display_type = models.CharField(max_length=50, choices=[('slider', 'Slider'), ('dropdown', 'Dropdown'), ('text', 'Text')])
     is_active = models.BooleanField(default=True)  # User can hide/show elements
     created_at = models.DateTimeField(auto_now_add=True)
```
```diff
--- camera-app-backend-main/myapp/serializers.py
+++ camera-app-backend-main/myapp/serializers.py
@@ -3,12 +3,14 @@
 from .models import MountedDevice,LightPin

 class MountedDeviceSerializer(serializers.ModelSerializer):
+    #Serializer class for MountedDevice model to convert model instances to Python datatypes and vice versa.
     class Meta:
         model = MountedDevice
         fields = '__all__'


 class LightPinSerializer(serializers.ModelSerializer):
+    #Serializer for LightPin model, specifying all fields to be included in serialization.
     class Meta:
         model = LightPin
         fields = ['id', 'pin_number', 'description']
```
```diff
--- camera-app-backend-main/myapp/templates/camera_control.html
+++ camera-app-backend-main/myapp/templates/camera_control.html
@@ -21,7 +21,7 @@
 <body>
   <div class="container">
     <h1 class="mt-4">Camera Configuration Control</h1>
-
+    <!-- Container for displaying alert messages -->
     <!-- Alerts -->
     <div id="alert-container"></div>

@@ -33,12 +33,14 @@
       </div>
     </div>

+    <!-- Button to toggle visibility of the configuration customization panel -->
     <!-- Customization Panel -->
     <button class="btn btn-info mb-3" id="toggle-customization">Customize UI</button>
     <div id="config-customization" class="card p-3 hidden"></div>

+    <!-- Container to hold the list of camera configuration settings -->
     <!-- Configuration Settings -->
-    <div id="config-list" class="config-container"></div>
+    <div id="config-list" class="config-container"></div> <!-- Configuration settings will be loaded here -->

     <!-- Save Changes Button -->
     <button id="save-all" class="btn btn-primary mt-3">Save All Changes</button>
@@ -51,12 +53,14 @@
 
   <script>
     let originalConfigs = {};
-
+    // Function to display alerts
     function showAlert(message, type) {
       $("#alert-container").html(`<div class="alert alert-${type}">${message}</div>`);
       setTimeout(() => $(".alert").fadeOut(), 3000);
     }

+    // Fetches camera configurations and user preferences from API endpoints
+    // and then renders the configurations on the page.
     function fetchConfigs() {
       $.get('/api/v1/camera-status/camera-configs/', function(response) {
         $.get('/api/v1/get-user-preferences/', function(prefResponse) {
@@ -66,6 +70,8 @@
       }).fail(() => showAlert("Error fetching configurations", "danger"));
     }

+    // Applies user preferences to the camera configurations, rendering
+    // only active configurations with the display type preferred by the user.
     function applyUserPreferences(configs, preferences) {
       let container = $("#config-list").empty();
       let prefMap = {};
@@ -84,6 +90,8 @@
       });
     }

+    // Generates the HTML input element based on the configuration's display type
+    // and range (for dropdowns and sliders).
     function generateInput(config, displayType) {
       if (displayType === "slider" && config.range) {
         return `<input type="range" class="form-control" id="${config.name}" value="${config.value}" min="${config.range[0]}" max="${config.range[config.range.length - 1]}">`;
@@ -94,6 +102,9 @@
       }
     }

+    // Renders customization options for each configuration setting in a
+    // separate panel, allowing users to change display types and toggle
+    // visibility.
     function renderCustomizationOptions(configs, preferences) {
       let container = $("#config-customization").empty();
       configs.forEach(config => {
@@ -112,6 +123,8 @@
       container.append('<button id="save-preferences" class="btn btn-success mt-3">Save Preferences</button>');
     }

+    // Handles the click event for updating a single configuration.
+    // It reads the new value from the input and sends a POST request to the API.
     $(document).on("click", ".update-config", function() {
       let configName = $(this).data("config");
       let newValue = $("#" + configName).val();
@@ -120,6 +133,9 @@
         showAlert(`Updated ${configName} successfully`, "success");
       }).fail(() => showAlert(`Error updating ${configName}`, "danger"));
     });

+    // Handles the click event for saving all configuration changes in a batch.
+    // It gathers all configuration values from the form and sends a POST
+    // request to the API for batch update.
     $(document).on("click", "#save-all", function() {
       let batchData = [];
       $("#config-list .form-control").each(function() {
@@ -133,10 +149,13 @@
       }).fail(() => showAlert("Error performing batch update", "danger"));
     });

+    // Toggles the visibility of the configuration customization panel.
     $(document).on("click", "#toggle-customization", function() {
       $("#config-customization").toggleClass("hidden");
     });

+    // Handles saving user preferences for UI customization.
+    // It collects display types and visibility settings for each configuration.
     $(document).on("click", "#save-preferences", function() {
       let preferences = [];
       $(".config-display-type").each(function() {
@@ -152,6 +171,8 @@
       }).fail(() => showAlert("Error saving preferences", "danger"));
     });

+    // Implements a search functionality to filter configuration settings
+    // based on user input in the search field.
     $("#config-search").on("keyup", function() {
       let query = $(this).val().toLowerCase();
       $(".config-group").each(function() {
@@ -159,12 +180,14 @@
       });
     });

+    // Resets the search filter, showing all configuration settings.
     function resetSearch() {
       $("#config-search").val("");
       $(".config-group").show();
     }

     function getCSRFToken() {
+    // Function to extract CSRF token from cookies for Django CSRF protection.
     let csrftoken = null;
     document.cookie.split(';').forEach(cookie => {
         let [name, value] = cookie.trim().split('=');
@@ -174,23 +197,13 @@
 }


-// $(document).on("click", "#capture-batch", function() {
-//     $.ajax({
-//         url: "/api/v1/capture-batch",
-//         method: "POST",
-//         contentType: "application/json",
-//         headers: { "X-CSRFToken": getCSRFToken() }, // Include CSRF token
-//         data: JSON.stringify({"mount_point": "/mnt/synology"}), // Send an empty JSON body
-//         success: function(response) {
-//             $("#capture-response").html(`<div class="alert alert-info">Capture Response: ${JSON.stringify(response)}</div>`);
-//         },
-//         error: function(xhr) {
-//             showAlert(`Error capturing batch image: ${xhr.responseText}`, "danger");
-//         }
-//     });
-// });
-
+    // Capture Batch Image
+    // Sends an AJAX POST request to capture a batch of images,
+    // including a loading spinner and error handling.
+    //On successful capture, it updates the response area with API feedback.
+    //In case of failure, it displays an error alert.
 $(document).on("click", "#capture-batch", function() {
+    // Disables the capture button and shows a loading spinner to indicate processing.
     let button = $(this); // Get button reference
     button.prop("disabled", true); // Disable button
     let originalText = button.html(); // Store original button text
```
```diff
--- camera-app-backend-main/myapp/templates/camera_control_test.html ---
+++ camera-app-backend-main/myapp/templates/camera_control_test.html
@@ -267,7 +267,7 @@
 }


-$(document).on("click", "#capture-batch", function() {
+function captureBatch() {
     let button = $(this); // Get button reference
     button.prop("disabled", true); // Disable button
     let originalText = button.html(); // Store original button text
@@ -301,7 +301,7 @@
       $("button").prop("disabled", false);
     }

-    $(document).on("click", "#capture-label", function() {
+    function captureLabel(callback) {
       let button = $(this);
       button.prop("disabled", true);
       let originalText = button.html();
@@ -315,18 +315,18 @@
         data: JSON.stringify({"mount_point": "/mnt/synology"}), // Modify as needed
         success: function(response) {
           $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
-        },
+          if (callback) callback(); // Execute callback after successful capture
+        }, // Error callback to handle failures
         error: function(xhr) {
           showAlert(`Error capturing label image: ${xhr.responseText}`, "danger");
-        },
+        }, // Complete callback to re-enable button and restore text
         complete: function() {
           button.prop("disabled", false);
           button.html(originalText);
         }
       });
-    });
-
-
+    }
+    //Capture Sheer Image
     function captureSheer() {
     let button = $("#capture-sheer");
     button.prop("disabled", true);
@@ -352,10 +352,10 @@
         complete: function() {
             button.prop("disabled", false);
             button.html(originalText);
-        }
+        } // Complete callback to re-enable button and restore text
       });
 }
-
+    //Fetch configs on page load
     fetchConfigs();

     function captureBatch() {
@@ -377,7 +377,7 @@
         complete: function() {
             button.prop("disabled", false);
             button.html(originalText); // Restore original text
-            enableButtons();
+            enableButtons(); // Enable buttons after completion
         }
       });
     }
@@ -401,20 +401,23 @@
         }
       }, 1000);
     }
-
+    // Start Capture
     function captureLabel(callback) {
       let button = $("#capture-label");
       button.prop("disabled", true);
       let originalText = button.html();
       button.html('<span class="spinner-border spinner-border-sm"></span> Capturing Label...');

       $.ajax({
+        // Ajax request to capture label image
         url: "/api/v1/capture-label-test",
         method: "POST",
         contentType: "application/json",
         headers: { "X-CSRFToken": getCSRFToken() },
         data: JSON.stringify({"mount_point": "/mnt/synology"}), 
         success: function(response) {
+          // Success: display response and execute callback
+          // Display success message in the response container
           $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
           if (callback) callback();
         },
@@ -428,19 +431,22 @@
         }
       });
     }
+    // Start Capture Button Click Event
     $("#start-capture").on("click", function() {
       disableButtons(); // Disable all buttons
       $("#start-capture").prop("disabled", true); // Keep Start Capture disabled

       captureLabel(function() {
         startCountdown(10, function() {
+          // Start batch capture after countdown
           captureBatch();
         });
       });
     });
-
+    // Capture Label Button Click Event
     $("#capture-label").on("click", function() {
       captureLabel();
     });
+    // Capture Batch Button Click Event
     $("#capture-batch").on("click", function() {
       captureBatch();
     });
```
```diff
--- camera-app-backend-main/myapp/views/light_control_view.py
+++ camera-app-backend-main/myapp/views/light_control_view.py
@@ -46,7 +46,7 @@
         except LightPin.DoesNotExist:
             return Response({
                 "success": False,
-                "msg": "Pin not found",
+                "msg": "Pin not found.",
                 "data": {}
             }, status=status.HTTP_404_NOT_FOUND)
         except Exception as e:
@@ -66,7 +66,7 @@
         except LightPin.DoesNotExist:
             return Response({
                 "success": False,
-                "msg": "Pin not found",
+                "msg": "Pin not found.",
                 "data": {}
             }, status=status.HTTP_404_NOT_FOUND)
         except Exception as e:
```
```diff
--- camera-app-backend-main/myapp/views/live_view_view.py
+++ camera-app-backend-main/myapp/views/live_view_view.py
@@ -30,7 +30,7 @@
                 logging.error(f"Error initializing camera: {e}")
                 return Response({'error': 'Camera is not connected or an error occurred during initialization.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

-            # Configure the camera
+            # # Configure the camera
             config = gp.check_result(gp.gp_camera_get_config(camera))
             OK, image_format = gp.gp_widget_get_child_by_name(config, 'imageformat')
             if OK >= gp.GP_OK:
```
```diff
--- camera-app-backend-main/myapp/views/show_images_view.py
+++ camera-app-backend-main/myapp/views/show_images_view.py
@@ -14,7 +14,7 @@
             if not mount_point:
                 return Response({
                     "success": False,
-                    "msg": "mount_point is required.",
+                    "msg": "The 'mount_point' parameter is required",
                     "data": {}
                 }, status=status.HTTP_400_BAD_REQUEST)

@@ -25,7 +25,7
