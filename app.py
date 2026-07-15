"""
Video Background Remover - Flask Backend
Supports multiple AI models:
  - MediaPipe Selfie Segmentation (Fast / Quality)
  - rembg U2-Net (Ultra - best quality for any subject)
Includes fine-tuning controls: mask expansion, edge feathering, threshold.
"""

import os
import uuid
import json
import base64
import threading
import time
from flask import Flask, render_template, request, jsonify, send_file, Response
from flask_cors import CORS
import cv2
import numpy as np
import mediapipe as mp
from PIL import Image

# Try importing rembg (optional but recommended)
try:
    from rembg import remove as rembg_remove, new_session
    REMBG_AVAILABLE = True
except ImportError:
    REMBG_AVAILABLE = False
    print("[WARN] rembg not installed. 'Ultra' model unavailable. Install with: pip install rembg[cpu]")

app = Flask(__name__)
CORS(app)

# Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
OUTPUT_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs')
BACKGROUNDS_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backgrounds')
ALLOWED_VIDEO_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv', 'webm'}
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'bmp'}

# Create directories
for folder in [UPLOAD_FOLDER, OUTPUT_FOLDER, BACKGROUNDS_FOLDER]:
    os.makedirs(folder, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 * 1024  # 2GB max

# Processing state tracker
processing_jobs = {}

# Lazy-load rembg session (heavy model, load once)
_rembg_session = None
def get_rembg_session():
    global _rembg_session
    if _rembg_session is None and REMBG_AVAILABLE:
        try:
            import onnxruntime as ort
            available = ort.get_available_providers()
            # Prioritize GPU providers over CPU
            preferred_providers = [
                'CUDAExecutionProvider',
                'CoreMLExecutionProvider',
                'DmlExecutionProvider',
                'CPUExecutionProvider'
            ]
            # Filter to only the ones actually available on this system
            active_providers = [p for p in preferred_providers if p in available]
            
            # Use u2net_human_seg instead of generic u2net to avoid keeping furniture/chairs
            _rembg_session = new_session("u2net_human_seg", providers=active_providers)
        except Exception as e:
            print(f"[WARN] Error setting up GPU providers, falling back to default: {e}")
            _rembg_session = new_session("u2net_human_seg")
            
    return _rembg_session


def allowed_video(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_VIDEO_EXTENSIONS


def allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


# ─── Shared mask refinement ──────────────────────────────────────────────────

def refine_mask(binary_mask, edge_smooth=3, mask_expand=0, feather=5):
    """
    Refine a binary segmentation mask with expansion/contraction and feathering.

    Args:
        binary_mask: float32 mask (0.0 to 1.0), shape (H, W)
        edge_smooth: kernel size for morphological smoothing
        mask_expand: positive = dilate (expand subject), negative = erode (shrink)
        feather: Gaussian blur size for soft edge transition
    Returns:
        Refined float32 mask (0.0 to 1.0)
    """
    mask_uint8 = (binary_mask * 255).astype(np.uint8)

    # Step 1: Mask expansion / contraction
    if mask_expand != 0:
        expand_kernel = np.ones((abs(mask_expand), abs(mask_expand)), np.uint8)
        if mask_expand > 0:
            mask_uint8 = cv2.dilate(mask_uint8, expand_kernel, iterations=1)
        else:
            mask_uint8 = cv2.erode(mask_uint8, expand_kernel, iterations=1)

    # Step 2: Morphological cleanup (close holes)
    if edge_smooth > 1:
        smooth_kernel = np.ones((edge_smooth, edge_smooth), np.uint8)
        mask_uint8 = cv2.morphologyEx(mask_uint8, cv2.MORPH_CLOSE, smooth_kernel)

    # Step 3: Edge feathering (soft transition)
    if feather > 0:
        feather_size = feather | 1  # Ensure odd
        mask_uint8 = cv2.GaussianBlur(mask_uint8, (feather_size, feather_size), 0)

    return mask_uint8.astype(np.float32) / 255.0


def segment_frame_mediapipe(frame_rgb, segmentation, threshold=0.5):
    """Get segmentation mask using MediaPipe."""
    results = segmentation.process(frame_rgb)
    mask = results.segmentation_mask
    return (mask > threshold).astype(np.float32)


def segment_frame_rembg(frame_rgb, session, threshold=0.5):
    """Get segmentation mask using rembg (U2-Net). Returns soft alpha mask."""
    pil_img = Image.fromarray(frame_rgb)
    # rembg returns RGBA image
    result = rembg_remove(pil_img, session=session, only_mask=True)
    # result is a PIL image in L mode (grayscale mask)
    mask_np = np.array(result).astype(np.float32) / 255.0
    # Apply threshold to cut out low-confidence areas (like background bleed)
    mask_np = (mask_np > threshold).astype(np.float32)
    return mask_np


def apply_background(frame, mask_3ch, bg_mode, bg_color, bg_image, blur_strength, h, w):
    """Apply the selected background mode to a frame using its mask."""
    if bg_mode == 'transparent':
        bg = np.zeros_like(frame)
        bg[:] = (0, 177, 64)  # Green screen (BGR)
        return (frame * mask_3ch + bg * (1 - mask_3ch)).astype(np.uint8)
    elif bg_mode == 'color':
        c = bg_color if bg_color else [0, 0, 0]
        bg = np.zeros_like(frame)
        bg[:] = (c[2], c[1], c[0])  # RGB to BGR
        return (frame * mask_3ch + bg * (1 - mask_3ch)).astype(np.uint8)
    elif bg_mode == 'image' and bg_image is not None:
        return (frame * mask_3ch + bg_image * (1 - mask_3ch)).astype(np.uint8)
    elif bg_mode == 'blur':
        bs = blur_strength * 2 + 1
        blurred = cv2.GaussianBlur(frame, (bs, bs), 0)
        return (frame * mask_3ch + blurred * (1 - mask_3ch)).astype(np.uint8)
    return frame


# ─── Video Processor ─────────────────────────────────────────────────────────

class VideoProcessor:
    """Processes video frames using MediaPipe or rembg."""

    def __init__(self, model_selection=1):
        self.model_selection = model_selection

    def process_video(self, input_path, output_path, job_id,
                      bg_mode='transparent', bg_color=None, bg_image_path=None,
                      blur_strength=21, threshold=0.5, edge_smooth=3,
                      mask_expand=0, feather=5, model=1):
        """
        Process a video and remove/replace its background.
        model: 0 = MediaPipe fast, 1 = MediaPipe quality, 2 = rembg Ultra
        """
        processing_jobs[job_id] = {
            'status': 'processing',
            'progress': 0,
            'message': 'Inicializando...'
        }

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            processing_jobs[job_id] = {
                'status': 'error', 'progress': 0,
                'message': 'No se pudo abrir el video.'
            }
            return

        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        # Prepare background image
        bg_image = None
        if bg_mode == 'image' and bg_image_path:
            bg_image = cv2.imread(bg_image_path)
            if bg_image is not None:
                bg_image = cv2.resize(bg_image, (width, height))

        # Output writer
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        output_base = os.path.splitext(output_path)[0]
        output_path = output_base + '.mp4'
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

        # Initialize segmentation model
        use_rembg = (model == 2 and REMBG_AVAILABLE)
        segmentation = None
        rembg_session = None

        if use_rembg:
            processing_jobs[job_id]['message'] = 'Cargando modelo U2-Net (Ultra)...'
            rembg_session = get_rembg_session()
        else:
            mp_selfie = mp.solutions.selfie_segmentation
            mp_model = min(model, 1)  # 0 or 1
            segmentation = mp_selfie.SelfieSegmentation(model_selection=mp_model)

        frame_count = 0
        prev_mask = None
        processing_jobs[job_id]['message'] = 'Procesando frames...'

        try:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                frame_count += 1

                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                # Segment
                if use_rembg:
                    raw_mask = segment_frame_rembg(rgb_frame, rembg_session, threshold)
                else:
                    raw_mask = segment_frame_mediapipe(rgb_frame, segmentation, threshold)

                # Refine mask
                refined_mask = refine_mask(raw_mask,
                                           edge_smooth=edge_smooth,
                                           mask_expand=mask_expand,
                                           feather=feather)

                # Temporal smoothing
                if prev_mask is not None:
                    refined_mask = 0.7 * refined_mask + 0.3 * prev_mask
                prev_mask = refined_mask.copy()

                mask_3ch = np.stack([refined_mask] * 3, axis=-1)
                output_frame = apply_background(frame, mask_3ch, bg_mode, bg_color,
                                                bg_image, blur_strength, height, width)
                out.write(output_frame)

                progress = int((frame_count / total_frames) * 100) if total_frames > 0 else 0
                processing_jobs[job_id]['progress'] = min(progress, 99)
                processing_jobs[job_id]['message'] = f'Procesando frame {frame_count}/{total_frames}'

        except Exception as e:
            processing_jobs[job_id] = {
                'status': 'error', 'progress': 0,
                'message': f'Error: {str(e)}'
            }
            return
        finally:
            cap.release()
            out.release()
            if segmentation:
                segmentation.close()

        # Re-encode for browser compatibility
        final_output = output_base + '_final.mp4'
        try:
            cap2 = cv2.VideoCapture(output_path)
            fourcc_h264 = cv2.VideoWriter_fourcc(*'avc1')
            out2 = cv2.VideoWriter(final_output, fourcc_h264, fps, (width, height))
            if out2.isOpened():
                while True:
                    ret, frm = cap2.read()
                    if not ret:
                        break
                    out2.write(frm)
                cap2.release()
                out2.release()
                os.remove(output_path)
                os.rename(final_output, output_path)
            else:
                cap2.release()
                out2.release()
                if os.path.exists(final_output):
                    os.remove(final_output)
        except Exception:
            if os.path.exists(final_output):
                try:
                    os.remove(final_output)
                except OSError:
                    pass

        processing_jobs[job_id] = {
            'status': 'completed',
            'progress': 100,
            'message': 'Procesamiento completado!',
            'output_file': os.path.basename(output_path)
        }


processor = VideoProcessor(model_selection=1)


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/capabilities')
def capabilities():
    """Return available capabilities."""
    hw_provider = "CPU"
    if REMBG_AVAILABLE:
        try:
            import onnxruntime as ort
            providers = ort.get_available_providers()
            if 'CUDAExecutionProvider' in providers:
                hw_provider = "GPU (NVIDIA CUDA)"
            elif 'CoreMLExecutionProvider' in providers:
                hw_provider = "GPU (Apple CoreML)"
            elif 'DmlExecutionProvider' in providers:
                hw_provider = "GPU (DirectML)"
        except:
            pass

    return jsonify({
        'rembg_available': REMBG_AVAILABLE,
        'hw_provider': hw_provider,
        'models': [
            {'id': 0, 'name': 'Rapido', 'desc': 'MediaPipe general'},
            {'id': 1, 'name': 'Calidad', 'desc': 'MediaPipe paisaje'},
            {'id': 2, 'name': 'Ultra', 'desc': f'U2-Net ({hw_provider})', 'available': REMBG_AVAILABLE}
        ]
    })


@app.route('/api/upload', methods=['POST'])
def upload_video():
    """Upload a video file for processing."""
    if 'video' not in request.files:
        return jsonify({'error': 'No se encontro el archivo de video'}), 400

    file = request.files['video']
    if file.filename == '':
        return jsonify({'error': 'No se selecciono ningun archivo'}), 400

    if not allowed_video(file.filename):
        return jsonify({'error': f'Formato no soportado. Use: {", ".join(ALLOWED_VIDEO_EXTENSIONS)}'}), 400

    file_id = str(uuid.uuid4())[:8]
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f'{file_id}.{ext}'
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)

    cap = cv2.VideoCapture(filepath)
    info = {
        'id': file_id,
        'filename': filename,
        'original_name': file.filename,
        'fps': cap.get(cv2.CAP_PROP_FPS),
        'width': int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        'height': int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        'frames': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        'duration': cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(cap.get(cv2.CAP_PROP_FPS), 1)
    }
    cap.release()

    return jsonify({'success': True, 'video': info})


@app.route('/api/upload-background', methods=['POST'])
def upload_background():
    """Upload a background image."""
    if 'image' not in request.files:
        return jsonify({'error': 'No se encontro la imagen'}), 400

    file = request.files['image']
    if not allowed_image(file.filename):
        return jsonify({'error': f'Formato no soportado. Use: {", ".join(ALLOWED_IMAGE_EXTENSIONS)}'}), 400

    file_id = str(uuid.uuid4())[:8]
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f'bg_{file_id}.{ext}'
    filepath = os.path.join(BACKGROUNDS_FOLDER, filename)
    file.save(filepath)

    return jsonify({'success': True, 'background': {'id': file_id, 'filename': filename}})


@app.route('/api/process', methods=['POST'])
def process_video():
    """Start video processing with background removal."""
    data = request.get_json()
    if not data or 'filename' not in data:
        return jsonify({'error': 'Falta el nombre del archivo'}), 400

    filename = data['filename']
    input_path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(input_path):
        return jsonify({'error': 'Archivo no encontrado'}), 404

    bg_mode = data.get('bg_mode', 'color')
    bg_color = data.get('bg_color', [0, 177, 64])
    bg_image_file = data.get('bg_image', None)
    blur_strength = int(data.get('blur_strength', 21))
    threshold = float(data.get('threshold', 0.5))
    edge_smooth = int(data.get('edge_smooth', 3))
    mask_expand = int(data.get('mask_expand', 0))
    feather = int(data.get('feather', 5))
    model = int(data.get('model', 1))

    bg_image_path = None
    if bg_mode == 'image' and bg_image_file:
        bg_image_path = os.path.join(BACKGROUNDS_FOLDER, bg_image_file)
        if not os.path.exists(bg_image_path):
            return jsonify({'error': 'Imagen de fondo no encontrada'}), 404

    job_id = str(uuid.uuid4())[:8]
    output_filename = f'output_{job_id}.mp4'
    output_path = os.path.join(OUTPUT_FOLDER, output_filename)

    thread = threading.Thread(
        target=processor.process_video,
        args=(input_path, output_path, job_id),
        kwargs={
            'bg_mode': bg_mode,
            'bg_color': bg_color,
            'bg_image_path': bg_image_path,
            'blur_strength': blur_strength,
            'threshold': threshold,
            'edge_smooth': edge_smooth,
            'mask_expand': mask_expand,
            'feather': feather,
            'model': model
        }
    )
    thread.daemon = True
    thread.start()

    return jsonify({'success': True, 'job_id': job_id})


@app.route('/api/progress/<job_id>')
def get_progress(job_id):
    """Get processing progress for a job."""
    if job_id in processing_jobs:
        return jsonify(processing_jobs[job_id])
    return jsonify({'status': 'unknown', 'progress': 0, 'message': 'Job no encontrado'}), 404


@app.route('/api/video/<path:filename>')
def serve_video(filename):
    """Serve a video file."""
    for folder in [UPLOAD_FOLDER, OUTPUT_FOLDER]:
        filepath = os.path.join(folder, filename)
        if os.path.exists(filepath):
            return send_file(filepath, mimetype='video/mp4')
    return jsonify({'error': 'Archivo no encontrado'}), 404


@app.route('/api/preview-frame', methods=['POST'])
def preview_frame():
    """Generate a preview of a single frame with background removed."""
    data = request.get_json()
    filename = data.get('filename')
    frame_pos = float(data.get('position', 0))

    if not filename:
        return jsonify({'error': 'Falta el nombre del archivo'}), 400

    input_path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(input_path):
        return jsonify({'error': 'Archivo no encontrado'}), 404

    # Read the target frame
    cap = cv2.VideoCapture(input_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    target_frame = max(0, min(int(frame_pos * (total_frames - 1)), total_frames - 1))

    target_msec = (target_frame / max(fps, 1)) * 1000
    cap.set(cv2.CAP_PROP_POS_MSEC, target_msec)
    ret, frame = cap.read()
    if not ret:
        cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
        ret, frame = cap.read()
    cap.release()

    if not ret:
        return jsonify({'error': 'No se pudo leer el frame'}), 500

    # Parameters
    bg_mode = data.get('bg_mode', 'color')
    bg_color = data.get('bg_color', [0, 177, 64])
    threshold = float(data.get('threshold', 0.5))
    edge_smooth = int(data.get('edge_smooth', 3))
    blur_strength = int(data.get('blur_strength', 21))
    mask_expand = int(data.get('mask_expand', 0))
    feather = int(data.get('feather', 5))
    model = int(data.get('model', 1))
    bg_image_name = data.get('bg_image', None)

    h, w = frame.shape[:2]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    # Segment based on model
    if model == 2 and REMBG_AVAILABLE:
        session = get_rembg_session()
        raw_mask = segment_frame_rembg(rgb, session, threshold)
    else:
        mp_selfie = mp.solutions.selfie_segmentation
        mp_model = min(model, 1)
        with mp_selfie.SelfieSegmentation(model_selection=mp_model) as seg:
            raw_mask = segment_frame_mediapipe(rgb, seg, threshold)

    # Refine
    refined_mask = refine_mask(raw_mask,
                               edge_smooth=edge_smooth,
                               mask_expand=mask_expand,
                               feather=feather)

    mask_3ch = np.stack([refined_mask] * 3, axis=-1)

    # Load background image if needed
    bg_img = None
    if bg_mode == 'image' and bg_image_name:
        bg_path = os.path.join(BACKGROUNDS_FOLDER, bg_image_name)
        bg_img = cv2.imread(bg_path)
        if bg_img is not None:
            bg_img = cv2.resize(bg_img, (w, h))

    output = apply_background(frame, mask_3ch, bg_mode, bg_color,
                              bg_img, blur_strength, h, w)

    # Encode to JPEG
    _, buffer = cv2.imencode('.jpg', output, [cv2.IMWRITE_JPEG_QUALITY, 90])
    img_base64 = base64.b64encode(buffer).decode('utf-8')

    return jsonify({'success': True, 'image': f'data:image/jpeg;base64,{img_base64}'})


@app.route('/api/download/<filename>')
def download_video(filename):
    """Download a processed video."""
    filepath = os.path.join(OUTPUT_FOLDER, filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'Archivo no encontrado'}), 404
    return send_file(filepath, as_attachment=True, download_name=f'video_sin_fondo_{filename}')


if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("  Video Background Remover")
    print("  Abre tu navegador en: http://localhost:5000")
    if REMBG_AVAILABLE:
        try:
            import onnxruntime as ort
            providers = ort.get_available_providers()
            if 'CUDAExecutionProvider' in providers:
                hw = "GPU (NVIDIA CUDA)"
            elif 'CoreMLExecutionProvider' in providers:
                hw = "GPU (Apple CoreML)"
            elif 'DmlExecutionProvider' in providers:
                hw = "GPU (DirectML)"
            else:
                hw = "CPU (Lento)"
        except Exception:
            hw = "Desconocido"
            
        print(f"  Modelo Ultra (U2-Net): Disponible [{hw}]")
    else:
        print("  Modelo Ultra (U2-Net): No disponible")
    print("=" * 60 + "\n")
    app.run(debug=True, host='0.0.0.0', port=5000)
