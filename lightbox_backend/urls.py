# myproject/urls.py
from django.contrib import admin
from django.urls import path, include
from myapp.views.getCameraInfoView import CameraInfoView
from myapp.views.lightControlViews import TurnOffAllLights, TurnOnLight, TurnOffLight
# from myapp.views.cameraSettings import CameraSettingsView
from myapp.views.camera_config_view import CameraSettingsView, SetCameraConfigView, BatchSetCameraConfigView, CameraControlView, CameraControlViewTest
from myapp.views.capture_view_test import CaptureBatchImageView as CaptureBatchImageViewTest, CaptureLabelImageView, CaptureSheerImageView, ExecuteCameraCommandsView
# , LiveViewView, StopLiveViewView
#, HLSLiveViewView
#, GStreamerLiveViewView
from myapp.views.auth_view import LoginView, OAuth2TokenView
from myapp.views.capture_view import CaptureImageView, CaptureBatchImageView
from myapp.views.live_view_view import LiveViewView
from myapp.views.camera_status_view import CameraStatusView
from myapp.views.disk_info_view import DiskInfoView
from myapp.views.file_management_view import MountedDeviceListCreateView, MountedDeviceDetailView
from myapp.views.light_control_view import LightPinListCreateView, LightPinDetailView, TurnOffAllLights, TurnOnLight, TurnOffLight, LightStatusView
from myapp.views.USBDeviceControlView import USBDeviceListView, USBDeviceControlView
from myapp.views.show_images_view import ShowImagesView
from myapp.views.user_camera_config_view import GetUserPreferences
from rest_framework.decorators import api_view
from rest_framework.response import Response
from myapp.views.image_list_view import ImageGroupListView, image_groups_page
from django.conf.urls.static import static
from django.conf import settings

@api_view(['GET'])
def health_check(request):
    return Response({
        'responseStatus': {
            'status': status.HTTP_200_OK,
            'message': 'Backend service is running'
        },
        'responseData': {
            'status': 'healthy',
            'version': '1.0.0'
        }
    })


urlpatterns = [
    
    path('admin/', admin.site.urls),
    path('health/', health_check, name='health_check'),
    #path('api/v1/camera-status/api/items/', ItemListView.as_view(), name='item-list'),
    #path('api/v1/camera-status/api/items/<int:item_id>/', ItemDetailView.as_view(), name='item-detail'),
    path('api/v1/camera-status/camera-info/', CameraInfoView.as_view(), name='camera-info'),
    path('api/v1/camera-status/lights/off-all/', TurnOffAllLights.as_view(), name='turn_off_all_lights'),
    path('api/v1/camera-status/lights/on/<int:pin>/', TurnOnLight.as_view(), name='turn_on_light'),
    path('api/v1/camera-status/lights/off/<int:pin>/', TurnOffLight.as_view(), name='turn_off_light'),
    path('api/v1/camera-status/light-status/', LightStatusView.as_view(), name='light-status'),
    path('api/v1/camera-status/camera-configs/iso/', CameraSettingsView.as_view(), name='camera-iso'),
    path('api/v1/camera-status/camera-configs/', CameraSettingsView.as_view(), name='camera-settings'),
    path('api/v1/camera-status/set-config/', SetCameraConfigView.as_view(), name='set-camera-config'),
    path('api/v1/camera-status/set-config-batch/', BatchSetCameraConfigView.as_view(), name='batch-set-camera-configs'),
	# Login URL for generating tokens
    path('api/v1/login', LoginView.as_view(), name='login'),
    path('api/v1/auth/token/', OAuth2TokenView.as_view(), name='auth-token'),
    path('o/', include('oauth2_provider.urls', namespace='oauth2_provider')),  # OAuth2 Endpoints

    # Protected API endpoints
    path('api/v1/capture', CaptureImageView.as_view(), name='capture'),
    path('api/v1/capture-batch', CaptureBatchImageView.as_view(), name='capture_batch'),
    path('api/v1/camera-status/live-view/', LiveViewView.as_view(), name='live-view'),
    path('api/v1/camera-status/', CameraStatusView.as_view(), name='camera-status'),
    path('api/v1/disk-info/<int:id>/', DiskInfoView.as_view(), name='disk-info'),
    path('api/v1/mounted-devices', MountedDeviceListCreateView.as_view(), name='mounted-device-list-create'),
    path('api/v1/mounted-devices/<int:pk>', MountedDeviceDetailView.as_view(), name='mounted-device-detail'),
    path('api/v1/pins', LightPinListCreateView.as_view(), name='pin-list-create'),
    path('api/v1/pins/<int:pk>', LightPinDetailView.as_view(), name='pin-detail'),
    path('api/v1/lights/off-all', TurnOffAllLights.as_view(), name='turn-off-all-lights'),
    path('api/v1/lights/on/<int:pin_id>', TurnOnLight.as_view(), name='turn-on-light'),
    path('api/v1/lights/off/<int:pin_id>', TurnOffLight.as_view(), name='turn-off-light'),


    path('api/v1/show-images', ShowImagesView.as_view(), name='show-images'),
    # URL to list all connected USB devices
    path('api/v1/usb/devices/', USBDeviceListView.as_view(), name='usb_device_list'),

    # URL to disconnect and reconnect a USB device
    path('api/v1/usb/control/', USBDeviceControlView.as_view(), name='usb_control'),
    path('camera-control/', CameraControlView.as_view(), name='camera-control'),
    path('api/v1/get-user-preferences/', GetUserPreferences.as_view(), name='get-user-preferences'),

    #TEST URLS
    path('', CameraControlViewTest.as_view(), name='camera-control-test'),
    path('api/v1/capture-batch-test', CaptureBatchImageViewTest.as_view(), name='capture_batch_test'),
    path('api/v1/capture-label-test', CaptureLabelImageView.as_view(), name='capture_label_test'),
    path('api/v1/capture-sheer-test', CaptureSheerImageView.as_view(), name='capture_sheer_test'),

    path('api/v1/image-groups/', ImageGroupListView.as_view(), name='image-groups'),
    path('image-groups/', image_groups_page.as_view(), name='image-groups-page'),
    
    path('api/v1/execute-camera-commands/', ExecuteCameraCommandsView.as_view(), name='execute_camera_commands'),
    # path('api/v1/live-view/', LiveViewView.as_view(), name='live_view'),
    # path('api/v1/stop-live-view/', StopLiveViewView.as_view(), name='stop_live_view'),
    
    # path('api/v1/gstreamer-live-view/', GStreamerLiveViewView.as_view(), name='gstreamer_live_view'),
    # path('api/v1/hls-live-view/', HLSLiveViewView.as_view(), name='hls_live_view'), 


] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
#    path('camera-configs/', CameraSettingsView.as_view(), name='camera-settings'),
