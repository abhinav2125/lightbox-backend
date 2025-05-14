import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib
import gphoto2 as gp
import sys
import tempfile
import os
import json
import websockets
import asyncio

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
        print(f"Data type: {type(data)}, Size: {len(data)}")
        if not isinstance(data, bytes):
            raise ValueError(f"Expected bytes, got {type(data)}")
        buffer = Gst.Buffer.new_wrapped(data)
        src.emit("push-buffer", buffer)
    except (gp.GPhoto2Error, ValueError) as e:
        print(f"Error capturing or processing preview: {e}")
        src.emit("end-of-stream")

async def handle_webrtc_signaling(websocket, pipeline, webrtc):
    """Handle WebRTC signaling via WebSocket."""
    async for message in websocket:
        try:
            data = json.loads(message)
            if data.get("sdp"):
                sdp = data["sdp"]
                if sdp["type"] == "offer":
                    print("Received offer")
                    answer = GstSdp.SDPMessage.new()
                    GstSdp.sdp_message_parse_buffer(sdp["sdp"].encode(), answer)
                    webrtc.emit("set-remote-description", answer, None)
                    answer_sdp = webrtc.emit("create-answer", None)
                    webrtc.emit("set-local-description", answer_sdp, None)
                    answer_sdp_text = GstSdp.sdp_message_as_text(answer_sdp)
                    await websocket.send(json.dumps({"sdp": {"type": "answer", "sdp": answer_sdp_text}}))
            elif data.get("ice"):
                candidate = data["ice"]["candidate"]
                sdp_mline_index = data["ice"]["sdpMLineIndex"]
                webrtc.emit("add-ice-candidate", sdp_mline_index, candidate)
        except Exception as e:
            print(f"Signaling error: {e}")

def on_webrtc_ice_candidate(webrtc, mline_index, candidate, websocket):
    """Send ICE candidates to the client."""
    ice_data = {"ice": {"candidate": candidate, "sdpMLineIndex": mline_index}}
    asyncio.get_event_loop().run_until_complete(websocket.send(json.dumps(ice_data)))

def main():
    Gst.init(sys.argv)
    pipeline_str = (
        "appsrc name=source caps=image/jpeg ! jpegdec ! videoconvert ! "
        "v4l2h264enc extra-controls=\"controls,video_bitrate=2000000;\" ! "
        "rtph264pay ! webrtcbin name=webrtcbin stun-server=stun://stun.l.google.com:19302"
    )
    try:
        pipeline = Gst.parse_launch(pipeline_str)
    except GLib.Error as error:
        print(f"Error creating pipeline: {error}")
        sys.exit(1)

    appsrc = pipeline.get_by_name("source")
    webrtc = pipeline.get_by_name("webrtcbin")
    if not appsrc or not webrtc:
        print("Error: Could not find appsrc or webrtcbin")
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
    appsrc.connect("need-data", on_appsrc_need_data, (camera, context))

    async def start_websocket_server():
        async with websockets.serve(
            lambda ws, path: handle_webrtc_signaling(ws, pipeline, webrtc),
            "0.0.0.0", 9000
        ):
            await asyncio.Future()

    pipeline.set_state(Gst.State.PLAYING)
    loop = GLib.MainLoop()

    asyncio.get_event_loop().run_until_complete(start_websocket_server())
    try:
        print("Starting camera live view streaming over WebRTC...")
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
