import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib
import gphoto2 as gp
import sys
import tempfile
import os
import time

def on_bus_message(bus, message, loop):
    """Handle GStreamer bus messages."""
    if message.type == Gst.MessageType.ERROR:
        err, debug = message.parse_error()
        print(f"GStreamer Error: {err}, Debug: {debug}")
        loop.quit()
    elif message.type == Gst.MessageType.EOS:
        print("End of Stream")
        loop.quit()
    elif message.type == Gst.MessageType.WARNING:
        warn, debug = message.parse_warning()
        print(f"GStreamer Warning: {warn}, Debug: {debug}")
    elif message.type == Gst.MessageType.STATE_CHANGED:
        old_state, new_state, _ = message.parse_state_changed()
        print(f"State changed: {old_state} -> {new_state}")
    return True

def on_appsrc_need_data(src, length, user_data):
    """Callback to supply data to appsrc from camera preview."""
    camera, context = user_data
    try:
        camera_file = gp.CameraFile()
        camera.capture_preview(camera_file, context)
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_file:
            temp_filename = temp_file.name
            camera_file.save(temp_filename)
            with open(temp_filename, 'rb') as f:
                data = f.read()
        os.unlink(temp_filename)
        print(f"Data type: {type(data)}, Size: {len(data)}, Timestamp: {time.time()}")
        if not isinstance(data, bytes):
            raise ValueError(f"Expected bytes, got {type(data)}")
        buffer = Gst.Buffer.new_wrapped(data)
        src.emit("push-buffer", buffer)
    except (gp.GPhoto2Error, ValueError) as e:
        print(f"Error capturing or processing preview: {e}")
        src.emit("end-of-stream")

def main():
    Gst.init(sys.argv)
    os.environ["GST_DEBUG"] = "appsrc:5,jpegdec:5,v4l2h264enc:5,3"  # Debug key elements
    pipeline_str = (
        # "appsrc name=source caps=image/jpeg ! "
        # "jpegdec ! queue ! videoconvert ! "
        # "video/x-raw,format=YUY2,width=320,height=240,framerate=5/1 ! "
        # "queue ! v4l2h264enc extra-controls=\"controls,video_bitrate=300000;\" ! "
        # "h264parse ! matroskamux ! filesink location=/tmp/test.mkv"
        # Test minimal pipeline first:
        "appsrc name=source caps=image/jpeg ! jpegdec ! fakesink"
        # Switch to HLS after test.mkv works:
        # "h264parse ! hlssink2 location=/tmp/hls/segment%d.ts playlist-location=/tmp/hls/playlist.m3u8 target-duration=5 max-files=5"
    )
    try:
        pipeline = Gst.parse_launch(pipeline_str)
    except GLib.Error as error:
        print(f"Error creating pipeline: {error}")
        sys.exit(1)

    appsrc = pipeline.get_by_name("source")
    if not appsrc:
        print("Error: Could not find appsrc element")
        sys.exit(1)

    context = gp.Context()
    camera = gp.Camera()
    try:
        camera.init(context)
    except gp.GPhoto2Error as e:
        print(f"Error initializing camera: {e}")
        sys.exit(1)

    appsrc.set_property("stream-type", "stream")
    appsrc.set_property("format", "time")
    appsrc.set_property("is-live", True)
    appsrc.set_property("block", True)
    appsrc.set_property("min-latency", 0)
    appsrc.set_property("max-latency", Gst.SECOND // 2)  # 500ms
    appsrc.connect("need-data", on_appsrc_need_data, (camera, context))

    bus = pipeline.get_bus()
    bus.add_signal_watch()
    loop = GLib.MainLoop()
    bus.connect("message", on_bus_message, loop)

    os.makedirs("/tmp/hls", exist_ok=True)
    os.chmod("/tmp/hls", 0o777)

    pipeline.set_state(Gst.State.PLAYING)
    try:
        print("Starting camera live view streaming...")
        loop.run()
    except KeyboardInterrupt:
        print("\nStopping stream...")
    except Exception as e:
        print(f"Error during streaming: {e}")
    finally:
        pipeline.set_state(Gst.State.NULL)
        camera.exit(context)
        loop.quit()

if __name__ == "__main__":
    main()