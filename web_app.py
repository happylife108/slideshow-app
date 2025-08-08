# web_app.py
import streamlit as st
import os
import tempfile
import cv2
import numpy as np
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip, TextClip, ColorClip

# ----------------- HELPER FUNCTIONS -----------------

def load_image_bytes(uploaded_file):
    file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
    img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    return img

def resize_image(img, height=1080):
    scale = height / img.shape[0]
    new_size = (int(img.shape[1] * scale), height)
    return cv2.resize(img, new_size)

def create_3d_effect_clip(img, filename, duration=5, zoom_ratio=1.2):
    h, w = img.shape[:2]
    
    def make_frame(t):
        progress = t / duration
        zoom = 1 + (zoom_ratio - 1) * progress
        angle = (zoom_ratio - 1) * 10 * progress
        dx = 50 * progress
        dy = 20 * progress

        center = (w // 2, h // 2)
        M_rot = cv2.getRotationMatrix2D(center, angle, zoom)
        pts1 = np.float32([[0,0], [w,0], [0,h], [w,h]])
        pts2 = np.float32([[dx,dy], [w-dx,dy], [0,h], [w,h]])
        M_pers = cv2.getPerspectiveTransform(pts1, pts2)

        frame = cv2.warpPerspective(img, M_pers, (w, h))
        frame = cv2.warpAffine(frame, M_rot, (w, h))
        return frame

    clip = ImageClip(make_frame, duration=duration).set_fps(24)
    return clip

def create_cube_flip_transition(clip1, clip2, duration=1.0):
    w, h = clip1.size

    def make_frame(t):
        if t >= duration:
            return clip2.get_frame(t - duration)
        progress = t / duration
        angle = progress * 90
        rad = np.radians(angle)
        cos_a = np.cos(rad)

        img1 = clip1.get_frame(t)
        img2 = clip2.get_frame(0)

        # Warp left face
        transform_left = np.array([[cos_a, 0, (1 - cos_a) * w / 2],
                                   [0, 1, 0]])
        warped = cv2.warpAffine(img1, transform_left, (w, h), borderMode=cv2.BORDER_CONSTANT)

        # Blend
        alpha = progress
        blended = cv2.addWeighted(warped, 1 - alpha, img2, alpha, 0)
        return blended

    return ImageClip(make_frame, duration=duration)

def animated_text(text, duration, effect="typewriter"):
    if effect == "fade":
        return TextClip(text, fontsize=60, color='white').fadein(1).fadeout(1)
    elif effect == "slide_up":
        txt = TextClip(text, fontsize=60, color='yellow', font="Arial-Bold", stroke_color='black', stroke_width=2)
        return txt.set_position(lambda t: ('center', 100 + 30*t)).set_duration(duration)
    elif effect == "typewriter":
        def make_text(t):
            n = int(len(text) * min(t / 3, 1))
            cursor = " █" if int(t*2) % 2 == 0 else "  "
            return text[:n] + cursor
        return TextClip(make_text, duration=duration, fontsize=60, color='lime')
    else:
        return TextClip(text, fontsize=60, color='white')

# ----------------- STREAMLIT UI -----------------

st.title("🎬 Slideshow Creator – Mobile Friendly!")

st.write("Upload photos and create a stunning video with 3D effects!")

uploaded_images = st.file_uploader("📤 Upload Your Photos", accept_multiple_files=True, type=['jpg', 'jpeg', 'png'])
uploaded_music = st.file_uploader("🎵 Background Music (Optional)", type=['mp3', 'wav'])

duration = st.slider("⏱️ Duration per image (seconds)", 3, 10, 5)
zoom = st.slider("🔍 Zoom Effect Strength", 1.0, 1.8, 1.3)
add_titles = st.checkbox("🎨 Add Animated Titles?", True)
use_bg = st.checkbox("🎨 Use Dark Background", True)

if st.button("🎥 Generate Slideshow"):
    if not uploaded_images:
        st.error("❌ Please upload at least one image!")
    else:
        with st.spinner(f"🛠️ Creating slideshow with {len(uploaded_images)} images..."):

            clips = []
            for i, uploaded_img in enumerate(uploaded_images):
                with st.expander(f"Processing: {uploaded_img.name}"):
                    st.image(uploaded_img, width=200)

                img = load_image_bytes(uploaded_img)
                img = resize_image(img)
                clip = create_3d_effect_clip(img, uploaded_img.name, duration=duration, zoom_ratio=zoom)

                if add_titles:
                    title_text = animated_text(
                        text=uploaded_img.name.split('.')[0].upper(),
                        duration=duration,
                        effect="typewriter"
                    )
                    title_text = title_text.set_position(("center", 100)).set_duration(duration)
                    clip = CompositeVideoClip([clip, title_text])

                clip = clip.fadein(1.0).fadeout(1.0)
                clips.append(clip)

            # Apply cube flip transition
            if len(clips) > 1:
                final_clips = [clips[0]]
                for i in range(len(clips)-1):
                    trans = create_cube_flip_transition(clips[i], clips[i+1], duration=1.0)
                    final_clips.append(trans)
                    final_clips.append(clips[i+1].subclip(1.0))
                video = concatenate_videoclips(final_clips)
            else:
                video = concatenate_videoclips(clips)

            # Background
            if use_bg:
                bg = ColorClip(size=(1920, 1080), color=(20, 20, 40), duration=video.duration)
                video = CompositeVideoClip([bg, video.set_position("center")])

            # Add music
            if uploaded_music:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmpfile:
                    tmpfile.write(uploaded_music.read())
                    music_path = tmpfile.name
                try:
                    audio = AudioFileClip(music_path).volumex(0.3).subclip(0, video.duration)
                    video = video.set_audio(audio)
                except:
                    st.warning("⚠️ Audio error – skipping music.")

            # Export
            output_path = "slideshow_output.mp4"
            video.write_videofile(
                output_path,
                fps=24,
                codec="libx264",
                audio_codec="aac",
                preset="slow",
                logger=None  # silence logs in Streamlit
            )

            # Show & Download
            st.success("✅ Slideshow created!")
            with open(output_path, "rb") as f:
                st.video(f)
                st.download_button(
                    "⬇️ Download Your Video",
                    f,
                    file_name="my_slideshow.mp4",
                    mime="video/mp4"
                )