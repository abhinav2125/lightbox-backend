from PIL import Image
import rawpy
import os
import glob
import logging
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from myapp.models import MountedDevice
from django.views.generic import TemplateView


class ImageGroupListView(APIView):
    CAPTURE_DIR = "/capture"
    THUMBNAIL_DIR = "/capture/thumbnails"

    def ensure_thumbnail_dir(self, mount_point):
        thumbnail_dir = os.path.join(mount_point, self.THUMBNAIL_DIR.lstrip('/'))
        os.makedirs(thumbnail_dir, exist_ok=True)
        return thumbnail_dir

    def generate_thumbnail(self, image_path, thumbnail_path):
        try:
            with rawpy.imread(image_path) as raw:
                rgb = raw.postprocess()
            img = Image.fromarray(rgb)
            img.thumbnail((100, 100))
            img.save(thumbnail_path, 'JPEG', quality=90)
            logging.info(f"Thumbnail generated: {thumbnail_path}")
            return True
        except Exception as e:
            logging.error(f"Failed to generate thumbnail for {image_path}: {e}")
            return False

    def generate_fullsize_jpeg(self, image_path, jpeg_path):
        try:
            with rawpy.imread(image_path) as raw:
                rgb = raw.postprocess()
            img = Image.fromarray(rgb)
            img.save(jpeg_path, 'JPEG', quality=90)
            logging.info(f"Full-size JPEG generated: {jpeg_path}")
            return True
        except Exception as e:
            logging.error(f"Failed to generate JPEG for {image_path}: {e}")
            return False

    def get_image_groups(self, mount_point):
        if not os.path.isdir(mount_point + self.CAPTURE_DIR):
            logging.error(f"Capture directory {mount_point + self.CAPTURE_DIR} does not exist")
            return []

        pattern = os.path.join(mount_point + self.CAPTURE_DIR, "*_*.arw")
        existing_files = glob.glob(pattern)
        groups = {}
        thumbnail_dir = self.ensure_thumbnail_dir(mount_point)

        for file in existing_files:
            filename = os.path.basename(file)
            try:
                group_num = filename.split('_')[0]
                thumbnail_filename = f"{os.path.splitext(filename)[0]}_thumb.jpg"
                thumbnail_path = os.path.join(thumbnail_dir, thumbnail_filename)
                relative_thumbnail_path = f"/media{os.path.join(self.THUMBNAIL_DIR, thumbnail_filename)}"
                fullsize_filename = f"{os.path.splitext(filename)[0]}.jpg"
                fullsize_path = os.path.join(thumbnail_dir, fullsize_filename)
                relative_fullsize_path = f"/media{os.path.join(self.THUMBNAIL_DIR, fullsize_filename)}"

                if not os.path.exists(thumbnail_path):
                    self.generate_thumbnail(file, thumbnail_path)
                if not os.path.exists(fullsize_path):
                    self.generate_fullsize_jpeg(file, fullsize_path)

                if group_num not in groups:
                    groups[group_num] = []
                groups[group_num].append({
                    "filename": filename,
                    "path": relative_fullsize_path,  # Use JPEG for modal
                    "thumbnail_path": relative_thumbnail_path
                })
            except (ValueError, IndexError):
                logging.warning(f"Skipping invalid filename format: {filename}")
                continue

        result = [
            {
                "group_number": group_num,
                "images": sorted(images, key=lambda x: x['filename']),
                "image_count": len(images)
            }
            for group_num, images in sorted(groups.items(), key=lambda x: x[0])
        ]
        return result

    def get(self, request):
        try:
            mount_point = request.query_params.get('mount_point')
            if not mount_point:
                return Response({
                    "success": False,
                    "msg": "mount_point is required.",
                    "data": []
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                MountedDevice.objects.get(path=mount_point)
            except MountedDevice.DoesNotExist:
                return Response({
                    "success": False,
                    "msg": f"mount_point {mount_point} is not found in the database.",
                    "data": []
                }, status=status.HTTP_404_NOT_FOUND)

            groups = self.get_image_groups(mount_point)
            return Response({
                "success": True,
                "msg": "Image groups retrieved successfully.",
                "data": groups
            }, status=status.HTTP_200_OK)

        except Exception as e:
            logging.error(f"Error retrieving image groups: {e}")
            return Response({
                "success": False,
                "msg": "An unexpected error occurred.",
                "data": {"error": str(e)}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            
class image_groups_page(TemplateView):
    template_name = 'image_list.html'