from django.shortcuts import render

# myapp/views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

class ItemListView(APIView):
    def get(self, request):
        # Hardcoded data
        data = [
            {"id": 1, "name": "Item 1", "description": "Description of item 1"},
            {"id": 2, "name": "Item 2", "description": "Description of item 2"},
            {"id": 3, "name": "Item 3", "description": "Description of item 3"},
        ]
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        # Normally, you would handle posted data here
        return Response({"message": "POST request received"}, status=status.HTTP_201_CREATED)

class ItemDetailView(APIView):
    def get(self, request, item_id):
        # Hardcoded data
        data = {"id": item_id, "name": f"Item {item_id}", "description": f"Description of item {item_id}"}
        return Response(data, status=status.HTTP_200_OK)

    def put(self, request, item_id):
        # Normally, you would handle updates here
        return Response({"message": f"PUT request received for item {item_id}"}, status=status.HTTP_200_OK)

    def delete(self, request, item_id):
        # Normally, you would handle deletion here
        return Response({"message": f"DELETE request received for item {item_id}"}, status=status.HTTP_204_NO_CONTENT)

