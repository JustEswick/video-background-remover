# 🎬 Video Background Remover (Versión Beta)

Una potente aplicación web local para eliminar o reemplazar fondos de video utilizando inteligencia artificial avanzada de visión por computadora.

![Badge Version](https://img.shields.io/badge/Versión-Beta-blue)
![Python Version](https://img.shields.io/badge/Python-3.8+-green)
![Framework](https://img.shields.io/badge/Framework-Flask-black)

## ✨ Características Principales

*   **Modelos de Inteligencia Artificial intercambiables:**
    *   🚀 **Rápido**: Ideal para PC sin GPU, utilizando MediaPipe (General).
    *   🎨 **Calidad**: Mejores bordes utilizando MediaPipe (Landscape).
    *   🔥 **Ultra**: Extracción perfecta mediante **U2-Net** (rembg), con soporte para aceleración **GPU de NVIDIA (CUDA)**.
*   **Múltiples Modos de Fondo:**
    *   🟩 Pantalla Verde / Transparente.
    *   🌈 Colores Sólidos Personalizados.
    *   🖼️ Imágenes Personalizadas (Sube tu propio fondo).
    *   🌫️ Desenfoque (Blur) Estilo Retrato.
*   **Controles de Refinamiento Avanzado:**
    *   Ajuste de Umbral de Segmentación.
    *   Suavizado Morfológico.
    *   Expansión/Contracción de Máscara (Solo modelo Ultra).
    *   Difuminado de Bordes / Feathering (Solo modelo Ultra).
*   **Privacidad Total (Procesamiento Local):** Todo el procesado se realiza en tu propia computadora, sin subir tus videos a la nube. Soporta videos pesados (hasta 2GB).

---

## 🚀 Requisitos de Instalación

1.  Asegúrate de tener Python instalado en tu sistema.
2.  Clona el repositorio:
    ```bash
    git clone https://github.com/JustEswick/video-background-remover.git
    cd video-background-remover
    ```
3.  Instala las dependencias necesarias:
    ```bash
    pip install -r requirements.txt
    ```
4.  (Opcional pero Recomendado) **Para Aceleración por Tarjeta Gráfica (GPU)**:
    Si tienes una tarjeta NVIDIA, instala soporte para hardware para hacer el modelo Ultra masivamente más rápido:
    ```bash
    pip uninstall -y onnxruntime
    pip install onnxruntime-gpu rembg[gpu]
    ```
    *Nota: Requiere tener instalado CUDA Toolkit y cuDNN.*

---

## 💻 Uso

Inicia el servidor backend ejecutando el archivo principal:

```bash
python app.py
```

Una vez que la terminal indique que está corriendo, abre tu navegador web y visita: `http://localhost:5000`

### 🛠️ ¿Cómo funciona?

1.  **Sube tu Video:** Arrastra o selecciona tu archivo (MP4, AVI, etc).
2.  **Configura el Fondo:** Selecciona Color, Imagen o Desenfoque.
3.  **Ajustes Avanzados:** Mueve el deslizador para ver cómo la Inteligencia Artificial hace la magia en tiempo real (Vista Previa).
4.  **Procesar:** Haz clic en "Procesar Video". Cuando termine, podrás descargarlo modificado.

---

## 🔒 Privacidad y Seguridad

Este proyecto incluye un archivo `.gitignore` configurado para asegurar que tus archivos personales como `/uploads`, `/outputs` y `/backgrounds` **no se suban al repositorio de Github**, manteniendo todos tus videos estrictamente en tu ordenador local.
