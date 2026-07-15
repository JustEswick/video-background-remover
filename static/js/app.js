/**
 * Video Background Remover — Frontend Application Logic
 * Handles upload, configuration, processing, and result display
 */

// ── State ────────────────────────────────────────────────────────
const state = {
    videoFile: null,
    videoInfo: null,
    bgMode: 'color',
    bgColor: [0, 177, 64], // Green screen default
    bgImageFilename: null,
    blurStrength: 21,
    threshold: 0.3,
    edgeSmooth: 3,
    maskExpand: 5,
    feather: 5,
    model: 1,
    jobId: null,
    outputFilename: null
};

// ── DOM Elements ─────────────────────────────────────────────────
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const elements = {
    // Sections
    uploadSection: $('#upload-section'),
    configSection: $('#config-section'),
    processingSection: $('#processing-section'),
    resultSection: $('#result-section'),

    // Upload
    dropZone: $('#drop-zone'),
    videoInput: $('#video-input'),
    videoInfo: $('#video-info'),

    // Config
    bgModeBtns: $$('.bg-mode-btn'),
    colorPresets: $$('.color-preset'),
    customColor: $('#custom-color'),
    colorOptions: $('#color-options'),
    imageOptions: $('#image-options'),
    blurOptions: $('#blur-options'),
    bgImageDrop: $('#bg-image-drop'),
    bgImageInput: $('#bg-image-input'),
    bgImagePreview: $('#bg-image-preview'),
    bgImageThumb: $('#bg-image-thumb'),
    btnRemoveBg: $('#btn-remove-bg'),

    // Sliders
    blurStrength: $('#blur-strength'),
    blurValue: $('#blur-value'),
    threshold: $('#threshold'),
    thresholdValue: $('#threshold-value'),
    edgeSmooth: $('#edge-smooth'),
    edgeValue: $('#edge-value'),
    maskExpand: $('#mask-expand'),
    maskExpandValue: $('#mask-expand-value'),
    feather: $('#feather'),
    featherValue: $('#feather-value'),

    // Advanced
    btnAdvanced: $('#btn-advanced'),
    advancedSettings: $('#advanced-settings'),
    modelBtns: $$('.model-btn'),

    // Preview
    previewTabs: $$('.preview-tab'),
    originalVideo: $('#original-video'),
    previewImageContainer: $('#preview-image-container'),
    previewImage: $('#preview-image'),
    previewLoading: $('#preview-loading'),
    framePosition: $('#frame-position'),

    // Actions
    btnPreview: $('#btn-preview'),
    btnProcess: $('#btn-process'),

    // Processing
    progressRing: $('#progress-ring'),
    progressNumber: $('#progress-number'),
    processingStatus: $('#processing-status'),
    processingBarFill: $('#processing-bar-fill'),

    // Result
    resultOriginal: $('#result-original'),
    resultProcessed: $('#result-processed'),
    btnDownload: $('#btn-download'),
    btnNewVideo: $('#btn-new-video'),
    btnReprocess: $('#btn-reprocess'),

    // Toast
    toast: $('#toast'),
    toastMessage: $('#toast-message')
};

// ── Section Navigation ───────────────────────────────────────────
function showSection(sectionId) {
    $$('.section').forEach(s => s.classList.add('hidden'));
    $(`#${sectionId}`).classList.remove('hidden');
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── Toast Notifications ──────────────────────────────────────────
function showToast(message, type = 'info', duration = 3000) {
    const toast = elements.toast;
    elements.toastMessage.textContent = message;
    toast.className = 'toast visible';
    if (type === 'error') toast.classList.add('error');
    if (type === 'success') toast.classList.add('success');

    setTimeout(() => {
        toast.classList.remove('visible');
        toast.classList.add('hidden');
    }, duration);
}

// ── Upload Handling ──────────────────────────────────────────────
function initUpload() {
    const dropZone = elements.dropZone;

    // Click to upload
    dropZone.addEventListener('click', () => elements.videoInput.click());
    elements.videoInput.addEventListener('change', (e) => {
        if (e.target.files[0]) handleVideoFile(e.target.files[0]);
    });

    // Drag and drop
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('video/')) {
            handleVideoFile(file);
        } else {
            showToast('Por favor, selecciona un archivo de video válido', 'error');
        }
    });
}

// Active upload XHR (for cancellation)
let activeUploadXHR = null;

async function handleVideoFile(file) {
    const overlay = document.getElementById('upload-progress-overlay');
    const progressCircle = document.getElementById('upload-progress-circle');
    const progressPercent = document.getElementById('upload-progress-percent');
    const progressTitle = document.getElementById('upload-progress-title');
    const progressFilename = document.getElementById('upload-progress-filename');
    const progressBarFill = document.getElementById('upload-progress-bar-fill');
    const progressSize = document.getElementById('upload-progress-size');
    const cancelBtn = document.getElementById('upload-cancel-btn');

    // Show progress overlay
    overlay.classList.remove('hidden');
    progressFilename.textContent = file.name;
    progressTitle.textContent = 'Subiendo video...';
    progressPercent.textContent = '0%';
    progressBarFill.style.width = '0%';
    progressSize.textContent = `0 MB / ${formatFileSize(file.size)}`;

    const circumference = 2 * Math.PI * 20; // radius = 20
    progressCircle.style.strokeDashoffset = circumference;

    const formData = new FormData();
    formData.append('video', file);

    const xhr = new XMLHttpRequest();
    activeUploadXHR = xhr;

    // Cancel button handler
    const handleCancel = () => {
        xhr.abort();
        overlay.classList.add('hidden');
        showToast('Subida cancelada', 'info');
    };
    cancelBtn.addEventListener('click', handleCancel, { once: true });

    xhr.upload.addEventListener('progress', (e) => {
        if (e.lengthComputable) {
            const percent = Math.round((e.loaded / e.total) * 100);
            const offset = circumference - (percent / 100) * circumference;

            progressCircle.style.strokeDashoffset = offset;
            progressPercent.textContent = `${percent}%`;
            progressBarFill.style.width = `${percent}%`;
            progressSize.textContent = `${formatFileSize(e.loaded)} / ${formatFileSize(e.total)}`;

            if (percent === 100) {
                progressTitle.textContent = 'Procesando archivo...';
            }
        }
    });

    xhr.addEventListener('load', () => {
        activeUploadXHR = null;
        overlay.classList.add('hidden');

        if (xhr.status === 200) {
            try {
                const data = JSON.parse(xhr.responseText);
                if (data.success) {
                    state.videoInfo = data.video;

                    $('#info-name').textContent = data.video.original_name;
                    $('#info-resolution').textContent = `${data.video.width}×${data.video.height}`;
                    $('#info-duration').textContent = formatDuration(data.video.duration);
                    $('#info-fps').textContent = Math.round(data.video.fps);

                    elements.videoInfo.classList.remove('hidden');
                    elements.originalVideo.src = `/api/video/${data.video.filename}`;

                    showToast('¡Video subido correctamente!', 'success');

                    setTimeout(() => {
                        showSection('config-section');
                    }, 800);
                } else {
                    showToast(data.error || 'Error al subir el video', 'error');
                }
            } catch (e) {
                showToast('Error al procesar la respuesta del servidor', 'error');
            }
        } else {
            showToast('Error del servidor al subir el video', 'error');
        }
    });

    xhr.addEventListener('error', () => {
        activeUploadXHR = null;
        overlay.classList.add('hidden');
        showToast('Error de conexión al servidor', 'error');
    });

    xhr.addEventListener('abort', () => {
        activeUploadXHR = null;
    });

    xhr.open('POST', '/api/upload');
    xhr.send(formData);
}

function formatFileSize(bytes) {
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function formatDuration(seconds) {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m}:${s.toString().padStart(2, '0')}`;
}

// ── Config Handling ──────────────────────────────────────────────
function initConfig() {
    // Background mode selection
    elements.bgModeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            elements.bgModeBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.bgMode = btn.dataset.mode;
            updateModeOptions();
        });
    });

    // Color presets
    elements.colorPresets.forEach(preset => {
        preset.addEventListener('click', () => {
            elements.colorPresets.forEach(p => p.classList.remove('active'));
            preset.classList.add('active');
            const hex = preset.dataset.color;
            state.bgColor = hexToRgb(hex);
            elements.customColor.value = hex;
        });
    });

    // Custom color
    elements.customColor.addEventListener('input', (e) => {
        elements.colorPresets.forEach(p => p.classList.remove('active'));
        state.bgColor = hexToRgb(e.target.value);
    });

    // Background image upload
    elements.bgImageDrop.addEventListener('click', () => elements.bgImageInput.click());
    elements.bgImageInput.addEventListener('change', (e) => {
        if (e.target.files[0]) handleBgImage(e.target.files[0]);
    });

    elements.bgImageDrop.addEventListener('dragover', (e) => e.preventDefault());
    elements.bgImageDrop.addEventListener('drop', (e) => {
        e.preventDefault();
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('image/')) {
            handleBgImage(file);
        }
    });

    elements.btnRemoveBg.addEventListener('click', () => {
        state.bgImageFilename = null;
        elements.bgImagePreview.classList.add('hidden');
        elements.bgImageDrop.style.display = '';
    });

    // Sliders
    elements.blurStrength.addEventListener('input', (e) => {
        state.blurStrength = parseInt(e.target.value);
        elements.blurValue.textContent = e.target.value;
    });

    elements.threshold.addEventListener('input', (e) => {
        state.threshold = parseFloat(e.target.value);
        elements.thresholdValue.textContent = parseFloat(e.target.value).toFixed(2);
    });

    elements.edgeSmooth.addEventListener('input', (e) => {
        state.edgeSmooth = parseInt(e.target.value);
        elements.edgeValue.textContent = e.target.value;
    });

    elements.maskExpand.addEventListener('input', (e) => {
        state.maskExpand = parseInt(e.target.value);
        elements.maskExpandValue.textContent = e.target.value;
    });

    elements.feather.addEventListener('input', (e) => {
        state.feather = parseInt(e.target.value);
        elements.featherValue.textContent = e.target.value;
    });

    // Advanced toggle
    elements.btnAdvanced.addEventListener('click', () => {
        elements.advancedSettings.classList.toggle('hidden');
        elements.btnAdvanced.classList.toggle('expanded');
    });

    // Model selection
    elements.modelBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            if (btn.disabled) return;
            elements.modelBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.model = parseInt(btn.dataset.model);
        });
    });

    // Preview tabs
    elements.previewTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            elements.previewTabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');

            if (tab.dataset.tab === 'original') {
                elements.originalVideo.style.display = '';
                elements.previewImageContainer.classList.add('hidden');
            } else {
                elements.originalVideo.style.display = 'none';
                elements.previewImageContainer.classList.remove('hidden');
            }
        });
    });

    // Preview button
    elements.btnPreview.addEventListener('click', generatePreview);

    // Auto-preview on frame position change (debounced)
    let previewDebounceTimer = null;
    elements.framePosition.addEventListener('input', () => {
        // Also sync the original video position
        if (elements.originalVideo.duration) {
            const pos = parseInt(elements.framePosition.value) / 100;
            elements.originalVideo.currentTime = pos * elements.originalVideo.duration;
        }

        // Auto-generate preview if on preview tab
        const previewTab = $('#tab-preview');
        if (previewTab.classList.contains('active')) {
            clearTimeout(previewDebounceTimer);
            previewDebounceTimer = setTimeout(() => {
                generatePreview();
            }, 400);
        }
    });

    // Process button
    elements.btnProcess.addEventListener('click', startProcessing);
}

function updateModeOptions() {
    elements.colorOptions.classList.toggle('hidden', state.bgMode !== 'color');
    elements.imageOptions.classList.toggle('hidden', state.bgMode !== 'image');
    elements.blurOptions.classList.toggle('hidden', state.bgMode !== 'blur');

    // Remove hidden from the config-group parent, not just the div
    if (state.bgMode === 'color') {
        elements.colorOptions.style.display = '';
    }
}

async function handleBgImage(file) {
    const formData = new FormData();
    formData.append('image', file);

    try {
        const response = await fetch('/api/upload-background', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();
        if (data.success) {
            state.bgImageFilename = data.background.filename;

            // Show preview
            const reader = new FileReader();
            reader.onload = (e) => {
                elements.bgImageThumb.src = e.target.result;
                elements.bgImagePreview.classList.remove('hidden');
                elements.bgImageDrop.style.display = 'none';
            };
            reader.readAsDataURL(file);

            showToast('Imagen de fondo cargada', 'success');
        }
    } catch (error) {
        showToast('Error al subir la imagen', 'error');
    }
}

function hexToRgb(hex) {
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);
    return [r, g, b];
}

// ── Preview Generation ───────────────────────────────────────────
async function generatePreview() {
    if (!state.videoInfo) return;

    // Switch to preview tab
    elements.previewTabs.forEach(t => t.classList.remove('active'));
    $('#tab-preview').classList.add('active');
    elements.originalVideo.style.display = 'none';
    elements.previewImageContainer.classList.remove('hidden');
    elements.previewLoading.classList.remove('hidden');

    const position = parseInt(elements.framePosition.value) / 100;

    try {
        const response = await fetch('/api/preview-frame', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                filename: state.videoInfo.filename,
                position: position,
                bg_mode: state.bgMode,
                bg_color: state.bgColor,
                bg_image: state.bgImageFilename,
                threshold: state.threshold,
                edge_smooth: state.edgeSmooth,
                blur_strength: state.blurStrength,
                mask_expand: state.maskExpand,
                feather: state.feather,
                model: state.model
            })
        });

        const data = await response.json();
        if (data.success) {
            elements.previewImage.src = data.image;
            elements.previewLoading.classList.add('hidden');
        } else {
            showToast(data.error || 'Error generando vista previa', 'error');
            elements.previewLoading.classList.add('hidden');
        }
    } catch (error) {
        showToast('Error de conexión', 'error');
        elements.previewLoading.classList.add('hidden');
    }
}

// ── Video Processing ─────────────────────────────────────────────
async function startProcessing() {
    if (!state.videoInfo) return;

    if (state.bgMode === 'image' && !state.bgImageFilename) {
        showToast('Por favor, sube una imagen de fondo primero', 'error');
        return;
    }

    showSection('processing-section');

    try {
        const response = await fetch('/api/process', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                filename: state.videoInfo.filename,
                bg_mode: state.bgMode,
                bg_color: state.bgColor,
                bg_image: state.bgImageFilename,
                blur_strength: state.blurStrength,
                threshold: state.threshold,
                edge_smooth: state.edgeSmooth,
                mask_expand: state.maskExpand,
                feather: state.feather,
                model: state.model
            })
        });

        const data = await response.json();
        if (data.success) {
            state.jobId = data.job_id;
            pollProgress();
        } else {
            showToast(data.error || 'Error al iniciar el procesamiento', 'error');
        }
    } catch (error) {
        showToast('Error de conexión al servidor', 'error');
    }
}

function pollProgress() {
    if (!state.jobId) return;

    const interval = setInterval(async () => {
        try {
            const response = await fetch(`/api/progress/${state.jobId}`);
            const data = await response.json();

            // Update progress ring
            const circumference = 2 * Math.PI * 90; // radius = 90
            const offset = circumference - (data.progress / 100) * circumference;
            elements.progressRing.style.strokeDashoffset = offset;

            // Update text
            elements.progressNumber.textContent = data.progress;
            elements.processingStatus.textContent = data.message;
            elements.processingBarFill.style.width = `${data.progress}%`;

            if (data.status === 'completed') {
                clearInterval(interval);
                state.outputFilename = data.output_file;
                showToast('¡Video procesado exitosamente!', 'success');
                setTimeout(() => showResult(), 500);
            } else if (data.status === 'error') {
                clearInterval(interval);
                showToast(data.message || 'Error durante el procesamiento', 'error');
                showSection('config-section');
            }
        } catch (error) {
            // Continue polling, might be temporary network issue
        }
    }, 500);
}

function showResult() {
    showSection('result-section');

    // Set video sources
    elements.resultOriginal.src = `/api/video/${state.videoInfo.filename}`;
    elements.resultProcessed.src = `/api/video/${state.outputFilename}`;

    // Sync playback
    elements.resultOriginal.addEventListener('play', () => {
        elements.resultProcessed.currentTime = elements.resultOriginal.currentTime;
        elements.resultProcessed.play();
    });

    elements.resultOriginal.addEventListener('pause', () => {
        elements.resultProcessed.pause();
    });

    elements.resultProcessed.addEventListener('play', () => {
        elements.resultOriginal.currentTime = elements.resultProcessed.currentTime;
        elements.resultOriginal.play();
    });

    elements.resultProcessed.addEventListener('pause', () => {
        elements.resultOriginal.pause();
    });
}

// ── Result Actions ───────────────────────────────────────────────
function initResultActions() {
    elements.btnDownload.addEventListener('click', () => {
        if (state.outputFilename) {
            window.location.href = `/api/download/${state.outputFilename}`;
        }
    });

    elements.btnNewVideo.addEventListener('click', () => {
        // Reset state
        state.videoInfo = null;
        state.jobId = null;
        state.outputFilename = null;
        state.bgImageFilename = null;
        elements.videoInfo.classList.add('hidden');
        elements.bgImagePreview.classList.add('hidden');
        elements.bgImageDrop.style.display = '';
        elements.videoInput.value = '';

        // Reset progress
        elements.progressNumber.textContent = '0';
        elements.processingBarFill.style.width = '0%';
        const circumference = 2 * Math.PI * 90;
        elements.progressRing.style.strokeDashoffset = circumference;

        showSection('upload-section');
    });

    elements.btnReprocess.addEventListener('click', () => {
        // Reset progress
        elements.progressNumber.textContent = '0';
        elements.processingBarFill.style.width = '0%';
        const circumference = 2 * Math.PI * 90;
        elements.progressRing.style.strokeDashoffset = circumference;

        showSection('config-section');
    });
}

// ── Initialization & Capabilities ────────────────────────────────
async function checkCapabilities() {
    try {
        const response = await fetch('/api/capabilities');
        const data = await response.json();
        
        const ultraBtn = $('#model-ultra');
        if (ultraBtn && data.models && data.models[2]) {
            if (!data.rembg_available) {
                ultraBtn.disabled = true;
                ultraBtn.title = 'Requiere instalar el paquete rembg en el servidor';
                ultraBtn.querySelector('.model-desc').textContent = 'No instalado';
            } else {
                ultraBtn.querySelector('.model-desc').textContent = data.models[2].desc;
            }
        }
    } catch (e) {
        console.error('Error fetching capabilities', e);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    checkCapabilities();
    initUpload();
    initConfig();
    initResultActions();
});
