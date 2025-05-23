import gphoto2 as gp
import threading
import time
import socket
import http.server
import socketserver
from urllib.parse import urlparse
from io import BytesIO
from PIL import Image
import signal
import logging
import os
import psutil

# --- Configuration ---
HTTP_PORT = 8080
WIDTH = 640
HEIGHT = 480
FPS = 15  # Target FPS for camera capture
JPEG_QUALITY = 80  # JPEG quality for compression
CAMERA_INIT_RETRY_DELAY = 5
FRAME_CAPTURE_RETRY_DELAY = 1
PID_FILE = "/tmp/live_view.pid"

# --- Global Variables ---
camera = None
httpd = None
shutdown_event = threading.Event()
latest_frame_bytes = None
frame_lock = threading.Lock()

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(threadName)s] - %(message)s',
    handlers=[
        logging.FileHandler('/tmp/liveview.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# --- Helper Function ---
def get_ip_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.1)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        logger.warning("Could not determine local IP address, using 127.0.0.1")
        return "127.0.0.1"

# --- MJPEG Streaming Server ---
class MJPGHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        global latest_frame_bytes
        parsed_path = urlparse(self.path)

        if parsed_path.path == '/stream.mjpg':
            self.send_response(200)
            self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=--jpgboundary')
            self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, pre-check=0, post-check=0, max-age=0')
            self.send_header('Connection', 'close')
            self.send_header('Pragma', 'no-cache')
            self.end_headers()
            try:
                while not shutdown_event.is_set():
                    with frame_lock:
                        frame_to_send = latest_frame_bytes

                    if frame_to_send:
                        self.wfile.write(b"--jpgboundary\r\n")
                        self.send_header('Content-Type', 'image/jpeg')
                        self.send_header('Content-Length', str(len(frame_to_send)))
                        self.end_headers()
                        self.wfile.write(frame_to_send)
                        self.wfile.write(b'\r\n')
                        self.wfile.flush()
                    else:
                        time.sleep(0.01)

                    if self.wfile.closed:
                        break

            except (BrokenPipeError, ConnectionResetError):
                logger.info(f"Client {self.client_address} disconnected.")
            except Exception as e:
                logger.error(f"Error in MJPEG stream handler: {e}", exc_info=True)
            finally:
                logger.info(f"MJPEG stream ended for client {self.client_address}.")

        elif parsed_path.path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            html_content = f"""
            <!DOCTYPE html>
            <html lang="en">
              <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>DSLR Live View</title>
                <style>
                  * {{
                    margin: 0;
                    padding: 0;
                    box-sizing: border-box;
                  }}
                  html, body {{
                    width: 100%;
                    height: 100%;
                    overflow: hidden;
                    background-color: #000;
                  }}
                  img {{
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    width: 100vw;
                    height: 100vh;
                    min-width: 100vw;
                    min-height: 100vh;
                    object-fit: contain;
                    z-index: 1;
                  }}
                </style>
              </head>
              <body>
                <img src="/stream.mjpg" alt="Live Stream">
              </body>
            </html>
            """.encode('utf-8')
            self.wfile.write(html_content)
        elif parsed_path.path == '/testlive':
            try:
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.end_headers()
                with open('lightbox_backend/myapp/templates/testlive.html', 'rb') as f:
                    self.wfile.write(f.read())
            except FileNotFoundError:
                logger.error("testlive.html not found at lightbox_backend/myapp/templates/testlive.html")
                self.send_error(404, " HTML File not found")
            except Exception as e:
                logger.error(f"Error serving testlive.html: {e}", exc_info=True)
                self.send_error(500, "Internal server error")
        elif parsed_path.path == '/static/js/testlive.js':
            try:
                self.send_response(200)
                self.send_header('Content-Type', 'text/javascript')
                self.end_headers()
                with open('lightbox_backend/myapp/static/js/testlive.js', 'rb') as f:
                    self.wfile.write(f.read())
            except FileNotFoundError:
                logger.error("testlive.js not found at lightbox_backend/myapp/static/js/testlive.js")
                self.send_error(404, "File not found")
            except Exception as e:
                logger.error(f"Error serving testlive.js: {e}", exc_info=True)
                self.send_error(500, "Internal server error")
        else:
            self.send_error(404, "File not found")

def start_http_server():
    global httpd
    class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
        daemon_threads = True
        allow_reuse_address = True

    server_address = ('', HTTP_PORT)
    httpd = ThreadingTCPServer(server_address, MJPGHandler)
    ip_address = get_ip_address()
    logger.info(f"Serving MJPEG stream at http://{ip_address}:{HTTP_PORT}/stream.mjpg")
    logger.info(f"View default HTML page at http://{ip_address}:{HTTP_PORT}/")
    logger.info(f"View full-screen live view at http://{ip_address}:{HTTP_PORT}/testlive")
    try:
        httpd.serve_forever()
    except Exception as e:
        if not shutdown_event.is_set():
            logger.error(f"HTTP server error: {e}", exc_info=True)
    finally:
        logger.info("HTTP server has shut down.")

# --- Camera Handling ---
def init_camera():
    global camera
    while not shutdown_event.is_set():
        try:
            logger.info("Attempting to initialize camera...")
            camera_list = list(gp.Camera.autodetect())
            if not camera_list:
                logger.warning(f"No camera detected. Retrying in {CAMERA_INIT_RETRY_DELAY}s...")
                time.sleep(CAMERA_INIT_RETRY_DELAY)
                continue

            port = camera_list[0][1]
            addr = camera_list[0][0]
            logger.info(f"Found camera: {addr} on port {port}")

            camera = gp.Camera()
            port_info_list = gp.PortInfoList()
            port_info_list.load()
            idx = port_info_list.lookup_path(port)
            camera.set_port_info(port_info_list[idx])

            camera.init()
            logger.info("Camera initialized successfully.")
            return True
        except gp.GPhoto2Error as ex:
            logger.error(f"GPhoto2Error during camera init: [{ex.code}] {ex.string}. Retrying in {CAMERA_INIT_RETRY_DELAY}s...")
            if camera:
                try:
                    camera.exit()
                except gp.GPhoto2Error:
                    pass
                camera = None
            time.sleep(CAMERA_INIT_RETRY_DELAY)
        except Exception as e:
            logger.error(f"Unexpected error during camera init: {e}. Retrying in {CAMERA_INIT_RETRY_DELAY}s...", exc_info=True)
            if camera:
                try:
                    camera.exit()
                except gp.GPhoto2Error:
                    pass
                camera = None
            time.sleep(CAMERA_INIT_RETRY_DELAY)
    return False

def _capture_and_process_one_frame():
    global camera
    if not camera:
        logger.warning("Camera not available for frame capture.")
        return None

    try:
        file_path = camera.capture_preview()
        if hasattr(file_path, 'folder') and hasattr(file_path, 'name'):
            camera_file = camera.file_get(file_path.folder, file_path.name, gp.GP_FILE_TYPE_NORMAL)
        else:
            camera_file = file_path
        file_data = camera_file.get_data_and_size()
        img_bytes_raw = bytes(file_data)

        img = Image.open(BytesIO(img_bytes_raw))
        if img.size != (WIDTH, HEIGHT) or img.format != 'JPEG':
            img = img.convert('RGB')
            img = img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
            byte_io = BytesIO()
            img.save(byte_io, format='JPEG', quality=JPEG_QUALITY)
            return byte_io.getvalue()
        else:
            return img_bytes_raw

    except gp.GPhoto2Error as ex:
        logger.error(f"GPhoto2Error capturing frame: [{ex.code}] {ex.string}")
        if ex.code == gp.GP_ERROR_CAMERA_BUSY:
            logger.warning("Camera busy, skipping frame.")
        elif ex.code in [gp.GP_ERROR_IO, gp.GP_ERROR_CAMERA_ERROR, gp.GP_ERROR_CORRUPTED_DATA, gp.GP_ERROR_TIMEOUT]:
            logger.error("Serious camera error. Attempting to re-initialize camera.")
            if camera:
                try:
                    camera.exit()
                except gp.GPhoto2Error:
                    pass
            camera = None
            init_camera()
        return None
    except Exception as ex:
        logger.error(f"Unexpected error processing frame: {ex}", exc_info=True)
        return None

def capture_frames_continuously():
    global latest_frame_bytes, camera

    while not camera and not shutdown_event.is_set():
        logger.info("Waiting for camera to be initialized by main thread...")
        time.sleep(1)
    if shutdown_event.is_set():
        return

    logger.info("Starting continuous frame capture.")
    last_capture_time = time.monotonic()

    while not shutdown_event.is_set():
        if not camera:
            logger.warning("Camera not initialized. Attempting re-initialization...")
            if not init_camera():
                time.sleep(CAMERA_INIT_RETRY_DELAY)
                continue

        jpeg_frame_data = _capture_and_process_one_frame()

        if jpeg_frame_data:
            with frame_lock:
                latest_frame_bytes = jpeg_frame_data
        else:
            logger.debug("No frame captured in this cycle.")
            time.sleep(FRAME_CAPTURE_RETRY_DELAY)

        current_time = time.monotonic()
        elapsed_time = current_time - last_capture_time
        wait_time = (1.0 / FPS) - elapsed_time
        if wait_time > 0:
            time.sleep(wait_time)
        last_capture_time = time.monotonic()

    logger.info("Frame capture thread stopped.")

# --- Main Application Logic ---
def signal_handler(sig, frame):
    logger.info(f"Signal {sig} received. Shutting down...")
    shutdown_event.set()

def main():
    global camera, httpd

    # Check for stale PID file
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE, 'r') as f:
                pid = int(f.read().strip())
            if psutil.pid_exists(pid):
                logger.warning(f"Process with PID {pid} already running. Terminating it...")
                psutil.Process(pid).terminate()
                psutil.Process(pid).wait(timeout=5)
            os.remove(PID_FILE)
        except Exception as e:
            logger.error(f"Error handling stale PID file: {e}")
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)

    # Write PID to file
    try:
        with open(PID_FILE, 'w') as f:
            f.write(str(os.getpid()))
        logger.info(f"Process started with PID: {os.getpid()}, PID file: {PID_FILE}")
    except Exception as e:
        logger.error(f"Failed to write PID file: {e}")
        return

    # Setup signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    logger.info("Application starting...")

    if not init_camera():
        logger.error("Failed to initialize camera after multiple attempts. Exiting.")
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
        return

    # Start the frame capture thread
    capture_thread = threading.Thread(target=capture_frames_continuously, name="FrameCaptureThread", daemon=True)
    capture_thread.start()

    # Start the HTTP server thread
    http_thread = threading.Thread(target=start_http_server, name="HTTPServerThread", daemon=True)
    http_thread.start()

    logger.info("Streaming live view. Press Ctrl+C or send SIGTERM to stop.")

    # Keep the main thread alive until shutdown is signaled
    try:
        while not shutdown_event.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt in main loop. Shutting down...")
        shutdown_event.set()
    finally:
        logger.info("Shutdown initiated. Cleaning up resources...")

        # Release camera first to free it quickly
        if camera:
            logger.info("Releasing camera...")
            try:
                camera.exit()
                logger.info("Camera released successfully.")
            except gp.GPhoto2Error as e:
                logger.error(f"Error releasing camera: {e}")
            camera = None

        if capture_thread.is_alive():
            logger.info("Waiting for frame capture thread to finish...")
            capture_thread.join(timeout=5)
            if capture_thread.is_alive():
                logger.warning("Frame capture thread did not finish in time.")

        if httpd:
            logger.info("Shutting down HTTP server...")
            httpd.shutdown()
            httpd.server_close()
        if http_thread.is_alive():
            logger.info("Waiting for HTTP server thread to finish...")
            http_thread.join(timeout=5)
            if http_thread.is_alive():
                logger.warning("HTTP server thread did not finish in time.")

        # Remove PID file
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
            logger.info(f"Removed PID file: {PID_FILE}")

        logger.info("Application has shut down.")

if __name__ == "__main__":
    main()
