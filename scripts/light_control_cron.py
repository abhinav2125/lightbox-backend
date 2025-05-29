#!/usr/bin/env python3
import requests
import logging
import time
from datetime import datetime

# Configure logging
logging.basicConfig(
    filename='/var/log/light_control_cron.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# API configuration
BASE_URL = "http://localhost"  # Adjust to your server's base URL
LIGHT_STATUS_URL = f"{BASE_URL}/api/v1/camera-status/light-status/"
TURN_OFF_ALL_URL = f"{BASE_URL}/api/v1/camera-status/lights/off-all/"
CSRF_TOKEN_URL = f"{BASE_URL}/"  # Adjust if there's a specific endpoint for CSRF token

# Session to maintain cookies
session = requests.Session()

def get_csrf_token():
    """Retrieve CSRF token from the server."""
    try:
        response = session.get(CSRF_TOKEN_URL, timeout=5)
        response.raise_for_status()
        csrf_token = session.cookies.get('csrftoken')
        if not csrf_token:
            logging.error("Failed to retrieve CSRF token")
            return None
        logging.info("Successfully retrieved CSRF token")
        return csrf_token
    except requests.RequestException as e:
        logging.error(f"Error retrieving CSRF token: {str(e)}")
        return None

def get_light_status():
    """Fetch the status of all lights."""
    try:
        response = session.get(LIGHT_STATUS_URL, timeout=5)
        response.raise_for_status()
        data = response.json()
        if data.get('success'):
            logging.info("Successfully retrieved light statuses")
            return data.get('data', [])
        else:
            logging.error(f"Failed to retrieve light statuses: {data.get('msg', 'Unknown error')}")
            return None
    except requests.RequestException as e:
        logging.error(f"Error fetching light statuses: {str(e)}")
        return None

def turn_off_all_lights():
    """Send request to turn off all lights."""
    try:
        headers = {}
        response = session.post(TURN_OFF_ALL_URL, headers=headers, timeout=5)
        response.raise_for_status()
        data = response.json()
        if data.get('success'):
            logging.info(f"Successfully turned off all lights: {data.get('msg', 'No message')}")
            return True
        else:
            logging.error(f"Failed to turn off all lights: {data.get('msg', 'Unknown error')}")
            return False
    except requests.RequestException as e:
        logging.error(f"Error turning off all lights: {str(e)}")
        return False

def main():
    """Main function to check light status and turn off lights if any are on."""
    logging.info("Starting light status check")
    
    # # Get CSRF token
    # csrf_token = get_csrf_token()
    # if not csrf_token:
    #     logging.error("Aborting due to missing CSRF token")
    #     return

    # Get light statuses
    light_data = get_light_status()
    if light_data is None:
        logging.error("Aborting due to failure in retrieving light statuses")
        return

    # Check if any light is on
    any_light_on = any(light['is_on'] for light in light_data)
    if any_light_on:
        logging.info("At least one light is on, attempting to turn off all lights")
        success = turn_off_all_lights()
        if success:
            logging.info("All lights turned off successfully")
        else:
            logging.error("Failed to turn off all lights")
    else:
        logging.info("No lights are on, no action required")

if __name__ == "__main__":
    main()
