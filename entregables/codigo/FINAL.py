"""
Plaza de Armas: Inicio y avance con el sensor de DISTANCIA (30 cm) + YOLO + Audio de Aleteo
            + Servidor Flask (iPad "Dibuja una paloma") + Overlay con alpha blending
            + TRACKING CUADRO POR CUADRO con cache

  NOVEDADES respecto a main14:
    * Los dos estados (ALETEANDO y CAMINANDO) se dibujan con el MISMO marco celeste.
    * Cada marco lleva el texto "Paloma 1", "Paloma 2", "Paloma 3"... (numeracion por cuadro).
    * Se cuenta cuantas palomas hay en cada video (maximo simultaneo, promedio y distintas):
      se imprime en consola al iniciar y se muestra en pantalla durante la reproduccion.

  PANTALLA LIMPIA + CONTEO POR VIDEO:
    * Solo se ve "CONTEO TOTAL DE PALOMAS: N" con una barra que se llena hasta el total de ESE video
      (ej. 10 palomas en el video 1 -> cuenta hasta 10; al pasar al video 2 se reinicia y cuenta hasta 7...).
      El numero sale de los recuadros: es el "Paloma N" mas alto que aparece en ese video.
    * El sensor de pulso ya no se usa: el MISMO sensor de distancia (<= 30 cm) inicia el video desde la pantalla negra
      (la tecla P tambien sirve como respaldo).

  SERVIDOR FLASK + OVERLAY (iPad "Dibuja una paloma"):
    1. Servidor Flask en segundo plano: puerto 5000, host 0.0.0.0.
    2. Ruta "/"       -> interfaz web para iPad ("Dibuja una paloma" / "Enviar paloma").
       Lapiz, Goma real (destination-out), Borrar todo, lienzo x2 (Retina / Apple Pencil)
       y trazos suavizados con quadraticCurveTo.
    3. Ruta "/upload" (POST) -> recibe el PNG con transparencia (RGBA), lo decodifica y lo
       superpone en tiempo real sobre los fotogramas del video actual con alpha blending.
    4. Los dibujos se mantienen entre videos y durante los crossfades (se aplican despues
       del crossfade y antes del fundido a/desde negro).
    5. Cada paloma recibida llega con TAMANO y POSICION ALEATORIOS y VIBRA mientras esta en pantalla.
    6. A los 15 s (DURACION_DIBUJO_SEC) la paloma se desvanece y desaparece sola.

  TRACKING CUADRO POR CUADRO (un solo archivo):
    * Cada video se ANALIZA COMPLETO, FOTOGRAMA POR FOTOGRAMA, antes de reproducirse, y el resultado se
      guarda en un cache junto al video ('paloma1.mp4.tracking.pkl'). La primera vez tarda unos minutos;
      despues carga al instante. Cada fotograma usa SUS PROPIOS datos -> recuadro y estado coinciden
      exactamente, sin retraso.
    * Deteccion a mayor resolucion, silueta de la paloma (color vs. pasto), huecos de deteccion
      interpolados, cajas suavizadas sin retraso y movimiento de camara compensado (flujo optico).

  PASTO OSCURO (cuadro por cuadro):
    * En CADA fotograma se segmenta el pasto (verde/amarillo-verdoso en HSV, limpiado con morfologia,
      sin manchas pequenas y suavizado en el tiempo) y SOLO esa zona se oscurece (FACTOR_PASTO).
      Las palomas, el piso, el cielo y todo lo demas quedan igual. Los dibujos del iPad no se tocan.
    * Teclas: G = activar/desactivar el pasto oscuro | H = ver la mascara del pasto (en rojo) para calibrar.

  AUDIO Y ESTADOS:
    * IMPRESORA (recompensa): cada paloma que se envia desde el iPad se proyecta Y se imprime AUTOMATICAMENTE en la
      mini impresora termica USB (ESC/POS) para que la persona se la lleve. Se configura en el bloque IMPRESORA_*.
    * SONIDO: musica de fondo en bucle ('audio_aleteo.mp3', volumen bajo) mientras el video esta activo; se apaga con fundido
      al volver a negro. Ya no depende del estado de las palomas.
    * SOLO 2 ESTADOS por paloma: ALETEANDO o CAMINANDO.
    * Cada ave recibe un PUNTAJE DE ALETEO (alas: cambio de silueta + energia interna + oscilacion de
      tamano; o velocidad alta sostenida). Se marcan como ALETEANDO los cuadros de mayor puntaje de CADA
      VIDEO (umbrales absolutos; sensibilidad ajustable en vivo con + / -).

  * Flujo:
        1. Inicia en pantalla NEGRA esperando al SENSOR DE DISTANCIA (o la tecla 'P').
        2. Al acercar la mano (<= 30 cm) -> encendido tipo VHS antiguo (estatica y distorsion) hasta que aparece 'paloma1.mp4'.
        3. Sensor de distancia (<= 30 cm o tecla ESPACIO/'T') avanza suavemente (crossfade)
           entre los 5 videos.
        4. Al activar distancia en el 5to video (o tecla 'N') -> Fade-out suave a NEGRO
           y vuelve a esperar al sensor (hay que alejar la mano a >= 40 cm para rearmarlo).
  * Teclas: P = iniciar | ESPACIO/T = simula el sensor (inicia / avanza) | N = volver a negro
            I = imprimir paloma de prueba | C = borrar dibujos del iPad | D = debug (V/F/E/A/S por ave) | G = pasto oscuro | H = ver mascara | M = silenciar | Q/ESC = salir
            + / - = mas / menos cuadros marcados como aleteo (en vivo) | A = test de audio

  Dependencias: pip install flask opencv-python numpy ultralytics pyserial pygame-ce pillow
               (impresora SC03h por Bluetooth: pip install bleak | modo 'windows': pywin32 | modo 'usb': pyusb)
"""
import os
import re
import sys
import time
import pickle
import random
import textwrap
import socket
import base64
import logging
import asyncio
import queue
import threading
from datetime import datetime
from collections import deque, defaultdict

import cv2
import numpy as np

try:
    import serial
except ImportError:
    serial = None

try:
    from flask import Flask, request, jsonify, Response
except ImportError:
    Flask = None

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None

# ==============================================================================
# CONFIGURACIÓN
# ==============================================================================
BASE = os.path.dirname(os.path.abspath(sys.argv[0]))


def ruta(nombre):
    return os.path.join(BASE, nombre)


# --- Videos y sensores --------------------------------------------------------
LISTA_VIDEOS = ['paloma1.mp4', 'paloma2.mp4', 'paloma3.mp4', 'paloma4.mp4', 'paloma5.mp4']
PUERTO_ESP32 = 'COM3'          # ESP32 por cable USB ('' = no usar cable; solo Wi-Fi)
WIFI_SENSOR_ACTIVO = True      # True: el ESP32 tambien puede enviar la distancia por Wi-Fi (sin cable al computador)
WIFI_TIMEOUT_SEC = 3.0         # si el ESP32 por Wi-Fi no envia nada en este tiempo, se considera 'sin senal' (distancia lejana)
BAUDIOS = 115200

DEBUG_SERIAL = True            # True = imprime TODAS las lineas recibidas (poner False al terminar de probar)

DISTANCIA_CAMBIO_CM = 30.0     # Umbral de distancia (30 cm) para cambiar de video
HISTERESIS_CM = 10.0           # Requiere alejarse a >= 40 cm para volver a armar el disparo
DISTANCIA_SIN_ECO_CM = 400.0   # Valor que se usa cuando el sensor no recibe eco (lectura 0)

DURACION_FADE_NEGRO_SEC = 2.0  # Duración del fundido hacia negro (al terminar el ciclo)
DURACION_VHS_SEC = 1.6         # Duración del encendido tipo VHS (estática + distorsión) al presionar P
CONTEO_MODO = 'numero'         # 'numero' = el numero mas alto que aparece en los recuadros ("Paloma N") | 'distintas' | 'maximo'
FUENTE_TEXTO = cv2.FONT_HERSHEY_COMPLEX   # solo se usa si no hay ninguna tipografia serif instalada
FUENTE_ARCHIVO = ''            # Opcional: tu propia tipografia serif (.ttf), ej. 'times.ttf' junto al script
FUENTE_NEGRITA = True          # True = Times New Roman en negrita (se lee mejor sobre el video) | False = normal
DURACION_TRANSICION_SEC = 1.6  # Duración del crossfade fluido entre videos

# --- Impresora termica USB: la paloma dibujada se imprime como RECOMPENSA ---------------------------
IMPRESORA_ACTIVA = True        # True: TODA paloma que se envia desde el iPad se imprime automaticamente (False = nunca imprime)
IMPRESORA_MODO = 'ble'         # Como se conecta la mini impresora:
                               #   'ble'     = Bluetooth de bajo consumo, protocolo iPrint -> SC03h ("gatito")  -> pip install bleak
                               #   'windows' = instalada en Windows (USB con su driver)  -> pip install pywin32   (lo mas facil)
                               #   'serial'  = aparece como un puerto COM (USB-serie)    -> usa pyserial (ya instalado)
                               #   'usb'     = USB directo (necesita driver libusb)      -> pip install pyusb
                               #   'prueba'  = sin impresora: solo guarda la imagen en la carpeta 'impresiones'
IMPRESORA_NOMBRE = ''          # modo 'windows': nombre EXACTO de la impresora en Windows ('' = la predeterminada)
IMPRESORA_BLE_PREFIJO = 'SC03h'   # modo 'ble': la impresora se busca por el inicio de su nombre Bluetooth (en tu caso 'SC03h-CC98')
IMPRESORA_BLE_DIRECCION = ''   # modo 'ble': (opcional) direccion MAC si hay varias impresoras SC03h cerca
IMPRESORA_COM = 'COM5'         # modo 'serial': puerto COM SALIENTE de la impresora (Bluetooth: ver 'Mas configuracion de Bluetooth > Puertos COM')
IMPRESORA_BAUDIOS = 9600       # modo 'serial': velocidad (por Bluetooth no importa; por cable casi siempre 9600, o 19200 / 115200)
IMPRESORA_BLOQUE = 128         # modo 'serial': bytes por envio (si sale basura o se corta, bajalo a 64 o 32)
IMPRESORA_PAUSA_BLOQUE = 0.03  # modo 'serial': segundos entre envios (si sale basura o se corta, subelo a 0.06)
IMPRESORA_USB_IDS = (0x0000, 0x0000)   # modo 'usb': (vendor id, product id) de la impresora, ej. (0x0483, 0x5743)
IMPRESORA_ANCHO_PX = 384       # ancho del papel en puntos: 58 mm = 384 | 80 mm = 576  (modo 'ble' siempre usa 384)
IMPRESORA_PLANTILLA = 'boleta' # 'boleta' = plantilla fija con aspecto de boleta (medidas de abajo) | 'clasica' = formato anterior (ancho del papel)
IMPRESORA_BOLETA_ANCHO_CM = 3.0   # plantilla 'boleta': ancho de lo impreso (queda centrado en el papel)
IMPRESORA_BOLETA_LARGO_CM = 5.7   # plantilla 'boleta': largo de lo impreso
IMPRESORA_DPI = 203            # puntos por pulgada de la impresora (casi todas las de 58 mm: 203). Define cuantos px son 3 x 5,7 cm
IMPRESORA_BOLETA_TITULO = 'Dibuja tu paloma'   # plantilla 'boleta': titulo de arriba (una sola linea; usa \n para separar en varias)
IMPRESORA_BOLETA_TITULO_ESCALA = 0.5    # tamano del titulo: 0.5 = trazo de 2 puntos, nitido (0.75 = mas grande | 0.25 = muy pequeno)
IMPRESORA_BOLETA_FRASE_ESCALA = 0.28    # tamano de la frase de abajo: 0.28 = pequena, cabe en UNA linea (hasta ~40 letras) | 0.5 = igual que el titulo
IMPRESORA_FRASES = [           # frases de abajo: en cada impresion sale UNA al azar (nunca la misma dos veces seguidas)
    'Ellas ya estaban aquí.',
    '¿Quién observa a quién?',
    'Lo cotidiano también merece ser mirado.',
    'Tu paloma ahora vive en la pantalla.',
    'Hoy fuiste parte de la bandada.',
    'Una paloma real, una paloma tuya, un mismo espacio.',
]                              # agrega o quita lineas a gusto; lista vacia = sin frase
IMPRESORA_BOLETA_FECHA_ESCALA = 0.3125  # tamano de la fecha y hora (arriba a la derecha): 0.3125 = legible y pequena | 0.25 = aun mas pequena
IMPRESORA_TITULO = 'Mi paloma'             # (plantilla 'clasica') texto sobre el dibujo ('' = sin texto)
IMPRESORA_PIE = 'Plaza de Armas'           # texto bajo el dibujo; se agrega la fecha y hora ('' = sin texto)
IMPRESORA_ESPERA_SEC = 6.0     # tiempo minimo entre una impresion y la siguiente (la impresora y el papel necesitan respirar)
IMPRESORA_COLA_MAX = 4         # maximo de impresiones esperando; si hay mas, se pide intentar en unos segundos
IMPRESORA_TRAZO_MIN = 90       # 0-255: que tan fino puede ser un trazo para aparecer (mas bajo = trazos mas gruesos)
IMPRESORA_CORTAR = False       # True solo si tu impresora tiene cortador de papel
IMPRESORA_GUARDAR_COPIA = True # guarda una copia de cada impresion en la carpeta 'impresiones' (util para probar)

# --- Servidor Flask / dibujos del iPad ----------------------------------------
FLASK_HOST = '0.0.0.0'
FLASK_PUERTO = 5000
MAX_DIBUJOS = 12               # Tope de palomas simultaneas (si hay mas, se descarta la mas antigua)
DURACION_DIBUJO_SEC = 15.0     # Cada paloma dibujada se desvanece y desaparece a los 15 s de llegar
FADE_DIBUJO_IN_SEC = 0.5       # Aparicion suave
FADE_DIBUJO_OUT_SEC = 2.0      # Desvanecimiento suave antes de desaparecer
TAMANO_MIN_FRAC = 0.12         # Tamano aleatorio: lado mayor entre 12% ...
TAMANO_MAX_FRAC = 0.50         # ... y 50% del alto del video
VIBRACION_PX = 3.0             # Amplitud de la vibracion (pixeles)
VIBRACION_HZ = 14.0            # Frecuencia base de la vibracion (cada paloma varia +-25%)
ANCHO_VIDEO, ALTO_VIDEO = 1280, 720

# --- Pasto oscuro (se calcula en cada fotograma de cada video) ------------------
OSCURECER_PASTO = True         # True = oscurece el pasto (tecla G para activar/desactivar en vivo)
FACTOR_PASTO = 0.35            # brillo que conserva el pasto: 1.0 = igual | 0.35 = bastante oscuro | 0.0 = negro
PASTO_H_MIN = 20               # tono (HSV de OpenCV, 0-179): 20-35 = pasto seco/amarillento, 35-85 = verde
PASTO_H_MAX = 95
PASTO_S_MIN = 35               # saturacion minima (0-255). Sube si se oscurece el piso/cemento
PASTO_V_MIN = 25               # brillo minimo (0-255). Sube si se oscurecen sombras muy negras
PASTO_ARRIBA_IGNORAR = 0.0     # fraccion SUPERIOR del cuadro que se ignora (ej. 0.30 para no tocar arboles/cielo)
PASTO_AREA_MIN_FRAC = 0.002    # manchas verdes menores a este % del cuadro se descartan (ruido)
PASTO_SUAVIZADO_BORDE = 3.0    # desenfoque del borde de la mascara (px a 640x360): bordes sin cortes duros
PASTO_MEZCLA_ANTERIOR = 0.35   # 0 = sin suavizado temporal | 0.35 = evita parpadeo entre cuadros

# --- Audio: SONIDO DE FONDO ------------------------------------------------------
# Suena SIEMPRE en bucle, desde que abres el programa. Sin nadie cerca suena BAJO; cuando el sensor detecta a
# alguien (<= 30 cm) el volumen SUBE con fundido y se queda alto (sin reaccionar a caminando/aleteando) hasta
# que el video termina; entonces vuelve a bajar. Archivo: junto al script ('.mp3', '.wav', '.ogg'; mayusculas da igual).
ARCHIVO_MUSICA = 'sonido_palomas.mp3'
VOLUMEN_BAJO = 0.18            # 0.0 a 1.0: volumen cuando NO hay nadie cerca (sonido tenue de ambiente)
VOLUMEN_ALTO = 0.65            # 0.0 a 1.0: volumen cuando alguien se acerca (<= 30 cm) y durante el video
MUSICA_SIGUE_LA_MANO = False   # False = tras detectar, se queda alto hasta el fin del video | True = baja si te alejas (>= 40 cm) y sube al acercarte
FADE_IN_MUSICA_MS = 1200       # tiempo que tarda en SUBIR de bajo a alto
FADE_OUT_MUSICA_MS = 1800      # tiempo que tarda en BAJAR de alto a bajo

# --- Analisis YOLO cuadro por cuadro (se ejecuta una vez por video y se guarda en cache) ----------
MODELO = 'yolov8s.pt'          # Mas preciso que 'n' con aves borrosas en vuelo ('yolov8m.pt' aun mejor, pero mas lento). Se descarga solo
IMGSZ_ANALISIS = 960           # Resolucion de deteccion. 640 = rapido | 960 = recomendado | 1280 = maximo detalle
CONF_ANALISIS = 0.06           # Confianza minima de una deteccion (baja: una paloma borrosa en vuelo da confianza baja)
CONF_NUEVA = 0.10              # Confianza minima para EMPEZAR a seguir una paloma nueva
CONF_SEGURA = 0.25             # Un track necesita al menos una deteccion con esta confianza... o durar MIN_VIDA_BAJA_CONF cuadros
MIN_VIDA_BAJA_CONF = 8         # ... asi las detecciones sueltas de baja confianza (ruido) no generan recuadros
CLASES_EXTRA = [33, 4]         # YOLO suele llamar 'kite' (33) o 'airplane' (4) a una paloma en vuelo. [] = solo 'bird'
CONF_EXTRA = 0.15              # confianza minima para aceptar esas clases extra
AREA_MAX_FRAC = 0.20           # una caja mas grande que este % del cuadro no es una paloma
IOU_NMS = 0.50
CLASE_PALOMA = 14              # 'bird' en COCO
VERSION_CACHE = 'v3'           # Cambiala para forzar un nuevo analisis completo
UMBRAL_COLOR_SILUETA = 14.0    # Que tan distinto al pasto debe ser un pixel para contarlo como paloma
UMBRAL_DIFF_ENERGIA = 22       # Diferencia de gris (0-255) para contar un pixel como "en movimiento interno"

# --- Seguimiento propio (por distancia, aguanta aves rapidas y borrosas) ---------------------------
MAX_PERDIDO_FRAMES = 10        # una paloma no detectada hasta 10 cuadros se sigue "a ciegas" (prediccion) antes de darla por perdida
GATE_BASE = 1.5                # distancia maxima de asociacion, en tamanos de ave (aumenta si el ave se perdio unos cuadros)
GATE_PERDIDO = 0.35

# --- Seguimiento y estados (estos NO requieren re-analizar: se aplican al cargar el cache) -----------
GAP_MAX_FRAMES = 10            # Huecos de deteccion de hasta 10 cuadros se rellenan por interpolacion
MIN_VIDA_FRAMES = 3            # Un track con menos cuadros se considera falso positivo y se descarta
VENTANA_CAJA = 5               # Suavizado centrado de la caja (cuadros, impar)
# Recuadro VISIBLE estable: no sigue el contorno exacto de la silueta (que cambia con las alas), asi que no se deforma.
CAJA_ESTABLE = True            # False = recuadro pegado a la silueta (el comportamiento anterior)
CAJA_VENT_TAMANO = 15          # suavizado del tamano (cuadros): mas alto = el recuadro cambia de tamano mas despacio
CAJA_VENT_FORMA = 41           # suavizado de la proporcion ancho/alto: muy lento, casi constante
CAJA_PROPORCION_MIN = 0.75     # limites de ancho/alto: el recuadro nunca queda mas flaco ni mas ancho que esto
CAJA_PROPORCION_MAX = 1.9
CAJA_MARGEN = 1.06             # un poco mas grande que el ave para que no la corte

# El estado se decide con umbrales ABSOLUTOS (no un porcentaje fijo): ALETEANDO si hay evidencia clara de alas
# (la silueta cambia, el interior se mueve, el tamano oscila) o si el ave se desplaza muy rapido y de forma sostenida.
UMBRAL_ESCALA = 1.0            # Sensibilidad AJUSTABLE EN VIVO con + / -  (mas bajo = detecta MAS aleteo, mas alto = menos)
ALAS_MIN = 1.00                # evidencia de alas minima (1.0 = nivel tipico de un aleteo)
Z_ALETEO = 3.5                 # ademas debe superar la "linea base de caminar" de ese video por 3.5 desviaciones
V_CAMINA = 0.80                # largos de cuerpo/seg: desde aqui el ave se desplaza a pie
V_CAMINA_MAX = 2.0             # aves mas lentas que esto definen la linea base de "caminar"
V_PASO_MAX = 4.00              # a velocidad de paso (V_CAMINA..V_PASO_MAX) se exige mas evidencia de alas...
PASO_REFUERZO = 1.25           # ... exactamente 25% mas (picotear o caminar rapido no es aletear)
V_VUELO_ABS = 6.00             # desplazarse a mas de 6 largos de cuerpo/seg de forma sostenida solo puede ser vuelo
REF_FORMA = 0.25               # cambio de silueta "tipico de aleteo"
REF_ENERGIA = 0.30             # energia interna "tipica de aleteo"
REF_AMP = 0.30                 # oscilacion de tamano "tipica de aleteo"
MEDIA_VENTANA_FORMA = 5        # +-5 cuadros para evaluar el aleteo
MEDIA_VENTANA_VEL = 4          # +-4 cuadros para medir la velocidad
MIN_TRAMO_FRAMES = {'vuelo': 8, 'camina': 6}    # duracion minima de cada estado (cuadros). Solo hay 2 estados
HOLD_VUELO_FRAMES = 3          # el sonido de aleteo se extiende +-3 cuadros
HOLD_CAMINA_FRAMES = 5         # el sonido de caminar se extiende +-5 cuadros


# ==============================================================================
# 1. AUDIO (SOLO ALETEO SINCRONIZADO)
# ==============================================================================
class Audio:
    """Sonido de fondo en bucle permanente. Volumen BAJO en reposo, ALTO cuando el sensor detecta a alguien.
    No depende de los estados de las palomas."""

    EXTENSIONES = ('.mp3', '.wav', '.ogg', '.flac')

    def __init__(self):
        self.ok = False
        self.mute = False
        self.estado = 'bajo'          # 'bajo' | 'alto' (lo que se pide, no el nivel instantaneo)
        self.activada = False         # True cuando el sensor detecto a alguien
        self.vol = float(VOLUMEN_BAJO)
        self.t_prev = None
        self.sonando = False
        self.sonido = None
        self.canal = None
        self.archivo = ''
        try:
            import pygame
        except ImportError:
            print("⚠️ Sin audio: falta pygame o pygame-ce. Instálalo con: pip install pygame-ce")
            return
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        except Exception as e:
            print(f"⚠️ Sin audio: no se pudo iniciar el mezclador ({e})")
            return
        self.pg = pygame
        r = self._buscar(ARCHIVO_MUSICA)
        if not r:
            print(f"❌ No encuentro '{ARCHIVO_MUSICA}' en {BASE}: sin ese archivo no hay sonido de fondo.")
            return
        try:
            self.sonido = pygame.mixer.Sound(r)
            self.sonido.set_volume(1.0)
            self.canal = pygame.mixer.Channel(0)
            self.archivo = os.path.basename(r)
            self.ok = True
            print(f"✓ Sonido de fondo: {self.archivo} (volumen bajo {VOLUMEN_BAJO:.2f} / alto {VOLUMEN_ALTO:.2f})")
        except Exception as e:
            print(f"❌ No se pudo leer '{os.path.basename(r)}' ({e}). Prueba convertirlo a .wav")

    @staticmethod
    def _buscar(archivo):
        """Busca el archivo ignorando mayusculas y la extension."""
        base = os.path.splitext(archivo)[0].lower()
        try:
            for f in os.listdir(BASE):
                nombre, ext = os.path.splitext(f)
                if nombre.lower() == base and ext.lower() in Audio.EXTENSIONES:
                    return ruta(f)
        except OSError:
            pass
        return None

    def resumen(self):
        return f"Audio -> {self.archivo or 'FALTA'} | volumen {self.vol:.2f} ({self.estado}){' (MUTE)' if self.mute else ''}"

    def activar(self):
        """El sensor detecto al visitante: el volumen sube."""
        self.activada = True

    def desactivar(self):
        """Pantalla negra: el volumen vuelve a bajo."""
        self.activada = False

    def set_estado(self, estado):
        """Se llama en cada cuadro. 'apagado' (pantalla negra / fin del video) = volumen BAJO.
        Cualquier otro valor ('vuelo', 'camina', 'silencio', ...) = volumen ALTO, si el sensor ya detecto a alguien.
        El sonido nunca se corta: solo sube y baja con fundido."""
        if not self.ok:
            return
        ahora = time.perf_counter()
        dt = 0.0 if self.t_prev is None else min(0.25, ahora - self.t_prev)
        self.t_prev = ahora
        alto = self.activada and estado != 'apagado'
        self.estado = 'alto' if alto else 'bajo'
        objetivo = 0.0 if self.mute else (VOLUMEN_ALTO if alto else VOLUMEN_BAJO)
        if self.mute:
            self.vol = 0.0
        else:
            rango = max(abs(VOLUMEN_ALTO - VOLUMEN_BAJO), 0.01)
            tiempo = (FADE_IN_MUSICA_MS if objetivo > self.vol else FADE_OUT_MUSICA_MS) / 1000.0
            paso = rango / max(tiempo, 0.05) * dt
            self.vol = min(objetivo, self.vol + paso) if objetivo > self.vol else max(objetivo, self.vol - paso)
        if not self.sonando:
            self.canal.play(self.sonido, loops=-1)
            self.sonando = True
        self.canal.set_volume(float(np.clip(self.vol, 0.0, 1.0)))

    def alternar_mute(self):
        self.mute = not self.mute
        return self.mute

    def cerrar(self):
        if self.ok:
            self.pg.mixer.quit()


# ==============================================================================
# 2. SENSOR DE DISTANCIA (30 CM)
# ==============================================================================
distancia_actual = 200.0
ultimo_mensaje_serial = ""
lock_sensores = threading.Lock()
sensor_conectado = False
estado_sistema = 'NEGRO'

RE_NUMERO = re.compile(r'\d+(?:\.\d+)?')


def es_linea_distancia(linea_u):
    """True si la linea parece venir del sensor de distancia."""
    return (
        linea_u.startswith('DIST')      # DIST:24.5 | DISTANCIA: 24 | DIST=24
        or linea_u.endswith('CM')       # 24.5 cm | 24.5CM
        or linea_u.endswith('CM.')
    )


def hilo_lectura_esp32():
    global distancia_actual, ultimo_mensaje_serial, sensor_conectado
    if not PUERTO_ESP32:
        return                                   # sin cable: el sensor llega por Wi-Fi
    if serial is None:
        print("⚠️ Falta pyserial (cable USB del ESP32). Si usas el sensor por Wi-Fi, ignora este aviso.")
        return
    try:
        esp32 = serial.Serial(PUERTO_ESP32, BAUDIOS, timeout=0.1)
        time.sleep(1.5)
        esp32.reset_input_buffer()
    except Exception as e:
        print(f"⚠️ ESP32 no detectado por cable en {PUERTO_ESP32} ({e}). Si usas el sensor por Wi-Fi, ignora este aviso; "
              f"si no, control manual: 'P' o ESPACIO/'T' (simulan el sensor).")
        return

    sensor_conectado = True
    print(f"✓ ESP32 conectado en {PUERTO_ESP32} (Distancia TRIG 5/ECHO 18)")

    recientes_dist = deque(maxlen=3)
    buffer = ''
    while True:
        try:
            if esp32.in_waiting > 0:
                buffer += esp32.read(esp32.in_waiting).decode('utf-8', errors='ignore')
                # Acepta \n y \r\n como fin de linea
                *lineas, buffer = buffer.replace('\r', '').split('\n')
                for linea in lineas:
                    linea = linea.strip()
                    if not linea:
                        continue

                    if DEBUG_SERIAL:
                        print(f"[SERIAL] {linea}")

                    linea_u = linea.upper()

                    with lock_sensores:
                        ultimo_mensaje_serial = linea

                    # 1. Sensor de Distancia
                    if es_linea_distancia(linea_u):
                        m = RE_NUMERO.search(linea)
                        if m:
                            val_dist = float(m.group())
                            # 0 (o < 2 cm) = sin eco -> se trata como "muy lejos"
                            if val_dist < 2.0:
                                val_dist = DISTANCIA_SIN_ECO_CM
                            if val_dist <= DISTANCIA_SIN_ECO_CM:
                                recientes_dist.append(val_dist)
                                with lock_sensores:
                                    distancia_actual = float(np.median(recientes_dist))

        except Exception as e:
            if DEBUG_SERIAL:
                print(f"[SERIAL ERROR] {e}")
        time.sleep(0.01)


threading.Thread(target=hilo_lectura_esp32, daemon=True).start()

# --- Sensor por Wi-Fi: el ESP32 envia la distancia a http://IP-del-PC:5000/distancia?cm=24.5 -----------------
recientes_wifi = deque(maxlen=3)
ultima_wifi = 0.0               # instante del ultimo dato recibido por Wi-Fi (0 = nunca)
wifi_con_senal = False


def registrar_distancia_wifi(val):
    """Procesa un dato de distancia (cm) recibido por Wi-Fi, igual que el de cable: 0 = sin eco = lejos, mediana de 3."""
    global distancia_actual, ultimo_mensaje_serial, ultima_wifi, wifi_con_senal
    val = float(val)
    if val < 2.0:
        val = DISTANCIA_SIN_ECO_CM
    val = min(val, DISTANCIA_SIN_ECO_CM)
    recientes_wifi.append(val)
    with lock_sensores:
        distancia_actual = float(np.median(recientes_wifi))
        ultimo_mensaje_serial = f"WIFI {val:.1f} cm"
    ultima_wifi = time.time()
    if not wifi_con_senal:
        wifi_con_senal = True
        print("✓ Sensor de distancia conectado por Wi-Fi")


def hilo_vigilar_wifi():
    """Si el ESP32 por Wi-Fi deja de enviar, la distancia pasa a 'lejos' (asi no queda pegada una lectura cercana)."""
    global distancia_actual, wifi_con_senal
    while True:
        time.sleep(0.5)
        if wifi_con_senal and (time.time() - ultima_wifi) > WIFI_TIMEOUT_SEC:
            wifi_con_senal = False
            recientes_wifi.clear()
            with lock_sensores:
                distancia_actual = DISTANCIA_SIN_ECO_CM
            print(f"⚠️ El sensor por Wi-Fi dejo de enviar datos (> {WIFI_TIMEOUT_SEC:.0f} s). Revisa el ESP32 y el Wi-Fi.")


if WIFI_SENSOR_ACTIVO:
    threading.Thread(target=hilo_vigilar_wifi, daemon=True).start()

# ==============================================================================
# 2b. SERVIDOR FLASK PARA IPAD + OVERLAY DE DIBUJOS (ALPHA BLENDING)
# ==============================================================================
PAGINA_HTML = r'''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<title>Dibuja una paloma</title>
<style>
  * { box-sizing: border-box; -webkit-user-select: none; user-select: none;
      -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent; }
  html, body { margin: 0; height: 100%; overflow: hidden; overscroll-behavior: none;
               background: #0d1117; color: #fff;
               font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; }
  body { display: flex; flex-direction: column; height: 100dvh;
         padding: max(12px, env(safe-area-inset-top)) 16px max(12px, env(safe-area-inset-bottom)); gap: 12px; }
  h1 { margin: 0; text-align: center; font-size: 30px; font-weight: 600; letter-spacing: .5px; }
  #zona { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; }
  #lienzo { background: #1c2430; border-radius: 14px; border: 2px solid #3a4658;
            touch-action: none; cursor: crosshair; display: block; }
  #barra { display: flex; gap: 10px; justify-content: center; flex-wrap: wrap; }
  button { font: inherit; font-size: 20px; padding: 14px 24px; border-radius: 12px; border: 2px solid #3a4658;
           background: #222c3a; color: #fff; min-width: 120px; touch-action: manipulation; }
  button.activo { background: #2f7de1; border-color: #6fb0ff; }
  button:disabled { opacity: .5; }
  #enviar { background: #1f9d55; border-color: #5fd68e; font-weight: 600; }
  #borrar { border-color: #b4545a; }
  #msg { text-align: center; min-height: 24px; font-size: 18px; color: #9fd8ff; }
  #regulador { display: flex; align-items: center; justify-content: center; gap: 14px; }
  #regulador label { font-size: 18px; color: #c8d3e0; }
  #grosor { width: min(46vw, 340px); height: 36px; touch-action: manipulation; accent-color: #2f7de1; }
  #grosorValor { min-width: 34px; text-align: right; font-size: 18px; font-variant-numeric: tabular-nums; }
  #vista { width: 64px; height: 64px; display: flex; align-items: center; justify-content: center;
           background: #1c2430; border: 2px solid #3a4658; border-radius: 12px; overflow: hidden; }
  #grosorPunto { border-radius: 50%; background: #fff; flex: none; }
  #grosorPunto.goma { background: transparent; border: 2px dashed #ff8a8a; }
</style>
</head>
<body>
  <h1>Dibuja una paloma</h1>
  <div id="zona"><canvas id="lienzo"></canvas></div>
  <div id="regulador">
    <label for="grosor">Grosor</label>
    <input id="grosor" type="range" min="1" max="60" step="1" value="6">
    <span id="grosorValor">6</span>
    <div id="vista"><div id="grosorPunto"></div></div>
  </div>
  <div id="barra">
    <button id="lapiz" class="activo">Lápiz</button>
    <button id="goma">Goma</button>
    <button id="borrar">Borrar todo</button>
    <button id="enviar">Enviar paloma</button>
  </div>
  <div id="msg"></div>

<script>
(function () {
  // Tamaño logico 16:9 (igual que el video). Almacenamiento x2 para pantallas Retina / Apple Pencil.
  const LW = 960, LH = 540, ESC = 2;
  const canvas = document.getElementById('lienzo');
  const zona = document.getElementById('zona');
  const msg = document.getElementById('msg');
  const ctx = canvas.getContext('2d');   // canvas transparente (RGBA)

  canvas.width = LW * ESC;
  canvas.height = LH * ESC;
  ctx.scale(ESC, ESC);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Ajusta el tamaño CSS al espacio disponible (no borra el dibujo)
  function ajustar() {
    const w = zona.clientWidth, h = zona.clientHeight;
    const ancho = Math.max(100, Math.min(w, h * LW / LH));
    canvas.style.width = ancho + 'px';
    canvas.style.height = (ancho * LH / LW) + 'px';
  }
  window.addEventListener('resize', ajustar);
  window.addEventListener('orientationchange', () => setTimeout(ajustar, 200));
  ajustar();

  let herramienta = 'lapiz';
  const GROSOR = { lapiz: 6, goma: 36 };
  const btnLapiz = document.getElementById('lapiz');
  const btnGoma = document.getElementById('goma');

  const rango = document.getElementById('grosor');
  const valorGrosor = document.getElementById('grosorValor');
  const puntoGrosor = document.getElementById('grosorPunto');

  // Muestra el grosor de la herramienta activa y una vista previa del tamano real en pantalla
  function mostrarGrosor() {
    const g = GROSOR[herramienta];
    rango.value = g;
    valorGrosor.textContent = g;
    const escala = canvas.getBoundingClientRect().width / LW;
    const d = Math.min(60, Math.max(2, g * escala));
    puntoGrosor.style.width = d + 'px';
    puntoGrosor.style.height = d + 'px';
    puntoGrosor.classList.toggle('goma', herramienta === 'goma');
  }

  function elegir(h) {
    herramienta = h;
    btnLapiz.classList.toggle('activo', h === 'lapiz');
    btnGoma.classList.toggle('activo', h === 'goma');
    mostrarGrosor();
  }
  btnLapiz.onclick = () => elegir('lapiz');
  btnGoma.onclick = () => elegir('goma');

  rango.addEventListener('input', () => {
    GROSOR[herramienta] = parseInt(rango.value, 10);
    mostrarGrosor();
  });
  window.addEventListener('resize', mostrarGrosor);
  window.addEventListener('orientationchange', () => setTimeout(mostrarGrosor, 250));
  mostrarGrosor();

  function estilo(p) {
    if (herramienta === 'goma') {
      ctx.globalCompositeOperation = 'destination-out';   // goma real: borra los pixeles
      ctx.strokeStyle = 'rgba(0,0,0,1)';
      ctx.lineWidth = GROSOR.goma;
    } else {
      ctx.globalCompositeOperation = 'source-over';
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = GROSOR.lapiz * (0.6 + p * 0.8);      // sensible a la presion del Apple Pencil
    }
  }

  function pos(e) {
    const r = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - r.left) * LW / r.width,
      y: (e.clientY - r.top) * LH / r.height,
      p: (e.pointerType === 'pen' && e.pressure > 0) ? e.pressure : 0.5
    };
  }
  const medio = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

  let dibujando = false, pts = [];

  function anadir(p) {
    pts.push(p);
    const n = pts.length;
    if (n === 2) {
      const m = medio(pts[0], pts[1]);
      estilo(pts[0].p);
      ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); ctx.lineTo(m.x, m.y); ctx.stroke();
    } else if (n >= 3) {
      // Curva cuadratica: puntos medios como extremos y el punto real como control
      const a = pts[n - 3], b = pts[n - 2], c = pts[n - 1];
      const m1 = medio(a, b), m2 = medio(b, c);
      estilo(b.p);
      ctx.beginPath();
      ctx.moveTo(m1.x, m1.y);
      ctx.quadraticCurveTo(b.x, b.y, m2.x, m2.y);
      ctx.stroke();
    }
  }

  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    dibujando = true;
    const p = pos(e);
    pts = [p];
    estilo(p.p);
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x + 0.01, p.y); ctx.stroke();   // punto
  });

  canvas.addEventListener('pointermove', (e) => {
    if (!dibujando) return;
    e.preventDefault();
    const evs = (e.getCoalescedEvents && e.getCoalescedEvents().length) ? e.getCoalescedEvents() : [e];
    for (const ev of evs) anadir(pos(ev));
  });

  function terminar(e) {
    if (!dibujando) return;
    dibujando = false;
    const n = pts.length;
    if (n >= 2) {
      const m = medio(pts[n - 2], pts[n - 1]);
      estilo(pts[n - 1].p);
      ctx.beginPath(); ctx.moveTo(m.x, m.y); ctx.lineTo(pts[n - 1].x, pts[n - 1].y); ctx.stroke();
    }
    pts = [];
  }
  canvas.addEventListener('pointerup', terminar);
  canvas.addEventListener('pointercancel', terminar);

  // Evita scroll / zoom / gestos de Safari mientras se dibuja
  document.addEventListener('touchmove', (e) => {
    if (e.target.closest && e.target.closest('#regulador')) return;   // deja mover el regulador de grosor
    e.preventDefault();
  }, { passive: false });
  document.addEventListener('gesturestart', (e) => e.preventDefault());

  function limpiar() { ctx.clearRect(0, 0, LW, LH); }
  document.getElementById('borrar').onclick = () => { limpiar(); msg.textContent = ''; };

  const btnEnviar = document.getElementById('enviar');
  btnEnviar.onclick = () => {
    btnEnviar.disabled = true;
    msg.textContent = 'Enviando...';
    canvas.toBlob(async (blob) => {
      try {
        const r = await fetch('/upload', {
          method: 'POST',
          headers: { 'Content-Type': 'image/png' },
          body: blob
        });
        const j = await r.json();
        if (r.ok && j.ok) {
          if (j.impresion) {
            msg.textContent = '¡Paloma enviada! Mírala volar en la proyección y retira tu recompensa impresa.';
          } else if (j.mensaje) {
            msg.textContent = '¡Paloma enviada! Mírala volar en la proyección. (No se pudo imprimir: ' + j.mensaje + ')';
          } else {
            msg.textContent = '¡Paloma enviada! Mírala volar en la proyección.';
          }
          limpiar();
        } else {
          msg.textContent = (j && j.error) ? j.error : 'No se pudo enviar.';
        }
      } catch (err) {
        msg.textContent = 'Error de conexión con el servidor.';
      }
      btnEnviar.disabled = false;
    }, 'image/png');
  };
})();
</script>
</body>
</html>
'''

lock_dibujos = threading.Lock()
dibujos_overlay = deque(maxlen=MAX_DIBUJOS)


def preparar_dibujo(png_bytes):
    """
    Decodifica un PNG (RGBA), recorta el dibujo a su caja minima, le asigna un TAMANO y una
    POSICION ALEATORIOS dentro del cuadro de 1280x720 y lo deja listo para alpha blending.
    Devuelve un dict (sprite) o None si el dibujo esta vacio.
    """
    arr = np.frombuffer(png_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Imagen no valida")

    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

    alfa = img[:, :, 3].astype(np.float32) / 255.0
    ys, xs = np.where(alfa > 0.01)
    if len(xs) == 0:
        return None

    # Recorte a la caja minima del dibujo (asi el tamano aleatorio se aplica a la paloma, no al lienzo)
    x1, x2 = int(xs.min()), int(xs.max()) + 1
    y1, y2 = int(ys.min()), int(ys.max()) + 1
    alfa = alfa[y1:y2, x1:x2]
    bgr = img[y1:y2, x1:x2, :3].astype(np.float32)

    # Premultiplicar ANTES de reescalar evita halos oscuros en los bordes transparentes
    pre = bgr * alfa[:, :, None]

    # Tamano aleatorio: el lado mayor mide entre MIN y MAX (fraccion del alto del video)
    alto0, ancho0 = alfa.shape
    lado_obj = random.uniform(TAMANO_MIN_FRAC, TAMANO_MAX_FRAC) * ALTO_VIDEO
    escala = lado_obj / float(max(ancho0, alto0))
    nw = max(8, int(round(ancho0 * escala)))
    nh = max(8, int(round(alto0 * escala)))
    interp = cv2.INTER_AREA if escala < 1.0 else cv2.INTER_LINEAR
    pre = cv2.resize(pre, (nw, nh), interpolation=interp)
    alfa = np.clip(cv2.resize(alfa, (nw, nh), interpolation=interp), 0.0, 1.0)
    alfa3 = np.ascontiguousarray(np.repeat(alfa[:, :, None], 3, axis=2))

    # Posicion aleatoria (con margen para que la vibracion no la saque del cuadro)
    margen = int(VIBRACION_PX * 2) + 2
    x = random.randint(margen, max(margen, ANCHO_VIDEO - nw - margen))
    y = random.randint(margen, max(margen, ALTO_VIDEO - nh - margen))

    return {
        'x': x, 'y': y, 'w': nw, 'h': nh,
        'pre': np.ascontiguousarray(pre),
        'alfa': alfa3,
        't0': time.time(),                                   # momento de llegada (para los 15 s)
        'fase': [random.uniform(0, 2 * np.pi) for _ in range(4)],
        'hz': VIBRACION_HZ * random.uniform(0.8, 1.25),      # cada paloma vibra distinto
    }


def _factor_vida(edad):
    """0..1: aparece con fade-in, se mantiene y se desvanece al final de su vida."""
    k = 1.0
    if FADE_DIBUJO_IN_SEC > 0:
        k = min(k, edad / FADE_DIBUJO_IN_SEC)
    if FADE_DIBUJO_OUT_SEC > 0:
        k = min(k, (DURACION_DIBUJO_SEC - edad) / FADE_DIBUJO_OUT_SEC)
    return float(np.clip(k, 0.0, 1.0))


def _vibracion(d, ahora):
    """Desplazamiento (dx, dy) en pixeles: dos senoidales + ruido fino = temblor organico."""
    t = ahora - d['t0']
    f = d['hz']
    ph = d['fase']
    w = 2 * np.pi
    dx = 0.65 * np.sin(w * f * t + ph[0]) + 0.35 * np.sin(w * f * 1.7 * t + ph[1])
    dy = 0.65 * np.sin(w * f * 1.3 * t + ph[2]) + 0.35 * np.sin(w * f * 2.1 * t + ph[3])
    dx = VIBRACION_PX * dx + random.uniform(-0.5, 0.5) * VIBRACION_PX * 0.5
    dy = VIBRACION_PX * dy + random.uniform(-0.5, 0.5) * VIBRACION_PX * 0.5
    return int(round(dx)), int(round(dy))


def superponer_dibujos(frame):
    """
    Alpha blending de cada paloma dibujada: salida = dibujo*k + fondo*(1 - alfa*k),
    con k = factor de fade-in/out. Elimina las palomas que ya cumplieron su tiempo de vida.
    Modifica y devuelve 'frame'.
    """
    ahora = time.time()
    with lock_dibujos:
        vivos = [d for d in dibujos_overlay if (ahora - d['t0']) < DURACION_DIBUJO_SEC]
        if len(vivos) != len(dibujos_overlay):
            dibujos_overlay.clear()
            dibujos_overlay.extend(vivos)

    alto_f, ancho_f = frame.shape[:2]
    for d in vivos:
        k = _factor_vida(ahora - d['t0'])
        if k <= 0.0:
            continue
        dx, dy = _vibracion(d, ahora)
        w, h = d['w'], d['h']
        x0, y0 = d['x'] + dx, d['y'] + dy

        # Recorte seguro contra los bordes del cuadro
        fx1, fy1 = max(0, x0), max(0, y0)
        fx2, fy2 = min(ancho_f, x0 + w), min(alto_f, y0 + h)
        if fx2 <= fx1 or fy2 <= fy1:
            continue
        sx1, sy1 = fx1 - x0, fy1 - y0
        sx2, sy2 = sx1 + (fx2 - fx1), sy1 + (fy2 - fy1)

        roi = frame[fy1:fy2, fx1:fx2]
        pre = d['pre'][sy1:sy2, sx1:sx2]
        a = d['alfa'][sy1:sy2, sx1:sx2]
        mezcla = roi.astype(np.float32) * (1.0 - a * k) + pre * k
        frame[fy1:fy2, fx1:fx2] = np.clip(mezcla, 0, 255).astype(np.uint8)
    return frame


# ==============================================================================
# IMPRESORA TERMICA (ESC/POS): imprime el dibujo del iPad como recompensa
# ==============================================================================
cola_impresion = queue.Queue(maxsize=IMPRESORA_COLA_MAX)


# --- Plantilla de BOLETA (3 x 5,7 cm) ---------------------------------------------------------------
# Tipografia "Ticketing" (de boleta) incluida en el propio codigo (solo las letras necesarias): no hace falta instalar nada.
# Esta tipografia esta hecha de "pixeles" de 30/1000 de su tamano; con las escalas 0.25 / 0.5 / 0.75 cada trazo mide 1 / 2 / 3
# puntos de impresora justos, por eso salen nitidas.
_BOLETA_FUENTE_B64 = """
T1RUTwAJAIAAAwAQQ0ZGIPGVTg4AAACkAAAfhk9TLzKDDJwqAAAiHAAAAGBjbWFwbjSQCQAAIrwAAAEQaGVhZPQyc6wAACAsAAAA
NmhoZWEGzQLlAAAh+AAAACRobXR4j3AHCAAAIGQAAAGSbWF4cAB5UAAAAACcAAAABm5hbWUDggthAAAifAAAAD5wb3N0/4gAFAAA
I8wAAAAgAABQAAB5AAABAAQCAAEBAQpUaWNrZXRpbmcAAQEBLvgQAPgbAfgcDAD4HQL4HQP4GQT7GQwDnwwEivsq+dz53AX3Pw+R
HB+AEvd/EQADAQEzVl9Db3B5cmlnaHQgKGMpIDIwMTAgYnkgSy1UeXBlLiBBbGwgcmlnaHRzIHJlc2VydmVkLlRpY2tldGluZyBp
cyBhIHRyYWRlbWFyayBvZiBLLVR5cGUuVGlja2V0aW5nAAABAAFfAGgBAG8AAHIAAHcAAHkAAHsBAIkAAKEAAKsAALIAALYAALoB
AMEAAMMAAMgAAM8AANMAANcBAN4AAOAAAHkCAAEAAgADABsAMACAAPMBmwJIAlMCgAKsAv4DGAMqAzYDQwObBBQEKQSFBP0FPwV7
BfYGKgagBxoHMQdOB6gHvQgWCHYJEAluCcwKIApqCoQKmwrqCwMLGgtOC7cLxgwHDEoMpwzaDU0Nmw4CDhUOQA6PDtAPQg+ND98P
+hBTEG4QvhDJENQRHRFlEbUR/xJDEnASsBLdEvsTMBOKE6kT3hQKFGcUrhT3FRgVdhWsFdcWJBZXFswXEBdmF6AXqxfkGBcYMBg7
GFAYXBhpGH4Ylxj4GQ8ZGxl3GekaGRpFGqYbFhtVG44b7BxCHGkcsx0kHWMdnw4O94TlFTEx5Qap+SgV+yoxqfwa5fgaqQYO90j5
KBUx+yrlBvcq9yoVMfsq5QYO9yr3wBXHB+VPBvcq9wwVTwapqfcMTzEHbU8GMQapqfcMTzEHbU8xBk/HB08xB08HxwZtbfsMx+UH
qccG5QZtbfsMx+UHqccG5cdPxwblBg74GvfAFW2pbQapbQep+0ipbQfHqQep9yptB6lt5cdtBqkHbakGbQapTwfHBzFPTwZtbW0H
bW0GbfsMBqltBqkGbakHbfdIbakHMW0HbQf7KqkGbakxT6kGbQepbQapBm0HxwZPB+XHxwapqakHqakGqQYO96LHFcfHB08H+6L4
VhXHx08H96L8GhVtBqltqU8HbQdtbW1PBqkGbaltxwepB6mpBqkG+OwETwZtB21PBm0GTwdtBk8HbQZPB20GTwdtBk8HbQZPB21P
Bm1PbQZPB20GbQflxwapBscHqQbHB6kGxwepBscHqQbHB6kGxwepxwapBsepx6kH+2ZtFW0GqW2pTwdtB21tbU8GqQZtqW3HB6kH
qakGqQYO90j3DBVtT6lt9wypqQfHTwapMQb3wARtbQeMqQVsxwZtBsepB6nHban7DAfl+2YVbTEGqQap9wwVbfsMBqkGqTEVbakG
bQbHB20GxwdtBscHbQbHB22pqakGqampBsepB/cMB22pbQapban7DG0HbQZtbW1tMQepBk+pbaltbW1tB20HbW1t+0ipBm0HqW2p
Bm33DAepB6mpBqkGbQepBm3lB/fABG37DAapBg73hPkoFTH7KuUGDvfexxX7DAapB234dKmp9wzHBvsqbQZtBm1tT238OAepBk+p
B20HqQZt9yoHDvfA+LAVbccGbQapban7Kk8H9wwGbakH/HQHbW37DE/3KgapB6mpBqnHqQYO+Br3/BUxBqkHqampx08GbQdtBm1t
5U8HMQdtBqltqU9PB6kGbQepbTFPBuUGbQdtbW1PxwapB6kGqakxxwflB6kGbaltx8cHbQapB22pBuUGDvga994V+yr3KjH7Kvsq
Mfcq+yrl9yr3KgYO9yoxFcepqfdI+wz7DMdPbQYO9973wBX7ojH3ogYO94T3DBX7DPsM9wwGDvga+SgVT20GbQZPB20GTwdtBk8H
bQZPB20GTwdtBk8HbQZPB20GTwdtT21PBm1tBuUGxwepBscHqQbHB6kGxwepBscHqQbHB6kGxwepBscHqQbHqcepBw73ovcMFW37
KgepB6nHqcepxwapxwapx6n7wAZP+BoVT20HT20HTwdtTwZtT2333gapqfcqbQZtB/cMqRVtBqltqW0HqQdtqQb7KgZtB20GbQdt
Bm0HbQZtbfw4qW0HqQZtB6kGbQepBm0H9yoGqampqampB6kHqQYO+BrlFfsq+M77SDHl/HT7KjH4GgYO+BrlFfvA9wwGqakGqQap
9wwHqampB6mpBqkGqakH90gHbakGbQapban7Zm0HbW1tBm1tMeUHx6mpB/cqban7DAZtbQZtBm37DAdtbW0HbW0GbQZtB237hPga
Bg74GveiFW2pbQapbaltB6ltqQepqampqQapB6mpBqkG9wz8GgcxB/eiBm0HbQZtB20GbQdtBm0HbW1tbQapBm0HqQZtB6kGbQep
Bm0HqW2p+wxtbQb7KqkGbccGMQYxB6kGbQepBm0HqQZtB/dmBqkHqakGqampBg73DPdmFcepx6nHqcep+4QH9yoWTwb4VgcxBk8H
bQZPB21PbU8GbU9tT21PbQZPB20GbQdtB/eEBvsMB+UG9wzHBw74GvfeFW2pBm0GqW2p+2b3Kgf3wOX8GvveBveibQapBvtIbQdt
B/tIqTFPqW2pbfeEBqmpqQepqQapBg73ovcMFW37KqkHbfcqqakG9yptqQb7Kgfl90gVbaltBqkHbQapB/sqBqkHqQapB6kGqQep
BqkHqakGqQapqampxwcxbQZtBm0HbQZtB20GbQdtBm0HbQZtB21tbQZtbU8HbfuiqW0GqQZtqW0H92apBqkGqakHqQepBg74Gvko
FfwaMQb3ogZPB20GTwdtBk9tB09tMW37hOUH92YHqQblB6kGxwepBsepx6nHqQcO96L3DBVt+yqpB233KqmpBvcqbakG+yoHbffA
FW37KgepbfcMqQep9yptqQf7DAfl+wwVbQapbampB6mp90gHbaltqQZtqftmbQZtbW1tBm0G+0ipB20HqW1tBm1tB/tmqW2pB22p
B233ZqkHqQapqQepB6kGDvei+BoVbQf7KgapB20G9yoHqQapB/cqBm0HqQb7Kgfl90gVbakGbQapban7Zm0HbW0GbQZtB20G+2YH
qQZtB6kGbQepBm0H9yptbQZtbW0HbW1tbQZtbW0GbW1P5QepqakHqampqQapBqmpB6kHqakGqQapqccHqQYO94T3DBX7DPsM9wwG
9/wE+wz7DPcMBg73KjEVx6mp90j7DPsMx09tBuX4OBX7DPsM9wwGDvga9yoVbQapB08GqQdPBqkHTwapB0+pBsepx6kGx6kGxwap
B6kGxwdPBm0HTwZtT21PbQdPBm0HTwZtB20GbQepBm0HxwZtB8cGbQfHBm0HxwZtB8dtBscGDvga94QV/Box+BoG96IE/Box+BoG
Dvga98AVbakGTwapB08GqQdPBqkHTwapT6lPTwepBm0HxwZtB8cGbQfHBm0HxwZtB08GbQdPBm0HTwZtB09tbU/HBqkHxwapB8cG
qQfHBqkHx6kGx6kGqQYO90jlFTExBuUG92b4zhVtBqkHbQapB20GqQf7ZgZtbW1tbQdtMQblBscHqQapB/cqBm0HqTEGbQZtB20G
bQdtbQZtBm1tbW1tB20x5QbHqampB6mpqQepqQapqampqQYO98D3wBVtB20GbU+pbfcqB6kGqcdtqQdtB6kxBsf3ZhVtxwZtBqlt
B6kH+yoGbQdPbQZtBm0HbQZPB20G+6KpB08HqQZtB6kGbQfHbQb3KgapB6nHT20xBqkHTwapB20Gxwdt92apxwapBqkHxwapB+UG
baltqU8HbQapbakHMW1tbQZtBvtmqQdtB6ltBuUGqakHqalPB8cGDuX3hBWpB6mpx6nHqccHqQZPB6kGTwepBk+pbQdtB+UWqQfH
bQfHbcdtB8cHbQbHB20GxwdtqW1tbU9tBk8HbQZPB20GTwdtBk8HbQZPB20H+4QH5Qb3Kvdm+yrlBw73ovcMFW37SPdmB/cqbalt
qfsMBm333hVtbQdt+yr3SPdIB22pBzEH5ftIFW0GqQdtqQZtqampBqkGqQep9yptBqkHbQapB22pBvvABv0oB/fABqkHqampBqkH
qQYO+Br3SBUxT20GbfsMqW2pbQf3/AepqQapqfcMbQapTwblBuVtqW2pbQep+0htB21tbW1tBm0Hbfw4BqltBqkGbakHbQepbQb3
SKkGqQapqakHqQYO96L3SBVtbQdtB20GbQf7DPh09wxtqW2pban7wAbl994VbQapB22pBm2pbakGbQap+4QH/SgH94MGqaqpqQep
B6kGqakHqQepBg74GuUV+8D3ZveE5fuE90j3wOX8Gv0o+BoGDvga+SgV/Br9KOX3wPdm5ftm90j3wAYO+Br3/BX7ZvsM5amp+0j7
KgapB22pBm33/KmpBqmp9yoGbQflx22pbakG+2ZtbW0GbW0GbW0GbQb8OKkHbQepbQapbakGbfdmqakHqakHDvga+SgVMfui+2b3
ojH9KOX3wPdm+8DlBg74GuUV+yr4dMfl+2Yxx/x0+yox+BoGDvga+SgV+6IxBvdIBvw4bW1tbfsMB6lt5Qcx+wypbakGbQepbQb3
SKkGqQapB6mpqampBg74GuUVbQbHB20GxwdtBscHbccGbaltqampqaqpqKmpqamp9wwGbQZtB20GbQdtBm5tB2xtB21tbW0HbQdt
Bm0HbQZtbQf3ogcxBv0oB+X3ogapqccGTwepBk8HqQZPB6kGTwepTwblBg74GuUV+8D4zjH9KPgaBg74GvkoFW1PBm0GT20HT21P
bQdPbQdPB23Hbcdtx23Hbcdtx239KOUG994HqQZPB6kGT6lPqQfHqcepx6n73uUHDvga+SgVMfx0bQbHbQfHB20GxwdtBscHbQbH
B20Gx23HbcdP/Sjl+BqpB0+pB08HqQZPB6kGTwepBk8HqQZPqW3lBw73ovcqFW1tB20HMaltqW33/KmpBqkGqeUHbaltqQf7/Afl
+BoVbQapbaltqW2p+yoHbQdtbQZtbW1tBm0G/DipB22pB22pB20HqW0G9yoGqakHqakHqakHqQepBg73ovgaFW37SPdmB/dIban7
Kgbl90gVbaltBqltqQf7wP0o5feiBvdmBqmpqakHqQepBg73ovcqFaltB6ltB20GbW2pBm0HqW0GqW0xqQZtqQZtBvf8qampqeUH
bakHbQep+/wG5TEVbakGqakH+DhtB6ltB6kHbQapB22pBvsqbQZtBm1tB20HbW0Gbfw4BqltBqltBqltqW33KqkGqQapBm0HxwYO
96L4OBVt+0gH90gH90gGbakH+wwH5fuiFW3Hbcdtx6kGqQepqan3SAZtBqltB6kHbQapB/vABv0oB+X3wPcMTwapBk+pT6kH+wwH
5QYO+Br3wBVtqW0GqW2p+0gHqW33DAepqfcqbakGTwfl5QZtBqltB6kHban7ZgZtbW0HbW1t+0gGqW2pBm2pbfdIB22p+yoHbW37
KqltBscHMTEGqQZtqQdtB6lt92YGqampB6mpBqkGDvga+SgV/Box9yr8zuX4zvcqBg74GvkoFTH8sG0GbfsqqW0H+LAx/M4HqW2p
bakGbQf3ZqkGqQapB6mpqQYO+Br5KBUxBvuiB20GTwdtBk9tT20Hx23HbQfHbfeiMQf7wAepBk8HqQZPB6lPqU+pBk8HqQZPB6kG
xwepBscHqQbHB6kGxwepBsepx6kHDvga+SgVMfvebcdtx23HbQZPB20GTwdtBk9t994x/Sipx6nHqcepx6nHB6kGx6kHT6lPqQdP
qQdPB6kGT6lPqQcO+BrlFW3lBm0GxwdtBsdtB8epB8cHqQbHB6nlBqnlMTEGbQYxB20GTwdtbW2pBm0GxwdtBuUHbeUxMQapMQap
Bk8HqQZPqQdPbQdPB20GTwdtMQZtMeXlBqkG5QepBscHqampbQapBk8HqQYxB6kx5QYO+Br5KBUxBk8HbQZPB20GT20HT23HbQfH
bQfHB20GxwcxBjEHqU+pT6kGTwepBk8HqQb73gflBvfeB6kGxwepBscHqQbHqccHqQYO+BrlFfuix6nHqccGqQbHB6kGxwepBscH
qQbHB6kGxwepBscHqYoFqvwaMfeibW1PB20GTwdtTwZtBk8HbQZPB20GTwdtBk8HbQZPB21P+BoGDvfexxX7Kviw9yrH+0htbW1t
/LCpbalt90gGDvgaqRVtBscHbQbHB20GxwdtBscHbQbHB20GxwdtBscHbQbHB23HBm0Gx22pTwdPB6kGTwepBk8HqQZPB6kGTwep
Bk8HqQZPB6kGTwepBk8HqU8GqU8G5QYO99747BVtqW2p+0hP9yr8sPsqT/dIqampqQYO+Br4dBVtBqkHbQapB20GqQdtBqkHbQap
B20GqQdtBm0HbW0GbW0GbQZtB20GbQdtBm1tT+UHqampqQepqampB20HqQZtB6kGbQepbQblBg74Gk8V/BpP+BoGDveE+SgVMfsq
5QYO96L3KhVtB21t+wypbfeEBqmp9wwGbaltqQf7SAfl994VMQZPbaltqfsqB21tbW1tbfvAB6ltqQZtB6ltBvcqBqmpqalPB+UG
Dvei9wwVbfsMqQdtqW33SKmpBqmp9wxtqfuEBuX3ohVtqW2pbQap+yptB21tbfeEBjEG/Sjlx6ltB6lt9yqpBqmpqQapB6kGDvga
9yoVMQZtbW37DKltqW0H90gHqampqfcMbaltBuUGx22pbaltqftIB20HbW1tbW0GbQdt+4QGqW2pBm2pB22pbQf3SKkGqQapqakH
qQYO96L3KhVtB21t+wypbfeEBqmp9wwGbaltqQf7SAfl+JIVMQb7hG2pban7KgdtbW1tbW37wAepbakGbQepbQb3KgapqampTwfl
Bg7l96IV5amp9yptB6kGMQfl9wwVbaltBqltqQf7Zm1tbQZtbW0G+8CpbakHbaltB/ei5fuEqQZtBsf3hAepB6kGqakHDvga+QoV
bakG+4RtBm0GbW1tbW1t/LDl994H96LlBvuiBuWpqakHqfdIbccHDvcM96IVqQdtx6mpBvdI+wwG+2b7ohX3ZqmpqQapqakG+Br7
wG1tbQdtbW0G+wypB22pbakHbfdmT20HbftIBw74GvgaFW0GqQdtqW2p+yoGbW1tbfeEMQf9KOX33qmpqQep9wxtB6n7/AblBg74
GuUV+yr4GvsqMcf7wPsqMfgaBvsq+SgVMTHlBg74Gvh0FftmMfcM+6IGbW37KgapbakxT6kHbQepbalt92YGqQepqQapBqkHqQb4
zgQxMeUGDvgaxxVtBscHbQbHB20Gx20Hx6mpqampB6mp5U9tbQduB21sbW0GbQZtB20GbQdtBm0HbQZtbfg4Mf0o5Qf3DAepqQap
BqkHqQapqQdPqQdPB6lPBqkGbeUHDvga5RX7SAapbfiwB/tIMeX8dKltqQZtB6kGbfdmBw78hfga+DgVbQapbQepT21tB21tB6lt
qU9tbakxB/x05Qf4GqltqftI5Qf3ZqkHban7/OUHDvga+BoVbQapB22pban7KgZtbW1txzEH/HTl996pqakHqfcMbQep+/wG5QYO
96L3KhVtbQdtBzGpbalt90ipqQapBqnlB22pbakH+0gH5fdmFW0GqW2pbaltqfsqB20HbW0GbW1tbQZtBvuEqQdtqQdtqQdtB6lt
BvcqBqmpB6mpB6mpB6kHqQYO96L3hBVt+wypB22pbcepqQapqfcMban7DAbl9yoVbaltqW0GqfsqbQdtbW3HBjEG/HTl90ipbQep
bfcqqQapqakGqQepBg73oveiFW0HbW37DKlt9wwGqan3DAZtqW2pB08H5fdmFTEGT22pban7KgdtbW1tbW37SAepbakGbQepbQb3
Kgapqamp+0gH5QYO+Br4VhVtqQb7ogZtbW1tbQdt/BrlBvf8qQep92ZtxwcO+Br3ZhVtqW0GqW2p+0ipbQepB6mp90ht5ccGbakG
bQapB/uEBm0HbW1tbW0GMQepbaltBqkGbQf3SG2pT21tBvsqqW2pBjFPBqltBqltBqlt92YGqampB6mpBqkGDvga9yoVMQZtbW37
DKltqW0H90gH96Ll+6L3DDH8OAapbaltqQZtqW0H90ipBqkGqampB6kGDvga+HQVMQb73m1tbW37DAepbff8BzH8GqltqQZtB6lt
9yqpqQapqU/lBw74Gvh0FTEGMQdtBk8HbQZPbU9tB8dtx20Hx23lMQf7DAepBk8HqQZPB6lPqU+pBk8HqQZPB6kGxwepBscHqQbH
B6kGxwepBsepx6kHDvga+HQVMQb7/G1tbQf3ZjH7Zm0HqW33/DEH/Dipbalt5QepqQepqW2pB23lB6mpqakHDvgaxxVtBscHbQbH
B22pBm3HBqmpBqkGxwepBscHqccxTwZtBk8HbU8GbQZtbQepB23HBm0GxwdtxzFPBqkGTwepBk8HqW0GqU8GbW0GbQZPB20GTwdt
T+XHBqkGxwepxwapBqmpB20HqU8GqQZPB6lPBuUGDvga+HQVMfsqBm0GbW1t+wypB233SDH7ZgapbQapBm2pB233KqmpqakH+wxt
bQf7SKkxT6kGbQepbfeEqakGqampqQcO+BrlFfvAqampqQapB6kGqQepBqkHqQapB6kGqQepBqkHqQapB6mpqeX8GjH3om0GbW0G
bQZtB20GbQdtBm0HbQZtB20GbQdtBm0HbQZtB237DPgaBg733scV+wwGqQdt92YGbccGqfdmqan3DMcG+yptBm0GbW1PbftIB20G
T6n7SKlPB6kGbQepBm33KgcO92b5KBVP/SjHBg733vf8FW33SAZtxwZtBqltqfsqTwf3DAZtB6n7ZqlPbQb7ZgdtbfsMT/cqBqkH
qakGqcep90ipBg74Gvg4FU8GbW0HbU+pbQepMW1PB20HbW1tTgbHjAWpqQepx22pB23lqccHqQepqQapBg73KvjOFeXlMQZt/SgV
9yrlbfgaMfwabQYO94T5KBUx+yrlBg73SPkoFTH7KuUG9yr3KhUx+yrlBg74GvfAFfwaMfgaBg73hPgaFfsM+wz3DAYO90j5KBUx
+yrlBvcq9yoVMfsq5QYO+BrlFTEx5Qb7wOUVMTHlBvcq5RUxMeUGDvdm+M4V5eUGMQb7ZvzOFakGbQepBm0HqQZtB/dmBqmpqamp
B6nlBjEGTwdtBm0H+yoGqQdt5QapBqkHqQapB6mpBqkGqampqakHqeUxBk9tbW0HbW1tB21tBm1tbW1tBg73hPjsFW0GqW0HqW0x
qQdtqQdtB6kGDvga98AV/Box+BoGDveE+JIVbQdtBm0HbakGbakGbQapB6kGqakHqakHbQepBm0HqW0Gx8cVbQapB20GqQdtqQYx
Bm1tB20HbQZtB20GMQepBm2pB22pB20H5QapB6kGqQepBqkHqQYO94T53BVtbW1tbTGpqQapBqkHqQb7KvySFakHqakHx6kHx6nH
qQdPqQdPqU8HqQZtB20H5RapB8dtx23HbQfHB20GxwdtBscHbQapB20GbQdtBk8HbQZPbU9tB09tB09tTwdtB/uE5Qf3Kvdm+yoH
5QYO94T53BVtbW1tbTGpqampqQb3Kv0oFfvABvdm94Tl+4QH90j3wAfl/Br9KAf4GgYO94T53BVtbW1tbTGpqampqQb3Kv0oFfsq
Bvh0x+X7Zgcxxwf8dPsqMfgaBw73wPm+FU9tbQapMQdtB20GTwfHBqkHqQZtB+UGqakH5TEVMfx0bcdtx20Gx20HxwdtBscHbQbH
B20GxwdtBsdP/SjlB/gaB6kGTwepTwapT6kGTwepBk8HqU8GqW0G5QYO94T53BVtbQZtBm1tMampqampB6n87BVtbQdtMaltB6lt
B/f8B6mpqanlbaltBqkG+/wH5fgaFW2pbakGbQapbQep+yoHbW0HbQdtbQZtBm1tB/w4qQdtqQdtB6kGbakHbfcqqakHqakHqamp
B6kGDveE+dwVbW1tBm1tMakHqampB6kG9yoxFTH8sG0GbQf7KqkGbQb4sDH8zqkHbakHbalt92YHqakHqampB6kGDvcq+aAVT0/H
BvcqxxVPT8cG5U8VMfywBm1t+yqpbQb4sAcx/M4GqQZtqW0HqW33ZqmpqampBqkGDvei9yoVbQdtbfsMqQZt94QGqan3DG2pbQap
+0gG5ffeFTFPbQapbakH+yptbW0GbW1tBvvAqQdtqW2pB233KqmpqalPB+UG+yr5KBVtBm0HbW0GbQYxqampqQepBg7l96IV5Qep
qfcqbQapMQbl9wwVbaltqW2p+2ZtbQZtB21tbfvAqQZtqW0HqW33ouUG+4SpbQbH94SpqQepqQf7Kvg4FW1tbW0GbQYxqQepB6kG
qakHDvga5RX7Kgb4GvsqMcf7wPsqMfgaB/sq+SgVbW1tbW0xqampqakGDvga+BoVbQapB22pBm0GqfsqbQdtBm0HbQbHBzH8dAbl
996pBqkHqan3DG2pBvv85Qcx+QoVT21tBqkxbW1PxwepqW0H5akGqQYO96L3KhVtB21tMakGbakGbfdIqampBqnlB20HqW2p+0gG
5fdmFW2pbQapB22pBm2p+yptBm1tBm0GbW1tbfuEqW2pB20HqW0GqW33KqkGqQapqQepqQepqQf7KviwFW1tBm0GbW0HMakHqakH
qQepBg74Gvh0FTEG+95tbW0HbfsMB6lt9/wx/BqpB22pbalt9yoHqampB6lP5Qb7KvkoFW0GbQdtbW0xqQapqampBw74Gvh0FTH7
3gZtbW1t+wypbQb3/DH8GqltqQdtqW0H9yqpqampBk8H5Qb7hPjsFU9Pxwb3KscVT0/HBg74VhT6gxUAAAABAAAAAQAABUg2x18P
PPUAAwPoAAAAAMhr9xAAAAAAyWg5Cv///2oDSANIAAAAAwACAAAAAAAAAcIAAAHCAAABwgB4AcIAWgHCAAABwgAAAcIAAAHCAAAB
wgCWAcIAWgHCADwBwgAeAcIAAAHCAHgBwgA8AcIAeAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAA
AcIAeAHCAHgBwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIA
AAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAWgHCAAABwgBaAcIAAAHC
AAABwgCWAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAcIAAAHCAAABwgAAAf4AAAHCAAAAAAAAAAAAAAAAAAAA
AAAAAAAAAAAAAAAAPACWADwAAAB4AJYAWgAAAHgAWgAAAAAAlgAAADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAA
A4T+1AAAA4T//wA8A0gAAQAAAAAAAAAAAAAAAAAAAFAAAwHGAZAABQAEAooCWAAAAEsCigJYAAABXgAUASAAAAAAAAAAAAAAAAAA
AAADAAAAAAAAAAAAAAAAcHlycwBAACAgJgMg/zgAyAMgAMgAAAABAAAAAAHgApQAIAAgAAAAAAACAB4AAwABBAkAAQASAAAAAwAB
BAkAAgAOABIAVABpAGMAawBlAHQAaQBuAGcAUgBlAGcAdQBsAGEAcgAAAAAAAgAAAAMAAAAUAAMAAQAAABQABAD8AAAAOAAgAAQA
GAAmACcAXwBgAH4AoQCwALcAvwDBAMkAzQDRANMA2gDcAOEA6QDtAPEA8wD6APwgFCAZIB0gJv//AAAAIAAnACgAYABhAKEAsAC3
AL8AwQDJAM0A0QDTANoA3ADhAOkA7QDxAPMA+gD8IBMgGCAcICb////hADr/4QAI/+H/v/+6/63/qP+q/6P/oP+d/5z/lv+V/5H/
iv+H/4T/g/99/3wAAAAAAADgQAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKAAwADgAA
AAAAYwBpAEEACABiAGUAAwAAAAAAAP+FABQAAAAAAAAAAAAAAAAAAAAAAAAAAA==
"""
_boleta_fuente_bytes = None
_boleta_fuentes = {}
_BOLETA_SUPER = 8              # se dibuja 8 veces mas grande y se achica: bordes limpios


def _fuente_boleta(px_super):
    global _boleta_fuente_bytes
    if px_super not in _boleta_fuentes:
        if _boleta_fuente_bytes is None:
            import base64
            _boleta_fuente_bytes = base64.b64decode(''.join(_BOLETA_FUENTE_B64.split()))
        import io
        _boleta_fuentes[px_super] = ImageFont.truetype(io.BytesIO(_boleta_fuente_bytes), int(px_super))
    return _boleta_fuentes[px_super]


_ultima_frase = None


def _frase_boleta():
    """Frase al azar de IMPRESORA_FRASES, distinta de la ultima que salio."""
    global _ultima_frase
    frases = [f for f in IMPRESORA_FRASES if f and f.strip()]
    if not frases:
        return ''
    opciones = [f for f in frases if f != _ultima_frase] or frases
    _ultima_frase = random.choice(opciones)
    return _ultima_frase


def _avance_boleta(escala):
    """Ancho en puntos de cada letra (la tipografia es monoespaciada: 450/1000 del tamano)."""
    return 0.45 * 44.4444 * float(escala)


def _texto_boleta(texto, escala):
    """Texto -> matriz bool (True = tinta) con la tipografia de boleta.
    escala 0.5 = trazos de 2 puntos | 0.25 = de 1 punto | 0.75 = de 3 puntos (las 3 salen nitidas)."""
    ss = _BOLETA_SUPER
    f = _fuente_boleta(round(44.4444 * float(escala) * ss))
    tb = f.getbbox('ÁÉÍÓÚ¿gjpqy')                        # de la tilde mas alta a la letra que mas baja
    y0, y1 = (int(tb[1]) // ss) * ss, -(-int(tb[3]) // ss) * ss
    ancho = int(np.ceil(f.getlength(texto))) + 2 * ss
    ancho = -(-ancho // ss) * ss
    im = Image.new('L', (ancho, y1 - y0), 255)
    ImageDraw.Draw(im).text((ss, -y0), texto, font=f, fill=0)
    peq = cv2.resize(np.array(im), (ancho // ss, (y1 - y0) // ss), interpolation=cv2.INTER_AREA)
    bits = peq < 140
    cols = np.where(bits.any(0))[0]
    if len(cols):                                         # quita el margen vacio de los lados
        bits = bits[:, cols[0]:cols[-1] + 1]
    return bits


def _px_boleta():
    return (max(60, int(round(IMPRESORA_BOLETA_ANCHO_CM / 2.54 * IMPRESORA_DPI))),
            max(100, int(round(IMPRESORA_BOLETA_LARGO_CM / 2.54 * IMPRESORA_DPI))))


def _pagina_boleta(dib=None, ancho_papel=384, frase_texto=None):
    """Boleta de IMPRESORA_BOLETA_ANCHO_CM x IMPRESORA_BOLETA_LARGO_CM, centrada en el papel: fecha y hora pequenas
    arriba a la derecha, titulo, y el dibujo. Sin recuadro ni lineas.
    dib: matriz bool del dibujo (True = tinta) o None para la plantilla vacia."""
    w, h = _px_boleta()
    pag = np.zeros((h, w), dtype=bool)
    m = max(8, w // 24)

    def pegar(bits, x, y):
        hh, ww = bits.shape
        x, y = max(0, x), max(0, y)
        hh, ww = min(hh, h - y), min(ww, w - x)
        if hh > 0 and ww > 0:
            pag[y:y + hh, x:x + ww] |= bits[:hh, :ww]

    # Fecha y hora, pequenas, arriba a la derecha
    fecha = _texto_boleta(datetime.now().strftime('%d/%m/%Y %H:%M'), IMPRESORA_BOLETA_FECHA_ESCALA)
    pegar(fecha, w - m - fecha.shape[1], m - 2)
    y = m - 2 + fecha.shape[0] + 8

    # Titulo (si una linea no cabe en el ancho, se achica a una escala menor)
    lineas = [t for t in str(IMPRESORA_BOLETA_TITULO).split('\n') if t]
    esc = float(IMPRESORA_BOLETA_TITULO_ESCALA)
    while esc > 0.25 and max((_texto_boleta(t, esc).shape[1] for t in lineas), default=0) > w - 2 * m:
        esc -= 0.25
    for t in lineas:
        bits = _texto_boleta(t, esc)
        pegar(bits, (w - bits.shape[1]) // 2, y)
        y += bits.shape[0] + 4
    y += 10

    # Frase de abajo (al azar): UNA linea; si es muy larga para el ancho, se parte en las lineas necesarias
    alto_frase = 0
    frase = frase_texto if frase_texto is not None else _frase_boleta()
    if frase:
        esc_f = float(IMPRESORA_BOLETA_FRASE_ESCALA)
        max_chars = max(8, int((w - 2 * m) // _avance_boleta(esc_f)))
        lineas_f = textwrap.wrap(frase, width=max_chars, break_long_words=False)
        bloques = [_texto_boleta(t, esc_f) for t in lineas_f]
        paso = bloques[0].shape[0] + 3
        alto_frase = paso * len(bloques)
        yf = h - m - alto_frase + 3
        for bits in bloques:
            pegar(bits, (w - bits.shape[1]) // 2, yf)
            yf += paso
        alto_frase += 12

    # Dibujo: ocupa el resto de la boleta
    zona_w, zona_h = w - 2 * m, h - m - alto_frase - y
    if dib is not None and dib.size and zona_h > 10:
        esc = min(zona_w / float(dib.shape[1]), zona_h / float(dib.shape[0]))
        nw, nh = max(4, int(dib.shape[1] * esc)), max(4, int(dib.shape[0] * esc))
        im = cv2.resize(dib.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_AREA)
        pegar(im >= 110, m + (zona_w - nw) // 2, y + (zona_h - nh) // 2)
    papel = max(int(ancho_papel), w)
    out = np.zeros((h, papel), dtype=bool)
    x0 = (papel - w) // 2
    out[:, x0:x0 + w] = pag
    return out


def _imagen_para_imprimir(png_bytes):
    """PNG del lienzo (trazo blanco sobre transparente) -> matriz de bits (True = punto negro) lista para el papel.
    Recorta a la paloma, la ajusta al ancho del papel y le pone titulo, fecha y pie."""
    arr = np.frombuffer(png_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Imagen no valida")
    if img.ndim == 2:
        alfa = img
    elif img.shape[2] == 4:
        alfa = img[:, :, 3]
    else:
        alfa = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ys, xs = np.where(alfa > 8)
    if len(xs) == 0:
        raise ValueError("Dibujo vacio")
    pad = 6
    y1, y2 = max(0, ys.min() - pad), min(alfa.shape[0], ys.max() + 1 + pad)
    x1, x2 = max(0, xs.min() - pad), min(alfa.shape[1], xs.max() + 1 + pad)
    alfa = alfa[y1:y2, x1:x2]

    W = 384 if IMPRESORA_MODO == 'ble' else int(IMPRESORA_ANCHO_PX)
    if IMPRESORA_PLANTILLA == 'boleta' and Image is not None:
        return _pagina_boleta(alfa >= IMPRESORA_TRAZO_MIN, W)
    margen = 16
    disp_w = W - 2 * margen
    esc = min(disp_w / float(alfa.shape[1]), (W * 1.3) / float(alfa.shape[0]))
    nw, nh = max(8, int(round(alfa.shape[1] * esc))), max(8, int(round(alfa.shape[0] * esc)))
    alfa = cv2.resize(alfa, (nw, nh), interpolation=cv2.INTER_AREA if esc < 1.0 else cv2.INTER_LINEAR)
    dib = alfa >= IMPRESORA_TRAZO_MIN                   # True = tinta

    # Lienzo blanco: titulo + dibujo + pie
    lineas_arriba, lineas_abajo = [], []
    if IMPRESORA_TITULO:
        lineas_arriba.append((IMPRESORA_TITULO, 34))
    if IMPRESORA_PIE:
        lineas_abajo.append((IMPRESORA_PIE, 22))
    lineas_abajo.append((datetime.now().strftime('%d/%m/%Y  %H:%M'), 18))
    alto_arriba = sum(px + 12 for _, px in lineas_arriba) + (10 if lineas_arriba else 0)
    alto_abajo = sum(px + 10 for _, px in lineas_abajo) + 14
    H = alto_arriba + nh + 24 + alto_abajo
    pagina = np.zeros((H, W), dtype=bool)
    x0 = (W - nw) // 2
    pagina[alto_arriba:alto_arriba + nh, x0:x0 + nw] = dib

    if Image is not None:
        txt = Image.new('L', (W, H), 255)
        d = ImageDraw.Draw(txt)

        def centrado(texto, y, px):
            f = _fuente_serif(px) or ImageFont.load_default()
            ancho = d.textlength(texto, font=f)
            d.text(((W - ancho) / 2, y), texto, font=f, fill=0)

        y = 6
        for texto, px in lineas_arriba:
            centrado(texto, y, px)
            y += px + 12
        y = alto_arriba + nh + 24
        d.line([(margen, y - 10), (W - margen, y - 10)], fill=0, width=2)       # separador
        for texto, px in lineas_abajo:
            centrado(texto, y, px)
            y += px + 10
        pagina |= (np.array(txt) < 128)
    return pagina


def _a_escpos(bits):
    """Matriz de bits -> bytes ESC/POS (imagen raster GS v 0), en bandas para no desbordar la memoria de la impresora."""
    h, w = bits.shape
    if w % 8:
        bits = np.pad(bits, ((0, 0), (0, 8 - w % 8)))
        w = bits.shape[1]
    wb = w // 8
    emp = np.packbits(bits.astype(np.uint8), axis=1)
    out = bytearray(b'\x1b@')                          # reiniciar
    out += b'\x1ba\x01'                                # centrar
    for y in range(0, h, 96):
        banda = emp[y:y + 96]
        n = banda.shape[0]
        out += b'\x1dv0\x00' + bytes([wb & 255, wb >> 8, n & 255, n >> 8]) + banda.tobytes()
    out += b'\x1bd\x05'                                # avanzar 5 lineas (para poder rasgar el papel)
    if IMPRESORA_CORTAR:
        out += b'\x1dVB\x00'
    return bytes(out)


# --- Protocolo iPrint (SC03h): paquete = 51 78 | opcode | 00 | largo (2 bytes) | datos | CRC8 | FF ---------------------
def _crc8(datos):
    crc = 0
    for x in datos:
        crc ^= x
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _paquete(op, datos=b''):
    return b'\x51\x78' + bytes([op, 0x00]) + len(datos).to_bytes(2, 'little') + datos + bytes([_crc8(datos)]) + b'\xff'


def _a_iprint(bits):
    """Matriz de bits (True = negro) -> bytes del protocolo iPrint. Filas de 48 bytes (384 puntos), bit menos
    significativo primero, 1 = negro."""
    h, w = bits.shape
    if w < 384:
        bits = np.pad(bits, ((0, 0), (0, 384 - w)))
    bits = bits[:, :384]
    filas = np.packbits(bits.astype(np.uint8), axis=1, bitorder='little')
    out = bytearray()
    out += _paquete(0xA3, b'\x00')            # estado
    out += _paquete(0xA4, b'\x33')            # calidad
    out += _paquete(0xAF, b'\x88\x13')        # energia 5000
    out += _paquete(0xBE, b'\x00')            # modo imagen
    out += _paquete(0xBD, b'\x0a')            # velocidad de impresion
    for fila in filas:
        out += _paquete(0xA2, fila.tobytes())  # una fila de la imagen
    out += _paquete(0xBD, b'\x19')            # velocidad de avance
    out += _paquete(0xA1, b'\x30\x00') * 2     # avanzar papel (para poder rasgarlo)
    out += _paquete(0xA3, b'\x00')
    return bytes(out), int(filas.shape[0])


_ble_direccion_cache = ''
UUID_BLE_ESCRITURA = '0000ae01-0000-1000-8000-00805f9b34fb'
UUID_BLE_AVISOS = '0000ae02-0000-1000-8000-00805f9b34fb'


async def _ble_imprimir(datos, n_filas):
    try:
        from bleak import BleakScanner, BleakClient
    except ImportError:
        raise RuntimeError("Falta bleak. Instalalo con:  pip install bleak")
    global _ble_direccion_cache
    dispositivo = None
    vistos = []
    direccion = IMPRESORA_BLE_DIRECCION or _ble_direccion_cache
    if direccion:                                   # direccion ya conocida: conexion rapida, sin buscar entre todos
        dispositivo = await BleakScanner.find_device_by_address(direccion, timeout=6)
    if dispositivo is None and not IMPRESORA_BLE_DIRECCION:
        for d in await BleakScanner.discover(timeout=8):
            if d.name:
                vistos.append(d.name)
            if d.name and d.name.startswith(IMPRESORA_BLE_PREFIJO):
                dispositivo = d
                break
    if dispositivo is None:
        raise RuntimeError(f"No encuentro la impresora '{IMPRESORA_BLE_PREFIJO}...' por Bluetooth. Revisa que este ENCENDIDA, cerca, "
                           f"y SIN conexion con el celular/app iPrint. Dispositivos vistos: {', '.join(vistos) or 'ninguno'}")
    _ble_direccion_cache = dispositivo.address     # la proxima impresion conecta mas rapido
    pausado = [False]

    def al_avisar(_, data):                  # la impresora pide pausa cuando su memoria se llena
        d = bytes(data)
        if d[:4] == b'\x51\x78\xae\x01' and len(d) >= 7:
            pausado[0] = (d[6] == 0x10)

    async with BleakClient(dispositivo, timeout=20) as cli:
        try:
            await cli.start_notify(UUID_BLE_AVISOS, al_avisar)
        except Exception:
            pass
        enviados = 0
        for i in range(0, len(datos), 180):
            t0 = time.time()
            while pausado[0] and time.time() - t0 < 8:
                await asyncio.sleep(0.05)
            await cli.write_gatt_char(UUID_BLE_ESCRITURA, datos[i:i + 180], response=False)
            await asyncio.sleep(0.025)
            enviados += 180
            if enviados % 4096 < 180:
                await asyncio.sleep(0.25)
        await asyncio.sleep(min(40.0, 2.5 + n_filas / 100.0))     # deja que termine de imprimir antes de desconectar


def _listar_impresoras_windows():
    try:
        import win32print
        return [i[2] for i in win32print.EnumPrinters(2 | 4)]
    except Exception:
        return []


def _enviar_a_impresora(datos, n_filas=0):
    modo = IMPRESORA_MODO
    if modo == 'prueba':
        return
    if modo == 'ble':
        for intento in (1, 2):
            try:
                asyncio.run(_ble_imprimir(datos, n_filas))
                return
            except RuntimeError:
                raise
            except Exception as e:
                if intento == 2:
                    raise RuntimeError(f"Fallo la conexion Bluetooth ({e}). Apaga y enciende la impresora y reintenta.")
                time.sleep(1.5)
        return
    if modo == 'windows':
        try:
            import win32print
        except ImportError:
            raise RuntimeError("Falta pywin32. Instalalo con:  pip install pywin32")
        nombre = IMPRESORA_NOMBRE or win32print.GetDefaultPrinter()
        try:
            h = win32print.OpenPrinter(nombre)
        except Exception:
            raise RuntimeError(f"No encuentro la impresora '{nombre}'. Impresoras de Windows: "
                               f"{', '.join(_listar_impresoras_windows()) or 'ninguna'}")
        try:
            win32print.StartDocPrinter(h, 1, ("Paloma", None, "RAW"))
            win32print.StartPagePrinter(h)
            win32print.WritePrinter(h, datos)
            win32print.EndPagePrinter(h)
            win32print.EndDocPrinter(h)
        finally:
            win32print.ClosePrinter(h)
    elif modo == 'serial':
        if serial is None:
            raise RuntimeError("Falta pyserial. Instalalo con:  pip install pyserial")
        try:
            s = serial.Serial(IMPRESORA_COM, IMPRESORA_BAUDIOS, timeout=2, write_timeout=30)
        except Exception as e:
            raise RuntimeError(f"No se pudo abrir {IMPRESORA_COM} ({e}). Revisa que la impresora este encendida, emparejada con ESTE "
                               f"computador y que ninguna otra app (ni el celular) este conectada a ella.")
        with s:
            for i in range(0, len(datos), IMPRESORA_BLOQUE):
                s.write(datos[i:i + IMPRESORA_BLOQUE])
                s.flush()
                time.sleep(IMPRESORA_PAUSA_BLOQUE)
    elif modo == 'usb':
        try:
            import usb.core
            import usb.util
        except ImportError:
            raise RuntimeError("Falta pyusb. Instalalo con:  pip install pyusb  (y el driver libusb con Zadig)")
        dev = usb.core.find(idVendor=IMPRESORA_USB_IDS[0], idProduct=IMPRESORA_USB_IDS[1])
        if dev is None:
            raise RuntimeError(f"No encuentro la impresora USB {IMPRESORA_USB_IDS[0]:04x}:{IMPRESORA_USB_IDS[1]:04x}")
        try:
            dev.set_configuration()
        except Exception:
            pass
        intf = dev.get_active_configuration()[(0, 0)]
        ep = usb.util.find_descriptor(
            intf, custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT)
        if ep is None:
            raise RuntimeError("La impresora USB no tiene salida de datos")
        for i in range(0, len(datos), 4096):
            ep.write(datos[i:i + 4096], timeout=10000)
    else:
        raise RuntimeError(f"IMPRESORA_MODO '{modo}' no valido (windows | serial | usb | prueba)")


def _hilo_impresion():
    """Imprime de a una, en orden, esperando IMPRESORA_ESPERA_SEC entre impresiones."""
    while True:
        png = cola_impresion.get()
        try:
            bits = _imagen_para_imprimir(png)
            if IMPRESORA_GUARDAR_COPIA:
                carpeta = ruta('impresiones')
                os.makedirs(carpeta, exist_ok=True)
                cv2.imwrite(os.path.join(carpeta, 'paloma_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '.png'),
                            np.where(bits, 0, 255).astype(np.uint8))
            if IMPRESORA_MODO == 'ble':
                datos, n_filas = _a_iprint(bits)
                _enviar_a_impresora(datos, n_filas)
            else:
                _enviar_a_impresora(_a_escpos(bits))
            print("🖨️ Paloma impresa." if IMPRESORA_MODO != 'prueba' else "🖨️ (modo prueba) Imagen guardada en 'impresiones'.")
        except Exception as e:
            print(f"❌ No se pudo imprimir: {e}")
        time.sleep(IMPRESORA_ESPERA_SEC)


def encolar_impresion(png_bytes):
    """Devuelve (ok, mensaje). Nunca bloquea: la impresion se hace en segundo plano."""
    if not IMPRESORA_ACTIVA:
        return False, "La impresión no está activada."
    try:
        cola_impresion.put_nowait(png_bytes)
    except queue.Full:
        return False, "Hay muchas palomas esperando para imprimirse. Intenta de nuevo en unos segundos."
    return True, "En cola para imprimir."


def iniciar_impresora():
    if not IMPRESORA_ACTIVA:
        return
    threading.Thread(target=_hilo_impresion, daemon=True).start()
    if IMPRESORA_MODO == 'windows':
        destino = IMPRESORA_NOMBRE or '(la predeterminada de Windows)'
    elif IMPRESORA_MODO == 'ble':
        destino = f"Bluetooth BLE, protocolo iPrint, buscando '{IMPRESORA_BLE_PREFIJO}...'"
    elif IMPRESORA_MODO == 'serial':
        destino = f"{IMPRESORA_COM} a {IMPRESORA_BAUDIOS} baudios"
    elif IMPRESORA_MODO == 'usb':
        destino = f"USB {IMPRESORA_USB_IDS[0]:04x}:{IMPRESORA_USB_IDS[1]:04x}"
    else:
        destino = "MODO PRUEBA (no se envia a ninguna impresora)"
    print(f"✓ Impresión de recompensa activa -> {IMPRESORA_MODO}: {destino}  (tecla I = imprimir una paloma de prueba)")
    if IMPRESORA_MODO == 'windows':
        nombres = _listar_impresoras_windows()
        if nombres:
            print(f"   Impresoras de Windows detectadas: {', '.join(nombres)}")


def imprimir_prueba():
    """Tecla I: imprime una paloma dibujada por codigo para comprobar la impresora."""
    lienzo = np.zeros((540, 960, 4), dtype=np.uint8)
    col = (255, 255, 255, 255)
    cuerpo = np.array([[300, 330], [380, 270], [520, 250], [640, 290], [700, 350], [620, 400], [470, 420], [350, 400]], np.int32)
    cv2.polylines(lienzo, [cuerpo], True, col, 7, cv2.LINE_AA)
    cv2.circle(lienzo, (300, 300), 38, col, 7, cv2.LINE_AA)
    cv2.line(lienzo, (262, 296), (225, 306), col, 7, cv2.LINE_AA)
    cv2.polylines(lienzo, [np.array([[450, 260], [520, 150], [610, 120], [570, 220], [540, 262]], np.int32)], False, col, 7, cv2.LINE_AA)
    ok, png = cv2.imencode('.png', lienzo)
    print("🖨️ Imprimiendo paloma de prueba..." if encolar_impresion(png.tobytes())[0] else "⚠️ No se pudo encolar la prueba.")


def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    except Exception:
        return '127.0.0.1'
    finally:
        s.close()


def iniciar_servidor_flask():
    if Flask is None:
        print("⚠️ Falta Flask. Instálalo con: pip install flask  (sin él no hay interfaz de iPad)")
        return

    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 15 * 1024 * 1024
    logging.getLogger('werkzeug').setLevel(logging.ERROR)

    @app.route('/')
    def index():
        resp = Response(PAGINA_HTML, mimetype='text/html')
        resp.headers['Cache-Control'] = 'no-store'
        return resp

    @app.route('/distancia', methods=['GET', 'POST'])
    def distancia():
        """Recibe la distancia (cm) del ESP32 por Wi-Fi:  GET /distancia?cm=24.5  o  POST con el numero en el cuerpo."""
        if not WIFI_SENSOR_ACTIVO:
            return "desactivado", 403
        try:
            crudo = request.args.get('cm') or (request.get_data(as_text=True) or '').strip()
            m = RE_NUMERO.search(crudo)
            if not m:
                return "falta cm", 400
            registrar_distancia_wifi(float(m.group()))
            return "ok", 200
        except Exception:
            return "error", 400

    @app.route('/upload', methods=['POST'])
    def upload():
        try:
            if request.is_json:
                data_url = (request.get_json(silent=True) or {}).get('image', '')
                datos = base64.b64decode(data_url.split(',', 1)[-1])
            else:
                datos = request.get_data()
            if not datos:
                return jsonify(ok=False, error="No llegó ninguna imagen."), 400

            dibujo = preparar_dibujo(datos)
            if dibujo is None:
                return jsonify(ok=False, error="El lienzo está vacío. ¡Dibuja una paloma primero!"), 400

            with lock_dibujos:
                dibujos_overlay.append(dibujo)
                total = len(dibujos_overlay)
            print(f"🕊️ Paloma recibida desde el iPad: {dibujo['w']}x{dibujo['h']} px en ({dibujo['x']},{dibujo['y']}) -> {total} en pantalla, desaparece en {DURACION_DIBUJO_SEC:.0f} s")
            if IMPRESORA_ACTIVA:                       # impresion AUTOMATICA: cada paloma enviada se imprime de inmediato
                imp_ok, imp_msg = encolar_impresion(datos)
                if not imp_ok:
                    print(f"⚠️ Paloma proyectada pero no impresa: {imp_msg}")
                return jsonify(ok=True, total=total, impresion=imp_ok, mensaje=None if imp_ok else imp_msg)
            return jsonify(ok=True, total=total)
        except Exception as e:
            print(f"⚠️ Error en /upload: {e}")
            return jsonify(ok=False, error="No se pudo procesar el dibujo."), 400

    def servir():
        try:
            app.run(host=FLASK_HOST, port=FLASK_PUERTO, threaded=True, debug=False, use_reloader=False)
        except Exception as e:
            print(f"⚠️ No se pudo iniciar Flask en el puerto {FLASK_PUERTO}: {e}")

    threading.Thread(target=servir, daemon=True).start()
    print(f"✓ Servidor iPad activo -> abre en Safari: http://{ip_local()}:{FLASK_PUERTO}/")
    if WIFI_SENSOR_ACTIVO:
        print(f"✓ Sensor por Wi-Fi: el ESP32 debe enviar a  http://{ip_local()}:{FLASK_PUERTO}/distancia?cm=NUMERO")


iniciar_impresora()
iniciar_servidor_flask()

# ==============================================================================
# 3. ANALISIS CUADRO POR CUADRO DE LOS VIDEOS (YOLO + SILUETA + CAMARA + ESTADOS)
# ==============================================================================
# <<ANALISIS_INICIO>>
modo_debug = False

_model = None


def obtener_modelo():
    """Carga YOLO solo si hace falta analizar algun video (si todo esta en cache, no se carga)."""
    global _model
    if _model is None:
        from ultralytics import YOLO
        try:
            _model = YOLO(MODELO)
            nombre = MODELO
        except Exception as e:
            print(f"⚠️ No se pudo cargar {MODELO} ({e}); se usa yolov8n.pt")
            _model = YOLO('yolov8n.pt')
            nombre = 'yolov8n.pt'
        print(f"✓ Modelo cargado: {nombre} (imgsz={IMGSZ_ANALISIS}, conf={CONF_ANALISIS})")
    return _model


# --- Utilidades geometricas -----------------------------------------------------
def _centroide(poly):
    m = cv2.moments(poly.astype(np.float32))
    if m['m00'] > 1e-3:
        return np.array([m['m10'] / m['m00'], m['m01'] / m['m00']], dtype=np.float32)
    return poly.mean(axis=0).astype(np.float32)


def _iou_forma(p1, c1, p2, c2):
    """IoU de dos siluetas alineadas por centroide: mide solo el CAMBIO DE FORMA (no la traslacion)."""
    a = p1 - c1
    b = p2 - c2
    todo = np.vstack([a, b])
    mn = todo.min(axis=0)
    mx = todo.max(axis=0)
    w = int(mx[0] - mn[0]) + 3
    h = int(mx[1] - mn[1]) + 3
    esc = min(1.0, 96.0 / max(w, h, 1))
    W, H = max(3, int(w * esc)), max(3, int(h * esc))
    m1 = np.zeros((H, W), np.uint8)
    m2 = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m1, [((a - mn + 1) * esc).astype(np.int32)], 1)
    cv2.fillPoly(m2, [((b - mn + 1) * esc).astype(np.int32)], 1)
    union = int(np.count_nonzero(m1 | m2))
    if union == 0:
        return 1.0
    return float(np.count_nonzero(m1 & m2)) / union


def _poly_de_caja(x1, y1, x2, y2):
    return np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)


def _silueta_desde_caja(frame, bb):
    """Silueta de la paloma dentro de la caja de YOLO: pixeles cuyo color se aleja del fondo
    (mediana del anillo alrededor de la caja). Devuelve un poligono (casco convexo) o None."""
    x1, y1, x2, y2 = [int(v) for v in bb]
    pad = int(0.25 * max(x2 - x1, y2 - y1)) + 4
    X1, Y1 = max(0, x1 - pad), max(0, y1 - pad)
    X2, Y2 = min(frame.shape[1], x2 + pad), min(frame.shape[0], y2 + pad)
    roi = frame[Y1:Y2, X1:X2]
    if roi.size == 0:
        return None
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = lab.shape[:2]
    ix1, iy1 = max(0, x1 - X1), max(0, y1 - Y1)
    ix2, iy2 = min(w, x2 - X1), min(h, y2 - Y1)
    if ix2 - ix1 < 4 or iy2 - iy1 < 4:
        return None
    anillo = np.ones((h, w), bool)
    anillo[iy1:iy2, ix1:ix2] = False
    if anillo.sum() < 20:
        return None
    fondo = np.median(lab[anillo], axis=0)
    d = np.linalg.norm(lab - fondo, axis=2)
    umbral = max(UMBRAL_COLOR_SILUETA, float(np.percentile(d[anillo], 95)) * 1.2)
    m = np.zeros((h, w), np.uint8)
    m[iy1:iy2, ix1:ix2] = (d[iy1:iy2, ix1:ix2] > umbral).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < 0.25 * (x2 - x1) * (y2 - y1):
        return None
    hull = cv2.convexHull(c)[:, 0, :].astype(np.float32) + np.array([X1, Y1], dtype=np.float32)
    return hull if len(hull) >= 3 else None


def _energia_interna(gray_prev, gray, c_prev, c, poly, w, h):
    """Fraccion de la silueta que SIGUE cambiando de brillo despues de alinear el cuadro anterior con el
    actual (busqueda de la mejor traslacion de +-4 px). Caminar o picotear es casi un movimiento rigido:
    al alinear, el cambio es minimo. Alas batiendo cambian de forma y NO se pueden alinear -> alta."""
    W = int(min(w + 12, 260))
    H = int(min(h + 12, 260))
    if W < 12 or H < 12:
        return 0.0
    S = 4
    prev_big = cv2.getRectSubPix(gray_prev, (W + 2 * S, H + 2 * S), (float(c_prev[0]), float(c_prev[1])))
    cur = cv2.getRectSubPix(gray, (W, H), (float(c[0]), float(c[1])))
    mapa = cv2.matchTemplate(prev_big, cur, cv2.TM_SQDIFF)
    _mn, _mx, (lx, ly), _ = cv2.minMaxLoc(mapa)
    alineado = prev_big[ly:ly + H, lx:lx + W]
    d = cv2.absdiff(alineado, cur)
    m = np.zeros((H, W), np.uint8)
    pts = np.round(poly - c + np.array([W / 2.0, H / 2.0], dtype=np.float32)).astype(np.int32)
    cv2.fillPoly(m, [pts], 255)
    m = cv2.erode(m, np.ones((3, 3), np.uint8), iterations=2)
    n = cv2.countNonZero(m)
    if n < 12:
        return 0.0
    return float(np.count_nonzero((d > UMBRAL_DIFF_ENERGIA) & (m > 0))) / n


def _movimiento_camara(prev_small, small, cajas_prev):
    """Transformacion afin (rotacion+escala+traslacion) del FONDO entre dos cuadros, en coordenadas
    de 1280x720. Se ignoran las palomas al medirla."""
    ident = np.array([[1, 0, 0], [0, 1, 0]], dtype=np.float32)
    sh, sw = small.shape[:2]
    k = ANCHO_VIDEO / float(sw)
    mask = np.full((sh, sw), 255, np.uint8)
    for bx in cajas_prev:
        x1, y1, x2, y2 = (np.asarray(bx) / k).astype(int)
        cv2.rectangle(mask, (x1 - 6, y1 - 6), (x2 + 6, y2 + 6), 0, -1)
    pts = cv2.goodFeaturesToTrack(prev_small, 250, 0.01, 10, mask=mask)
    if pts is None or len(pts) < 12:
        return ident
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_small, small, pts, None, winSize=(21, 21), maxLevel=3)
    if nxt is None:
        return ident
    ok = st.ravel() == 1
    if ok.sum() < 10:
        return ident
    M, _inl = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if M is None:
        return ident
    M = M.astype(np.float32)
    M[:, 2] *= k
    return M


def _iou_matriz(a, b):
    """IoU entre cada caja de 'a' (Nx4) y cada caja de 'b' (Mx4)."""
    iw = np.maximum(0.0, np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]))
    ih = np.maximum(0.0, np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]))
    inter = iw * ih
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + ab[None, :] - inter, 1e-6)


class SeguidorAves:
    """Seguimiento propio en lugar de ByteTrack. Asocia cada deteccion con un ave por DISTANCIA medida en
    tamanos de ave (no por solapamiento de cajas, que falla con aves rapidas), prediciendo donde deberia estar
    con su velocidad propia y el movimiento de la camara. Una paloma que deja de detectarse unos cuadros
    (borrosa, alas abiertas) se sigue 'a ciegas' y recupera su mismo numero al reaparecer."""

    def __init__(self):
        self.tracks = {}
        self.sig = 0

    def actualizar(self, cajas, confs, M):
        """cajas: Nx4 (xyxy), confs: N, M: afin de la camara (2x3) del cuadro anterior al actual.
        Devuelve una lista de N ids (None = deteccion de baja confianza que no arranca un track)."""
        n = len(cajas)
        ids = [None] * n
        cajas = np.asarray(cajas, np.float32).reshape(-1, 4)
        confs = np.asarray(confs, np.float32).reshape(-1)
        tids = list(self.tracks.keys())

        # 1) Prediccion: la camara mueve a todos; ademas cada ave sigue con su velocidad propia
        for tid in tids:
            tr = self.tracks[tid]
            tr['c_ant'] = tr['c'].copy()
            tr['pred'] = (M[:, :2] @ tr['c'] + M[:, 2] + tr['vel']).astype(np.float32)

        asignado_t, asignado_d = set(), set()
        if n > 0 and tids:
            cd = np.stack([(cajas[:, 0] + cajas[:, 2]) / 2, (cajas[:, 1] + cajas[:, 3]) / 2], axis=1)
            sd = np.sqrt(np.maximum((cajas[:, 2] - cajas[:, 0]) * (cajas[:, 3] - cajas[:, 1]), 1.0))
            pred = np.stack([self.tracks[k]['pred'] for k in tids])
            st = np.array([self.tracks[k]['size'] for k in tids], np.float32)
            perd = np.array([self.tracks[k]['perd'] for k in tids], np.float32)
            cajas_pred = np.stack([self.tracks[k]['box'] + np.tile(self.tracks[k]['pred'] - self.tracks[k]['c_ant'], 2)
                                   for k in tids]).astype(np.float32)

            dist = np.linalg.norm(pred[:, None, :] - cd[None, :, :], axis=2)
            dn = dist / np.maximum(np.maximum(st[:, None], sd[None, :]), 8.0)
            razon = (sd[None, :] ** 2) / np.maximum(st[:, None] ** 2, 1.0)
            iou = _iou_matriz(cajas_pred, cajas)
            gate = (dn <= (GATE_BASE + GATE_PERDIDO * perd)[:, None]) & (razon > 0.2) & (razon < 5.0)
            costo = dn - 0.8 * iou + 0.25 * (1.0 - confs[None, :])
            costo = np.where(gate, costo, 1e6)

            try:
                from scipy.optimize import linear_sum_assignment
                fi, ci = linear_sum_assignment(costo)
            except ImportError:
                # Sin scipy: asignacion voraz (la pareja de menor costo primero). Funciona casi igual de bien.
                fi, ci, usados_i, usados_j = [], [], set(), set()
                for k in np.argsort(costo, axis=None):
                    i, j = divmod(int(k), costo.shape[1])
                    if costo[i, j] >= 1e5:
                        break
                    if i in usados_i or j in usados_j:
                        continue
                    usados_i.add(i); usados_j.add(j); fi.append(i); ci.append(j)
            for i, j in zip(fi, ci):
                if costo[i, j] >= 1e5:
                    continue
                tid = tids[i]
                tr = self.tracks[tid]
                cen = cd[j].astype(np.float32)
                if tr['perd'] == 0:
                    resid = cen - (M[:, :2] @ tr['c_ant'] + M[:, 2])           # desplazamiento PROPIO en este cuadro
                    tr['vel'] = (resid if tr['hits'] <= 1 else 0.5 * tr['vel'] + 0.5 * resid).astype(np.float32)
                else:
                    tr['vel'] = (0.7 * tr['vel']).astype(np.float32)
                tr['c'] = cen
                tr['size'] = float(sd[j])
                tr['box'] = cajas[j].copy()
                tr['perd'] = 0
                tr['hits'] += 1
                ids[j] = tid
                asignado_t.add(tid)
                asignado_d.add(j)

        # 2) Aves sin deteccion este cuadro: se siguen a ciegas con la prediccion
        for tid in tids:
            if tid in asignado_t:
                continue
            tr = self.tracks[tid]
            tr['perd'] += 1
            tr['box'] = (tr['box'] + np.tile(tr['pred'] - tr['c_ant'], 2)).astype(np.float32)
            tr['c'] = tr['pred']
            tr['vel'] = (0.9 * tr['vel']).astype(np.float32)
            if tr['perd'] > MAX_PERDIDO_FRAMES:
                del self.tracks[tid]

        # 3) Detecciones sin ave: arrancan un track nuevo si tienen confianza suficiente
        for j in range(n):
            if j in asignado_d or confs[j] < CONF_NUEVA:
                continue
            self.sig += 1
            bx = cajas[j].copy()
            self.tracks[self.sig] = {
                'c': np.array([(bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2], np.float32),
                'c_ant': np.zeros(2, np.float32), 'pred': np.zeros(2, np.float32),
                'vel': np.zeros(2, np.float32), 'box': bx,
                'size': float(np.sqrt(max((bx[2] - bx[0]) * (bx[3] - bx[1]), 1.0))),
                'perd': 0, 'hits': 1}
            ids[j] = self.sig
        return ids


def _filtrar_detecciones(res):
    """Cajas y confianzas utiles de un resultado de YOLO: 'bird' con la confianza baja de CONF_ANALISIS,
    las clases extra (kite/airplane) con CONF_EXTRA, y descartando cajas imposiblemente grandes."""
    b = res.boxes
    if b is None or len(b) == 0:
        return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
    xyxy = b.xyxy.cpu().numpy().astype(np.float32)
    conf = b.conf.cpu().numpy().astype(np.float32)
    cls = b.cls.cpu().numpy().astype(int)
    area = (xyxy[:, 2] - xyxy[:, 0]) * (xyxy[:, 3] - xyxy[:, 1])
    ok = area <= AREA_MAX_FRAC * ANCHO_VIDEO * ALTO_VIDEO
    ok &= np.where(cls == CLASE_PALOMA, conf >= CONF_ANALISIS, conf >= CONF_EXTRA)
    return xyxy[ok], conf[ok]


def analizar_video(ruta_v, progreso_cb=None):
    """Analiza el video COMPLETO, cuadro por cuadro. Devuelve los datos crudos (se guardan en cache)."""
    model = obtener_modelo()
    cap = cv2.VideoCapture(ruta_v)
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ident = np.array([[1, 0, 0], [0, 1, 0]], dtype=np.float32)

    dets_frames, camaras = [], []
    prev, prev_gray, prev_small = {}, None, None
    seguidor = SeguidorAves()
    memoria = {}      # aves no detectadas hace unos cuadros: posicion llevada con el movimiento de la camara
    idx = 0
    t0 = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame.shape[1] != ANCHO_VIDEO or frame.shape[0] != ALTO_VIDEO:
            frame = cv2.resize(frame, (ANCHO_VIDEO, ALTO_VIDEO), interpolation=cv2.INTER_LINEAR)

        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        small = cv2.resize(gray, (640, 360), interpolation=cv2.INTER_AREA)
        M = ident
        if prev_small is not None:
            M = _movimiento_camara(prev_small, small, [p['box'] for p in prev.values()])

        for m in memoria.values():
            m['c'] = (M[:, :2] @ m['c'] + M[:, 2]).astype(np.float32)
            m['n'] += 1

        res = model.predict(frame, imgsz=IMGSZ_ANALISIS, conf=CONF_ANALISIS, iou=IOU_NMS,
                            classes=[CLASE_PALOMA] + list(CLASES_EXTRA), agnostic_nms=True, verbose=False)[0]
        xyxy, confs = _filtrar_detecciones(res)
        ids = seguidor.actualizar(xyxy, confs, M)

        actuales, lista = {}, []
        if len(xyxy) > 0:
            for bb, tid, cf in zip(xyxy, ids, confs):
                if tid is None or tid in actuales:
                    continue
                poly = _silueta_desde_caja(frame, bb)
                if poly is None:
                    poly = _poly_de_caja(*bb)
                poly = poly.astype(np.float32)
                poly[:, 0] = np.clip(poly[:, 0], 0, ANCHO_VIDEO - 1)
                poly[:, 1] = np.clip(poly[:, 1], 0, ALTO_VIDEO - 1)
                mn, mx = poly.min(axis=0), poly.max(axis=0)
                w, h = float(mx[0] - mn[0]), float(mx[1] - mn[1])
                if w < 6 or h < 6:
                    continue
                c = _centroide(poly)
                caja = np.array([mn[0], mn[1], mx[0], mx[1]], dtype=np.float32)

                forma, energia = 0.0, 0.0
                resid = np.zeros(2, np.float32)
                p = prev.get(tid)
                if p is not None and prev_gray is not None:
                    prevista = M[:, :2] @ p['c'] + M[:, 2]          # donde estaria si solo se moviera la camara
                    resid = (c - prevista).astype(np.float32)         # movimiento PROPIO del ave (px/cuadro)
                    forma = 1.0 - _iou_forma(p['poly'], p['c'], poly, c)
                    energia = _energia_interna(prev_gray, gray, p['c'], c, poly, w, h)
                elif tid in memoria:
                    # reaparece tras unos cuadros sin deteccion: velocidad propia = desplazamiento / cuadros transcurridos
                    resid = ((c - memoria[tid]['c']) / float(memoria[tid]['n'])).astype(np.float32)

                actuales[tid] = {'c': c, 'poly': poly, 'box': caja}
                lista.append({'id': int(tid), 'poly': poly, 'box': caja, 'c': c, 'conf': float(cf),
                              'forma': float(forma), 'energia': float(energia), 'resid': resid})

        for tid in actuales:
            memoria.pop(tid, None)
        for tid, p in prev.items():
            if tid not in actuales:
                memoria[tid] = {'c': p['c'].copy(), 'n': 0}
        for tid in [k for k, m in memoria.items() if m['n'] > GAP_MAX_FRAMES + 1]:
            del memoria[tid]

        dets_frames.append(lista)
        camaras.append(M)
        prev, prev_gray, prev_small = actuales, gray, small
        idx += 1
        if progreso_cb is not None and (idx % 3 == 0 or idx == total):
            vel = idx / max(time.time() - t0, 1e-6)
            progreso_cb(idx, total, vel)

    cap.release()
    return {'fps': float(fps), 'n': idx, 'dets': dets_frames, 'camaras': camaras}


# --- Post-proceso: tracks limpios, estados por ave, estado global por cuadro ---------------------
def _rolling(a, half, fn):
    n = len(a)
    out = np.zeros(n, dtype=np.float32)
    for i in range(n):
        out[i] = fn(a[max(0, i - half): i + half + 1])
    return out


def _amplitud(serie, half):
    """Oscilacion relativa robusta (percentil 90 - percentil 10)/mediana en ventana centrada.
    Ignora cuadros sueltos con ruido de segmentacion."""
    serie = np.asarray(serie, dtype=np.float32)
    out = np.zeros(len(serie), np.float32)
    for i in range(len(serie)):
        v = serie[max(0, i - half): i + half + 1]
        m = float(np.median(v))
        out[i] = (float(np.percentile(v, 90)) - float(np.percentile(v, 10))) / m if m > 1e-6 else 0.0
    return out


def _suavizar(a, k):
    if k <= 1 or len(a) < 3:
        return a
    k = min(k, len(a) if len(a) % 2 == 1 else len(a) - 1)
    if k <= 1:
        return a
    p = k // 2
    ap = np.pad(a, (p, p), mode='edge')
    return np.convolve(ap, np.ones(k, dtype=np.float32) / k, mode='valid')


def _filtrar_tramos(est, min_run):   # min_run: int o dict {estado: cuadros}
    """Elimina estados que duran menos de 'min_run' cuadros (los absorbe el tramo vecino)."""
    est = list(est)
    cambio = True
    while cambio:
        cambio = False
        runs, i = [], 0
        while i < len(est):
            j = i
            while j < len(est) and est[j] == est[i]:
                j += 1
            runs.append((i, j, est[i]))
            i = j
        if len(runs) <= 1:
            break
        for k, (i, j, s) in enumerate(runs):
            minimo = min_run.get(s, 5) if isinstance(min_run, dict) else min_run
            if (j - i) < minimo:
                ns = runs[k - 1][2] if k > 0 else runs[k + 1][2]
                for t in range(i, j):
                    est[t] = ns
                cambio = True
                break
    return est


def _calcular_segmento(tid, seg, fps):
    """FASE 1: geometria, velocidad y PUNTAJE DE ALETEO por cuadro de un track. No decide estados todavia."""
    if len(seg) < MIN_VIDA_FRAMES:
        return None
    if max(s[1].get('conf', 1.0) for s in seg) < CONF_SEGURA and len(seg) < MIN_VIDA_BAJA_CONF:
        return None                       # deteccion suelta de baja confianza: ruido, no una paloma
    real = np.array([s[0] for s in seg])
    f0, f1 = int(real[0]), int(real[-1])
    fr = np.arange(f0, f1 + 1)
    L = len(fr)

    recs = [s[1] for s in seg]
    cs = np.array([r['c'] for r in recs], dtype=np.float32)
    bx = np.array([r['box'] for r in recs], dtype=np.float32)
    rs = np.array([r['resid'] for r in recs], dtype=np.float32)

    cx = np.interp(fr, real, cs[:, 0])
    cy = np.interp(fr, real, cs[:, 1])
    box_raw = np.stack([np.interp(fr, real, bx[:, k]) for k in range(4)], axis=1)
    resid = np.stack([np.interp(fr, real, rs[:, k]) for k in range(2)], axis=1)

    forma = np.zeros(L, np.float32)
    energia = np.zeros(L, np.float32)
    idx_real = real - f0
    forma[idx_real] = [r['forma'] for r in recs]
    energia[idx_real] = [r['energia'] for r in recs]

    # Poligono por cuadro: el real, o el ultimo real desplazado (cuadros interpolados)
    polys = [None] * L
    ult = None
    mapa = {int(f): r for f, r in zip(real, recs)}
    for i, f in enumerate(fr):
        r = mapa.get(int(f))
        if r is not None:
            polys[i] = r['poly']
            ult = (r['poly'], r['c'])
        else:
            polys[i] = ult[0] + (np.array([cx[i], cy[i]], dtype=np.float32) - ult[1])

    # Caja suavizada con ventana CENTRADA (sin retraso, posible por ser offline)
    box = np.stack([_suavizar(box_raw[:, k], VENTANA_CAJA) for k in range(4)], axis=1)
    centro_raw = np.stack([(box_raw[:, 0] + box_raw[:, 2]) / 2, (box_raw[:, 1] + box_raw[:, 3]) / 2], axis=1)
    centro_sua = np.stack([(box[:, 0] + box[:, 2]) / 2, (box[:, 1] + box[:, 3]) / 2], axis=1)
    desplaz = centro_sua - centro_raw

    # Recuadro VISIBLE: centro suave + tamano suave + proporcion casi constante (no se deforma al abrir/cerrar alas)
    box_vis = box
    if CAJA_ESTABLE:
        w_r = np.maximum(box_raw[:, 2] - box_raw[:, 0], 4.0)
        h_r = np.maximum(box_raw[:, 3] - box_raw[:, 1], 4.0)
        tam = _suavizar(_rolling(np.sqrt(w_r * h_r), 7, np.median), CAJA_VENT_TAMANO)
        prop = np.clip(w_r / h_r, CAJA_PROPORCION_MIN, CAJA_PROPORCION_MAX)
        prop = np.clip(_suavizar(_rolling(prop, 15, np.median), CAJA_VENT_FORMA), CAJA_PROPORCION_MIN, CAJA_PROPORCION_MAX)
        tam = tam * CAJA_MARGEN
        ww = tam * np.sqrt(prop)
        hh = tam / np.sqrt(prop)
        cxs = _suavizar(centro_sua[:, 0], 5)
        cys = _suavizar(centro_sua[:, 1], 5)
        box_vis = np.stack([cxs - ww / 2, cys - hh / 2, cxs + ww / 2, cys + hh / 2], axis=1)
        box_vis[:, [0, 2]] = np.clip(box_vis[:, [0, 2]], 0, ANCHO_VIDEO - 1)
        box_vis[:, [1, 3]] = np.clip(box_vis[:, [1, 3]], 0, ALTO_VIDEO - 1)

    # Velocidad propia: desplazamiento NETO en la ventana (el ruido se cancela, el movimiento real se acumula)
    escala = np.sqrt(np.maximum((box[:, 2] - box[:, 0]) * (box[:, 3] - box[:, 1]), 1.0))
    vel = np.zeros(L, np.float32)
    for i in range(L):
        a, b = max(0, i - MEDIA_VENTANA_VEL), min(L, i + MEDIA_VENTANA_VEL + 1)
        n_pasos = max(1, b - a - 1)
        disp = resid[a + 1:b].sum(axis=0) if b - a > 1 else np.zeros(2)
        vel[i] = float(np.hypot(disp[0], disp[1])) / (n_pasos / fps) / escala[i]

    # Oscilacion del tamano de la silueta (alas abriendo/cerrando); caminar casi no la tiene
    area = np.array([max(cv2.contourArea(p.astype(np.float32)), 1.0) for p in polys], dtype=np.float32)
    ancho = np.maximum(box_raw[:, 2] - box_raw[:, 0], 1.0)
    alto_b = np.maximum(box_raw[:, 3] - box_raw[:, 1], 1.0)
    amp = np.maximum(_amplitud(area, MEDIA_VENTANA_FORMA),
                     np.maximum(_amplitud(ancho, MEDIA_VENTANA_FORMA), _amplitud(alto_b, MEDIA_VENTANA_FORMA)))

    # Evidencia de ALAS (continua): promedio de tres senales independientes. 1.0 = nivel tipico de un aleteo
    forma_m = _rolling(forma, MEDIA_VENTANA_FORMA, np.mean)
    energia_m = _rolling(energia, MEDIA_VENTANA_FORMA, np.mean)
    alas = (forma_m / REF_FORMA + energia_m / REF_ENERGIA + amp / REF_AMP) / 3.0
    sost = _rolling(vel, MEDIA_VENTANA_VEL, np.min)          # velocidad que se mantiene en toda la ventana

    return {'tid': tid, 'fr': fr, 'polys': polys, 'desplaz': desplaz, 'box': box, 'box_vis': box_vis,
            'vel': vel, 'forma': forma, 'energia': energia, 'amp': amp, 'alas': alas, 'sost': sost}


def _finalizar_segmento(s, t_alas, t_vel, por_frame):
    """FASE 2: con los umbrales del video decide 'vuelo' (ALETEANDO) o 'camina' (CAMINANDO) y guarda por cuadro."""
    L = len(s['fr'])
    alas, sost = s['alas'], s['sost']
    paso = (sost >= V_CAMINA) & (sost < V_PASO_MAX)            # a velocidad de paso se exige mas evidencia
    ok_alas = np.where(paso, alas >= t_alas * PASO_REFUERZO, alas >= t_alas)
    vuelo = ok_alas | (sost >= t_vel)                           # alas evidentes, o desplazamiento muy rapido sostenido
    est = ['vuelo' if vuelo[i] else 'camina' for i in range(L)]
    est = _filtrar_tramos(est, MIN_TRAMO_FRAMES)
    box = s['box_vis']
    for i, f in enumerate(s['fr']):
        poly = np.round(s['polys'][i] + s['desplaz'][i]).astype(np.int32)
        por_frame[int(f)].append({
            'id': int(s['tid']),
            'poly': poly,
            'box': (int(box[i, 0]), int(box[i, 1]), int(box[i, 2]), int(box[i, 3])),
            'estado': est[i],
            'vel': float(s['vel'][i]),
            'forma': float(s['forma'][i]),
            'energia': float(s['energia'][i]),
            'amp': float(s['amp'][i]),
            'punt': float(alas[i]),
        })


def _numerar_palomas(por_frame):
    """Asigna 'num' a cada ave de cada cuadro: 1, 2, 3... Cada paloma conserva su numero mientras
    el tracker la siga; el numero se libera cuando desaparece y lo reutiliza la siguiente que llegue."""
    num_de = {}
    for lista in por_frame:
        ids_ahora = {a['id'] for a in lista}
        for tid in list(num_de):
            if tid not in ids_ahora:
                del num_de[tid]
        usados = set(num_de.values())
        for a in sorted(lista, key=lambda a: a['box'][0]):
            if a['id'] not in num_de:
                n = 1
                while n in usados:
                    n += 1
                num_de[a['id']] = n
                usados.add(n)
            a['num'] = num_de[a['id']]


def construir_datos(raw):
    """Convierte los datos crudos en: lista por cuadro de aves + estado global por cuadro (para el audio)."""
    n, fps = raw['n'], raw['fps']
    por_frame = [[] for _ in range(n)]

    por_id = defaultdict(list)
    for f, lst in enumerate(raw['dets']):
        for r in lst:
            por_id[r['id']].append((f, r))

    segs = []
    for tid, items in por_id.items():
        items.sort(key=lambda x: x[0])
        seg = [items[0]]
        for it in items[1:]:
            if it[0] - seg[-1][0] <= GAP_MAX_FRAMES + 1:
                seg.append(it)
            else:
                r = _calcular_segmento(tid, seg, fps)
                if r is not None:
                    segs.append(r)
                seg = [it]
        r = _calcular_segmento(tid, seg, fps)
        if r is not None:
            segs.append(r)

    # Umbrales de ESTE video. Linea base de "caminar": la evidencia de alas de las aves que casi no se desplazan
    # (su ruido normal). ALETEANDO exige superarla claramente (Z_ALETEO desviaciones) y ademas el nivel minimo ALAS_MIN.
    if segs:
        alas_todo = np.concatenate([s['alas'] for s in segs])
        sost_todo = np.concatenate([s['sost'] for s in segs])
        base = alas_todo[sost_todo < V_CAMINA_MAX]
        med, mad_ef = 0.0, 0.0
        t_alas = ALAS_MIN
        if len(base) >= 20:
            med = float(np.median(base))
            mad = 1.4826 * float(np.median(np.abs(base - med)))
            mad_ef = max(mad, 0.15 * max(med, 0.2), 0.08)
            t_alas = max(ALAS_MIN, med + Z_ALETEO * mad_ef)
        t_alas *= UMBRAL_ESCALA
        t_vel = V_VUELO_ABS * UMBRAL_ESCALA
        print(f"   aleteo: caminar normal = {med:.2f} (±{mad_ef:.2f}) | umbral de alas {t_alas:.2f} | "
              f"vuelo por velocidad desde {t_vel:.1f} largos/s | sensibilidad x{UMBRAL_ESCALA:.2f}")
    else:
        t_alas, t_vel = float('inf'), float('inf')
    for s in segs:
        _finalizar_segmento(s, t_alas, t_vel, por_frame)

    # Numero visible de cada paloma ("Paloma 1", "Paloma 2", ...)
    _numerar_palomas(por_frame)

    hay_ave = np.array([len(lst) > 0 for lst in por_frame], dtype=np.float32)
    vuelo = np.array([any(a['estado'] == 'vuelo' for a in lst) for lst in por_frame], dtype=np.float32)
    vuelo_h = np.convolve(vuelo, np.ones(2 * HOLD_VUELO_FRAMES + 1), mode='same') > 0
    camina_h = np.convolve(hay_ave, np.ones(2 * HOLD_CAMINA_FRAMES + 1), mode='same') > 0
    # Si alguna paloma aletea -> 'vuelo'; si hay palomas pero ninguna aletea -> 'camina'; sin palomas -> silencio
    estado_global = ['vuelo' if vuelo_h[f] else ('camina' if camina_h[f] else 'silencio') for f in range(n)]
    return por_frame, estado_global


def _pct_aleteo(est_f):
    return 100.0 * sum(1 for e in est_f if e == 'vuelo') / max(1, len(est_f))


def _conteo_video(por_frame):
    """(maximo simultaneo, promedio por cuadro, palomas distintas) de un video."""
    c = [len(l) for l in por_frame]
    ids = {a['id'] for l in por_frame for a in l}
    return (max(c) if c else 0), (float(np.mean(c)) if c else 0.0), len(ids)
def _acumulado_ids(por_frame, modo='numero'):
    """Por cuadro: cuantas palomas lleva contadas el video hasta ese cuadro (para el contador que se va llenando).
    'numero'   = el numero mas alto que se ha visto en los recuadros ("Paloma N") hasta ahora (por defecto)
    'distintas' = palomas distintas vistas hasta ahora | 'maximo' = maximo simultaneo hasta ahora."""
    out = np.zeros(len(por_frame), np.int32)
    vistos, mx = set(), 0
    for f, lista in enumerate(por_frame):
        if modo == 'numero':
            mx = max([mx] + [int(a.get('num', 0)) for a in lista])
            out[f] = mx
        elif modo == 'maximo':
            mx = max(mx, len(lista))
            out[f] = mx
        else:
            for a in lista:
                vistos.add(a['id'])
            out[f] = len(vistos)
    return out
# <<ANALISIS_FIN>>


# --- Cache en disco --------------------------------------------------------------------------------
def _firma_video(ruta_v):
    st = os.stat(ruta_v)
    return {'ver': VERSION_CACHE, 'size': st.st_size, 'mtime': int(st.st_mtime),
            'modelo': MODELO, 'imgsz': IMGSZ_ANALISIS, 'conf': CONF_ANALISIS, 'iou': IOU_NMS, 'extra': CLASES_EXTRA, 'nueva': CONF_NUEVA,
            'color': UMBRAL_COLOR_SILUETA, 'diff': UMBRAL_DIFF_ENERGIA}


def cargar_o_analizar(nombre, progreso_cb):
    ruta_v = ruta(nombre)
    ruta_c = ruta_v + '.tracking.pkl'
    firma = _firma_video(ruta_v)
    if os.path.exists(ruta_c):
        try:
            with open(ruta_c, 'rb') as f:
                guardado = pickle.load(f)
            if guardado.get('firma') == firma:
                print(f"✓ {nombre}: analisis cargado desde cache ({guardado['raw']['n']} cuadros)")
                return guardado['raw']
        except Exception as e:
            print(f"⚠️ Cache de {nombre} ilegible ({e}); se analiza de nuevo.")
    print(f"🔎 Analizando {nombre} cuadro por cuadro (solo la primera vez)...")
    t0 = time.time()
    raw = analizar_video(ruta_v, progreso_cb)
    try:
        with open(ruta_c, 'wb') as f:
            pickle.dump({'firma': firma, 'raw': raw}, f, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as e:
        print(f"⚠️ No se pudo guardar el cache de {nombre}: {e}")
    print(f"✓ {nombre}: {raw['n']} cuadros analizados en {time.time() - t0:.0f} s")
    return raw


# ==============================================================================
# 4. RENDER VISUAL, CURVA SMOOTHERSTEP Y LECTURA DE FRAMES
# ==============================================================================
def smootherstep(t):
    t = float(np.clip(t, 0.0, 1.0))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


COLOR_CELESTE = (250, 200, 100)   # BGR: celeste claro (el mismo marco para ALETEANDO y CAMINANDO)
_COLOR_ESTADO = {'vuelo': COLOR_CELESTE, 'camina': COLOR_CELESTE}


def _esquinas(img, x1, y1, x2, y2, color, grosor):
    l = max(6, int(min(x2 - x1, y2 - y1) * 0.30))
    for px, py, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        cv2.line(img, (px, py), (px + dx * l, py), color, grosor, cv2.LINE_AA)
        cv2.line(img, (px, py), (px, py + dy * l), color, grosor, cv2.LINE_AA)


# --- Texto con tipografia serif (Times New Roman) ---------------------------------------------------
# OpenCV 5 dibuja todos los textos con la misma letra sin serifas, asi que el texto se pinta con Pillow.
_RUTAS_SERIF_NEGRITA = [r'C:\Windows\Fonts\timesbd.ttf', 'timesbd.ttf',
                        '/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf',
                        '/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf', 'LiberationSerif-Bold.ttf',
                        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf', 'DejaVuSerif-Bold.ttf']
_RUTAS_SERIF = [r'C:\Windows\Fonts\times.ttf', 'times.ttf',
                '/System/Library/Fonts/Supplemental/Times New Roman.ttf',
                '/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf', 'LiberationSerif-Regular.ttf',
                '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf', 'DejaVuSerif.ttf']
_ruta_serif = None          # None = aun no probada | '' = no hay ninguna | ruta = la que se usa
_fuentes_pil = {}
_sprites_texto = {}


def _fuente_serif(px):
    global _ruta_serif
    if ImageFont is None or _ruta_serif == '':
        return None
    if px in _fuentes_pil:
        return _fuentes_pil[px]
    if _ruta_serif:
        candidatas = [_ruta_serif]
    else:
        orden = (_RUTAS_SERIF_NEGRITA + _RUTAS_SERIF) if FUENTE_NEGRITA else (_RUTAS_SERIF + _RUTAS_SERIF_NEGRITA)
        candidatas = ([ruta(FUENTE_ARCHIVO)] if FUENTE_ARCHIVO else []) + orden
    for r in candidatas:
        try:
            f = ImageFont.truetype(r, px)
        except OSError:
            continue
        if _ruta_serif is None:
            _ruta_serif = r
            print(f"✓ Tipografía de los textos: {os.path.basename(r)}")
        _fuentes_pil[px] = f
        return f
    if _ruta_serif is None:
        _ruta_serif = ''
        print("⚠️ No encontré una tipografía serif (Times New Roman); uso la de OpenCV.")
    return None


def _sprite_texto(texto, px, borde):
    clave = (texto, px, borde)
    s = _sprites_texto.get(clave)
    if s is not None:
        return s
    fuente = _fuente_serif(px)
    if fuente is None:
        return None
    pad = borde + 2
    l, tp, r, b = fuente.getbbox(texto, anchor='ls', stroke_width=borde)
    wm, hm = int(r - l) + 2 * pad, int(b - tp) + 2 * pad
    org = (pad - l, pad - tp)
    relleno = Image.new('L', (wm, hm), 0)
    ImageDraw.Draw(relleno).text(org, texto, font=fuente, fill=255, anchor='ls')
    contorno = None
    if borde > 0:
        contorno = Image.new('L', (wm, hm), 0)
        ImageDraw.Draw(contorno).text(org, texto, font=fuente, fill=255, anchor='ls',
                                      stroke_width=borde, stroke_fill=255)
    s = (np.asarray(relleno, np.float32) / 255.0,
         None if contorno is None else np.asarray(contorno, np.float32) / 255.0,
         int(l - pad), int(tp - pad))
    if len(_sprites_texto) > 600:
        _sprites_texto.clear()
    _sprites_texto[clave] = s
    return s


def _mezclar_mascara(img, alfa, x, y, color):
    h, w = alfa.shape
    H, W = img.shape[:2]
    x1, y1, x2, y2 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x2 <= x1 or y2 <= y1:
        return
    a = alfa[y1 - y:y2 - y, x1 - x:x2 - x][:, :, None]
    roi = img[y1:y2, x1:x2]
    img[y1:y2, x1:x2] = (roi * (1.0 - a) + np.array(color, np.float32) * a).astype(np.uint8)


def poner_texto(img, texto, org, px, color, borde=0):
    """Escribe 'texto' con la tipografia serif. org = esquina inferior izquierda (linea base), px = tamano de la
    letra en pixeles, color en BGR, borde = grosor del contorno negro (0 = sin contorno)."""
    s = _sprite_texto(texto, px, borde)
    if s is None:                                    # sin tipografia serif: se usa la de OpenCV
        esc = px / 40.0
        if borde:
            cv2.putText(img, texto, org, FUENTE_TEXTO, esc, (0, 0, 0), 1 + 2 * borde, cv2.LINE_AA)
        cv2.putText(img, texto, org, FUENTE_TEXTO, esc, color, 1 if px < 24 else 2, cv2.LINE_AA)
        return
    relleno, contorno, ox, oy = s
    x, y = int(org[0]) + ox, int(org[1]) + oy
    if contorno is not None:
        _mezclar_mascara(img, contorno, x, y, (0, 0, 0))
    _mezclar_mascara(img, relleno, x, y, color)


def dibujar_conteo(frame, mostrado, total):
    """Unico dato en pantalla: CONTEO TOTAL DE PALOMAS + barra que se llena hasta el total del video actual."""
    texto = f"CONTEO TOTAL DE PALOMAS: {mostrado}"
    poner_texto(frame, texto, (22, 32), 21, (255, 255, 255))
    x0, y0, wb, hb = 22, 42, 200, 7
    frac = float(np.clip(mostrado / max(1, total), 0.0, 1.0))
    cv2.rectangle(frame, (x0 - 2, y0 - 2), (x0 + wb + 2, y0 + hb + 2), (0, 0, 0), -1)
    cv2.rectangle(frame, (x0, y0), (x0 + wb, y0 + hb), (75, 75, 75), -1)
    if frac > 0:
        cv2.rectangle(frame, (x0, y0), (x0 + max(2, int(wb * frac)), y0 + hb), COLOR_CELESTE, -1)
    cv2.rectangle(frame, (x0, y0), (x0 + wb, y0 + hb), (215, 215, 215), 1)
    cnt = f"{mostrado} / {total}"
    poner_texto(frame, cnt, (x0 + wb + 10, y0 + hb + 1), 14, (255, 255, 255))


# --- Encendido tipo VHS antiguo --------------------------------------------------------------------
_rng_vhs = np.random.default_rng()
_VHS_BASE = {}


def _vhs_mapas(h, w):
    if (h, w) not in _VHS_BASE:
        bx, by = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        _VHS_BASE[(h, w)] = (bx, by)
    return _VHS_BASE[(h, w)]


def efecto_vhs(frame, prog):
    """Encendido de VHS viejo: empieza como estatica pura y la imagen va 'enganchando' mientras la distorsion
    (desgarros, rodillo vertical, color corrido, ruido, lineas) se apaga POCO A POCO: cada efecto es
    proporcional a la intensidad y al final se funde con el cuadro limpio, asi no hay salto al video normal.
    prog 0..1; con prog >= 1 devuelve el cuadro normal sin tocar."""
    if prog >= 1.0:
        return frame
    prog = max(0.0, prog)
    h, w = frame.shape[:2]
    r = _rng_vhs
    inten = (1.0 - prog) ** 1.3                      # 1 -> 0 (continuo)
    rafaga = 1.0 if r.random() < 0.25 * inten else 0.0     # sacudidas bruscas, cada vez mas raras
    t = time.perf_counter()

    # 1) Desgarro horizontal: temblor por bloques de filas + bandas que se corren + onda lenta
    desp = np.repeat(r.normal(0.0, 1.0, h // 6 + 1), 6)[:h].astype(np.float32) * (16.0 * inten)
    for _ in range(int(round(3.0 * inten + 2.0 * rafaga))):
        y0 = int(r.integers(0, h))
        alto = int(r.integers(6, 70))
        desp[y0:y0 + alto] += float(r.uniform(-1.0, 1.0)) * (260.0 * inten)
    yy = np.arange(h, dtype=np.float32)
    desp += (6.0 + 20.0 * rafaga) * inten * np.sin(yy / 38.0 + t * 7.0)

    # 2) Rodillo vertical al principio (la imagen sube y baja hasta engancharse)
    rodillo = int(h * max(0.0, 1.0 - prog * 2.4) ** 2 * ((t * 2.2) % 1.0))
    bx, by = _vhs_mapas(h, w)
    out = cv2.remap(frame, bx + desp[:, None], by + rodillo, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

    # 3) Color corrido (canales rojo y azul desplazados) + suavidad horizontal de cinta
    d = int(round(16.0 * inten + 10.0 * rafaga * inten))
    if d > 0:
        out[:, :, 2] = np.roll(out[:, :, 2], d, axis=1)
        out[:, :, 0] = np.roll(out[:, :, 0], -d, axis=1)
    k = 1 + 2 * int(3.0 * inten)
    if k > 1:
        out = cv2.blur(out, (k, 1))

    # 4) Lineas de barrido (se aclaran gradualmente)
    f = int(256 - 44 * min(1.0, inten * 2.0))
    if f < 255:
        out[1::2] = (out[1::2].astype(np.uint16) * f >> 8).astype(np.uint8)

    # 5) Ruido de cinta (grano grueso)
    sigma = 50.0 * inten
    if sigma > 0.5:
        ruido = np.empty((h // 2, w // 2), np.uint8)
        cv2.randn(ruido, 128, sigma)
        ruido = cv2.cvtColor(cv2.resize(ruido, (w, h), interpolation=cv2.INTER_LINEAR), cv2.COLOR_GRAY2BGR)
        out = cv2.addWeighted(out, 1.0, ruido, 1.0, -128.0)

    # 6) Banda de "tracking": franja clara que baja por la imagen
    brillo = int(90 * inten)
    if brillo > 0:
        yb = int((t * h * 0.55) % h)
        yb2 = min(h, yb + int(26 + 40 * inten))
        if yb2 > yb:
            out[yb:yb2] = np.clip(out[yb:yb2].astype(np.int16) + brillo, 0, 255).astype(np.uint8)

    # 7) Rayas de perdida de senal (dropouts)
    for _ in range(int(round(8.0 * inten))):
        y0 = int(r.integers(0, h))
        x0 = int(r.integers(0, w // 2))
        largo = int(r.integers(40, w // 2))
        out[y0:y0 + 1 + int(r.integers(0, 2)), x0:x0 + largo] = int(r.integers(190, 255))

    # 8) Estatica al inicio: la imagen aparece entre la nieve (aparicion suave, sin corte)
    x = float(np.clip(prog / 0.5, 0.0, 1.0))
    vis = x * x * x * (x * (x * 6.0 - 15.0) + 10.0)
    if vis < 1.0:
        nieve = np.empty((h // 2, w // 2), np.uint8)
        cv2.randu(nieve, 0, 235)
        nieve = cv2.cvtColor(cv2.resize(nieve, (w, h), interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)
        out = cv2.addWeighted(out, vis, nieve, 1.0 - vis, 0)

    # 9) Parpadeo de brillo
    out = cv2.convertScaleAbs(out, alpha=1.0 + float(r.uniform(-0.20, 0.10)) * inten)

    # 10) Fundido final con el cuadro limpio: el video normal aparece gradualmente, nunca de golpe
    m = float(np.clip(inten / 0.28, 0.0, 1.0))
    m = m * m * (3.0 - 2.0 * m)
    return cv2.addWeighted(frame, 1.0 - m, out, m, 0)


modo_pasto = OSCURECER_PASTO
mostrar_mascara_pasto = False
_pasto_prev = {}      # mascara del cuadro anterior de cada video (para suavizar en el tiempo)
_K_PASTO_ABRIR = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
_K_PASTO_CERRAR = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))


def reiniciar_pasto(clave=None):
    """Olvida la mascara anterior (al rebobinar un video) para que no se arrastre al primer cuadro."""
    if clave is None:
        _pasto_prev.clear()
    else:
        _pasto_prev.pop(clave, None)


def mascara_pasto(frame_720, clave):
    """Mascara SUAVE (float32 0..1, 1280x720) del pasto de ESTE cuadro.
    Se segmenta por color (HSV) a 640x360, se limpia y se mezcla un poco con la del cuadro anterior."""
    small = cv2.resize(frame_720, (640, 360), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(cv2.GaussianBlur(small, (3, 3), 0), cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (PASTO_H_MIN, PASTO_S_MIN, PASTO_V_MIN), (PASTO_H_MAX, 255, 255))
    if PASTO_ARRIBA_IGNORAR > 0:
        m[:int(360 * PASTO_ARRIBA_IGNORAR), :] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _K_PASTO_ABRIR)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, _K_PASTO_CERRAR)

    # Fuera las manchas pequenas (hojas sueltas, ropa verde, reflejos)
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n > 1:
        grandes = stats[:, cv2.CC_STAT_AREA] >= PASTO_AREA_MIN_FRAC * 640 * 360
        grandes[0] = False                                   # el fondo no cuenta
        m = (grandes[etiquetas].astype(np.uint8)) * 255

    suave = cv2.GaussianBlur(m, (0, 0), PASTO_SUAVIZADO_BORDE).astype(np.float32) / 255.0
    ant = _pasto_prev.get(clave)
    if ant is not None and PASTO_MEZCLA_ANTERIOR > 0:
        suave = (1.0 - PASTO_MEZCLA_ANTERIOR) * suave + PASTO_MEZCLA_ANTERIOR * ant
    _pasto_prev[clave] = suave
    return cv2.resize(suave, (frame_720.shape[1], frame_720.shape[0]), interpolation=cv2.INTER_LINEAR)


def procesar_efecto_preciso_azul(frame_720, aves, debug=False, m_pasto=None):
    """Fondo en blanco y negro con el PASTO oscurecido; cada paloma, SOLO su silueta, en azul;
    recuadro celeste de 4 esquinas (igual para todos) + "Paloma N" arriba y el ESTADO abajo."""
    gray = cv2.cvtColor(frame_720, cv2.COLOR_BGR2GRAY)
    if m_pasto is not None:
        # Solo el pasto baja de brillo: gris * (1 - mascara * (1 - FACTOR_PASTO)). Las palomas se dibujan
        # mas abajo desde 'gray' (sin oscurecer), asi que quedan intactas.
        gris_fondo = np.clip(gray.astype(np.float32) * (1.0 - m_pasto * (1.0 - FACTOR_PASTO)), 0, 255).astype(np.uint8)
        out = cv2.cvtColor(gris_fondo, cv2.COLOR_GRAY2BGR)
        if mostrar_mascara_pasto:                              # ayuda de calibracion: pasto en rojo
            out[:, :, 2] = np.clip(out[:, :, 2].astype(np.float32) + m_pasto * 140, 0, 255).astype(np.uint8)
    else:
        out = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    alto, ancho = gray.shape

    for a in aves:
        poly = a['poly']
        pad = 4
        x0 = max(0, int(poly[:, 0].min()) - pad)
        y0 = max(0, int(poly[:, 1].min()) - pad)
        x1 = min(ancho, int(poly[:, 0].max()) + pad)
        y1 = min(alto, int(poly[:, 1].max()) + pad)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue

        g = gray[y0:y1, x0:x1]
        azul = cv2.applyColorMap(g, cv2.COLORMAP_WINTER)
        base = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        tinte = cv2.addWeighted(base, 0.25, azul, 0.75, 0).astype(np.float32)

        m = np.zeros(g.shape, np.uint8)
        cv2.fillPoly(m, [poly - np.array([x0, y0], dtype=np.int32)], 255)
        alfa = (cv2.GaussianBlur(m, (0, 0), 1.2).astype(np.float32) / 255.0)[:, :, None]

        roi = out[y0:y1, x0:x1].astype(np.float32)
        out[y0:y1, x0:x1] = np.clip(roi * (1 - alfa) + tinte * alfa, 0, 255).astype(np.uint8)

        bx1, by1, bx2, by2 = a['box']
        color = _COLOR_ESTADO.get(a['estado'], COLOR_CELESTE)
        # Todos los recuadros (caminando o aleteando): SOLO las 4 esquinas
        _esquinas(out, bx1, by1, bx2, by2, color, 2)
        # Arriba del recuadro: "Paloma N". ABAJO del recuadro: ALETEANDO / CAMINANDO
        cv2.putText(out, f"Paloma {a.get('num', '?')}", (bx1, max(14, by1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA)
        estado_txt = {'vuelo': 'ALETEANDO', 'camina': 'CAMINANDO'}.get(a['estado'], '')
        if estado_txt:
            ty = min(alto - 6, by2 + 18)
            cv2.putText(out, estado_txt, (bx1, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)
        if debug:
            poner_texto(out, f"#{a['id']} {a['estado']} V:{a['vel']:.1f} F:{a['forma']:.2f} E:{a['energia']:.2f} A:{a['amp']:.2f} W:{a['punt']:.2f}",
                        (bx1, min(alto - 4, by2 + 40)), 15, (0, 255, 0))
    return out


# ==============================================================================
# 5. INICIALIZACIÓN: VIDEOS + ANALISIS (UNA VEZ) + VENTANA
# ==============================================================================
videos_nombres = []
capturas_precargadas = []

for v in LISTA_VIDEOS:
    ruta_v = ruta(v)
    if os.path.exists(ruta_v):
        cap = cv2.VideoCapture(ruta_v)
        if cap.isOpened():
            videos_nombres.append(v)
            capturas_precargadas.append(cap)
        else:
            print(f"⚠️ No se pudo abrir '{v}' (se omite).")
    else:
        print(f"⚠️ No encuentro '{v}' en {BASE} (se omite).")

if not capturas_precargadas:
    print("❌ No hay ningún video disponible.")
    raise SystemExit(1)

NOMBRE_VENTANA = "Plaza de Armas - Instalación Interactiva"

cv2.namedWindow(NOMBRE_VENTANA, cv2.WINDOW_NORMAL)
cv2.resizeWindow(NOMBRE_VENTANA, 1280, 720)


def mostrar_progreso(nombre, i_video, n_videos):
    """Devuelve un callback que dibuja una barra de avance mientras se analiza un video."""
    def cb(actual, total, vel):
        pantalla = np.zeros((720, 1280, 3), dtype=np.uint8)
        frac = actual / float(max(total, 1))
        poner_texto(pantalla, "Analizando palomas cuadro por cuadro (solo la primera vez)", (60, 300), 34, (220, 220, 220))
        poner_texto(pantalla, f"{nombre}  ({i_video}/{n_videos})   cuadro {actual}/{total}   {vel:.1f} cuadros/s",
                    (60, 350), 26, (160, 160, 160))
        cv2.rectangle(pantalla, (60, 390), (1220, 420), (70, 70, 70), 2)
        cv2.rectangle(pantalla, (62, 392), (62 + int(1156 * frac), 418), (255, 200, 80), -1)
        cv2.imshow(NOMBRE_VENTANA, pantalla)
        k = cv2.waitKey(1) & 0xFF
        if k in (27, ord('q')):
            raise SystemExit(0)
    return cb


datos_videos = []      # por video: (lista de aves por cuadro, estado global por cuadro)
raws_videos = []       # datos crudos de cada video (para recalcular los estados en vivo)
conteo_videos = []     # por video: (maximo simultaneo, promedio, palomas distintas)
for i_v, nombre_v in enumerate(videos_nombres):
    raw_v = cargar_o_analizar(nombre_v, mostrar_progreso(nombre_v, i_v + 1, len(videos_nombres)))
    raws_videos.append(raw_v)
    datos_videos.append(construir_datos(raw_v))
    conteo_videos.append(_conteo_video(datos_videos[-1][0]))
    _mx, _prom, _uni = conteo_videos[-1]
    print(f"📊 {nombre_v}: aleteo en {_pct_aleteo(datos_videos[-1][1]):.0f}% de los cuadros | "
          f"palomas: máx. {_mx} a la vez, {_prom:.1f} en promedio, {_uni} distintas")

print("\n🕊️ CONTEO DE PALOMAS POR VIDEO")
for nombre_v, (_mx, _prom, _uni) in zip(videos_nombres, conteo_videos):
    print(f"   {nombre_v}: máximo simultáneo {_mx} | promedio {_prom:.1f} | distintas {_uni}")
print()

# Conteo por video: cada video cuenta desde 0 hasta SU total (se reinicia al cambiar de video)
acum_ids = [_acumulado_ids(d[0], CONTEO_MODO) for d in datos_videos]
TOTAL_VIDEO = [int(a[-1]) if len(a) else 0 for a in acum_ids]
print(f"🕊️ CONTEO POR VIDEO ({CONTEO_MODO}): " +
      " | ".join(f"{n}: {c}" for n, c in zip(videos_nombres, TOTAL_VIDEO)) + "\n")


def conteo_objetivo(idx_video, n_cuadro):
    """Palomas contadas en el video 'idx_video' hasta el cuadro 'n_cuadro'."""
    a = acum_ids[idx_video]
    return int(a[min(max(int(n_cuadro), 0), len(a) - 1)]) if len(a) else 0


conteo_mostrado = 0.0     # numero que se ve (sube suavemente hasta alcanzar al conteo real)
conteo_techo = 0          # el conteo no baja dentro de un mismo video (aunque se repita)
idx_conteo_prev = -1      # video al que pertenece el contador (al cambiar, se reinicia a 0)

escala_video = [UMBRAL_ESCALA] * len(datos_videos)   # sensibilidad con la que se calculo cada video
pct_aleteo = [_pct_aleteo(d[1]) for d in datos_videos]

pos_frame = [0] * len(capturas_precargadas)    # indice del siguiente cuadro a leer de cada video


def rebobinar(i):
    capturas_precargadas[i].set(cv2.CAP_PROP_POS_FRAMES, 0)
    pos_frame[i] = 0
    reiniciar_pasto(i)


def leer_frame(i):
    """Lee el siguiente cuadro del video i. Devuelve (ok, frame_720, indice_de_cuadro)."""
    cap = capturas_precargadas[i]
    ret, frame = cap.read()
    if not ret:
        rebobinar(i)
        ret, frame = cap.read()
    if not ret:
        return False, None, 0
    idx = pos_frame[i]
    pos_frame[i] += 1
    if frame.shape[1] != 1280 or frame.shape[0] != 720:
        frame = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_LINEAR)
    return True, frame, idx


def datos_del_cuadro(i, idx):
    """Aves y estado global PRECALCULADOS para el cuadro 'idx' del video 'i' (sin retraso)."""
    aves_f, est_f = datos_videos[i]
    if 0 <= idx < len(aves_f):
        return aves_f[idx], est_f[idx]
    return [], 'silencio'


def asegurar_datos(i):
    """Si la sensibilidad cambio, recalcula los estados del video i (usa el cache; no re-analiza)."""
    if escala_video[i] != UMBRAL_ESCALA:
        print(f"📊 {videos_nombres[i]}: recalculando con sensibilidad x{UMBRAL_ESCALA:.2f}")
        datos_videos[i] = construir_datos(raws_videos[i])
        escala_video[i] = UMBRAL_ESCALA
        pct_aleteo[i] = _pct_aleteo(datos_videos[i][1])
        conteo_videos[i] = _conteo_video(datos_videos[i][0])
        print(f"📊 {videos_nombres[i]}: aleteo en {pct_aleteo[i]:.0f}% de los cuadros")


def cambiar_sensibilidad(delta):
    """delta < 0 = umbral mas bajo (detecta MAS aleteo) | delta > 0 = umbral mas alto (detecta MENOS)."""
    global UMBRAL_ESCALA
    UMBRAL_ESCALA = round(float(np.clip(UMBRAL_ESCALA + delta, 0.4, 2.5)), 2)
    asegurar_datos(idx_video_actual)


audio = Audio()
prueba_audio = None    # tecla 'A': prueba de la musica de fondo (apagado <-> sonando)

idx_video_actual = 0
idx_video_sig = 0
fps_target = capturas_precargadas[0].get(cv2.CAP_PROP_FPS) or 30.0

estado_sistema = 'NEGRO'
t_inicio_fade = 0.0

en_transicion = False
t_inicio_transicion = 0.0
sensor_armado = False          # se arma solo al leer una distancia lejana (>= 40 cm): asi no arranca si hay algo cerca al encender
disparo_distancia_manual = False
disparo_inicio_manual = False
forzar_negro_manual = False

frame_negro_base = np.zeros((720, 1280, 3), dtype=np.uint8)

print("\n--- Sistema iniciado en MODO ESPERA (Pantalla Negra) ---")
print(f"• {len(capturas_precargadas)} videos analizados para transición fluida a <= {DISTANCIA_CAMBIO_CM} cm.")
print(f"• Acerca la mano al sensor (<= {DISTANCIA_CAMBIO_CM:.0f} cm) para iniciar (o presiona 'P').")
print("• Teclas: P = iniciar | ESPACIO/T = simula el sensor | N = volver a negro | C = borrar dibujos | "
      "D = debug | G = pasto | H = mascara | M = mute | Q/ESC = salir\n")

# ==============================================================================
# 6. BUCLE PRINCIPAL DE RENDERIZADO FLUIDO
# ==============================================================================
try:
    while True:
        t_inicio = time.perf_counter()

        with lock_sensores:
            dist_actual = distancia_actual
            msg_raw = ultimo_mensaje_serial

        # Rearmar el sensor de distancia al alejarse (>= 30 + 10 = 40 cm)
        if dist_actual >= DISTANCIA_CAMBIO_CM + HISTERESIS_CM:
            sensor_armado = True
        disparo_dist = (dist_actual <= DISTANCIA_CAMBIO_CM and sensor_armado) or disparo_distancia_manual

        # El ciclo arranca con el SENSOR DE DISTANCIA (<= 30 cm) o con la tecla P / ESPACIO / T
        inicio_ahora = disparo_inicio_manual or (estado_sistema == 'NEGRO' and disparo_dist)
        disparo_inicio_manual = False

        # ----------------------------------------------------------------------
        # ESTADO 1: PANTALLA NEGRA (ESPERANDO LA TECLA P)
        # ----------------------------------------------------------------------
        if estado_sistema == 'NEGRO':
            if not prueba_audio:
                audio.desactivar()
            audio.set_estado(prueba_audio if prueba_audio else 'apagado')
            frame_final = frame_negro_base.copy()
            disparo_distancia_manual = False

            if modo_debug:
                poner_texto(frame_final, f"Acerca la mano al sensor ({DISTANCIA_CAMBIO_CM:.0f} cm) o presiona 'P'  |  Dist: {dist_actual:.0f} cm  |  Serial: '{msg_raw}'", (30, 40), 24, (140, 140, 140))

            if inicio_ahora:
                audio.activar()      # el sensor detecto al visitante: la musica empieza a sonar
                print(f"▶️ Inicio ({'sensor' if dist_actual <= DISTANCIA_CAMBIO_CM else 'tecla'}, {dist_actual:.1f} cm) -> encendido VHS hacia {videos_nombres[0]}...")
                conteo_mostrado = 0.0
                conteo_techo = 0
                idx_conteo_prev = -1
                idx_video_actual = 0
                asegurar_datos(0)
                rebobinar(0)
                fps_target = capturas_precargadas[0].get(cv2.CAP_PROP_FPS) or 30.0
                en_transicion = False
                sensor_armado = False
                t_inicio_fade = time.perf_counter()
                estado_sistema = 'FADE_IN'

        # ----------------------------------------------------------------------
        # ESTADOS 2, 3 y 4: FADE_IN, ACTIVO Y FADE_OUT
        # ----------------------------------------------------------------------
        else:
            if estado_sistema == 'ACTIVO' and not en_transicion:
                if forzar_negro_manual:
                    forzar_negro_manual = False
                    disparo_distancia_manual = False
                    t_inicio_fade = time.perf_counter()
                    estado_sistema = 'FADE_OUT'
                    print("🌑 Reiniciando ciclo hacia negro...")

                elif disparo_dist:
                    disparo_distancia_manual = False
                    sensor_armado = False
                    if idx_video_actual >= len(capturas_precargadas) - 1:
                        print("🎬 5to video completado + distancia <= 30 cm -> Fade-out a negro...")
                        t_inicio_fade = time.perf_counter()
                        estado_sistema = 'FADE_OUT'
                    else:
                        idx_video_sig = idx_video_actual + 1
                        asegurar_datos(idx_video_sig)
                        rebobinar(idx_video_sig)
                        en_transicion = True
                        t_inicio_transicion = time.perf_counter()
                        print(f"🔄 Distancia {dist_actual:.1f} cm -> Transición fluida a {videos_nombres[idx_video_sig]}")

            ret_act, frame_720, n_cuadro = leer_frame(idx_video_actual)
            if not ret_act:
                print("❌ Error leyendo fotograma.")
                break

            # Datos PRECALCULADOS de ESTE cuadro: recuadros y estado coinciden exactamente con la imagen
            boxes_act, estado_ave = datos_del_cuadro(idx_video_actual, n_cuadro)

            if estado_sistema == 'FADE_OUT':
                audio.set_estado('apagado')
            else:
                mano_lejos = MUSICA_SIGUE_LA_MANO and dist_actual >= DISTANCIA_CAMBIO_CM + HISTERESIS_CM
                audio.set_estado('apagado' if mano_lejos and not prueba_audio else (prueba_audio if prueba_audio else estado_ave))

            m_pasto = mascara_pasto(frame_720, idx_video_actual) if modo_pasto else None
            frame_render = procesar_efecto_preciso_azul(frame_720, boxes_act, modo_debug, m_pasto)

            idx_conteo, n_conteo = idx_video_actual, n_cuadro     # video del contador
            # Crossfade fluido entre videos
            if en_transicion:
                ret_sig, frame_sig_720, n_cuadro_sig = leer_frame(idx_video_sig)
                if ret_sig:
                    boxes_sig, _ = datos_del_cuadro(idx_video_sig, n_cuadro_sig)
                    m_pasto_sig = mascara_pasto(frame_sig_720, idx_video_sig) if modo_pasto else None
                    frame_render_sig = procesar_efecto_preciso_azul(frame_sig_720, boxes_sig, modo_debug, m_pasto_sig)
                    progreso = (time.perf_counter() - t_inicio_transicion) / DURACION_TRANSICION_SEC
                    alfa = smootherstep(progreso)
                    frame_compuesto = cv2.addWeighted(frame_render, 1.0 - alfa, frame_render_sig, alfa, 0)
                    if progreso >= 0.5:                       # a mitad del crossfade el contador pasa al video nuevo
                        idx_conteo, n_conteo = idx_video_sig, n_cuadro_sig
                else:
                    progreso = 1.0
                    frame_compuesto = frame_render

                if progreso >= 1.0:
                    idx_video_actual = idx_video_sig
                    fps_target = capturas_precargadas[idx_video_actual].get(cv2.CAP_PROP_FPS) or fps_target
                    en_transicion = False
            else:
                frame_compuesto = frame_render

            # Overlay de los dibujos del iPad (alpha blending). Se aplica DESPUES del
            # efecto/crossfade, asi los fundidos a/desde negro los incluyen.
            frame_compuesto = superponer_dibujos(frame_compuesto)

            # Contador de palomas (unico dato en pantalla). Se dibuja antes del VHS/fundido para que se afecte igual.
            if idx_conteo != idx_conteo_prev:                 # video nuevo -> el conteo se reinicia desde 0
                conteo_mostrado, conteo_techo, idx_conteo_prev = 0.0, 0, idx_conteo
            conteo_techo = max(conteo_techo, conteo_objetivo(idx_conteo, n_conteo))
            conteo_mostrado += (conteo_techo - conteo_mostrado) * 0.2
            if conteo_techo - conteo_mostrado < 0.5:
                conteo_mostrado = float(conteo_techo)
            dibujar_conteo(frame_compuesto, int(round(conteo_mostrado)), TOTAL_VIDEO[idx_conteo])

            # Fundidos suaves desde/hacia negro
            if estado_sistema == 'FADE_IN':
                # Encendido tipo VHS antiguo: estatica + distorsion que se apaga hasta el video normal
                prog_in = (time.perf_counter() - t_inicio_fade) / DURACION_VHS_SEC
                frame_final = efecto_vhs(frame_compuesto, prog_in)
                if prog_in >= 1.0:
                    estado_sistema = 'ACTIVO'
                    disparo_distancia_manual = False
                    # Si la mano ya se alejo del umbral, queda armado de inmediato.
                    # Asi no depende de llegar a 40 cm tras el inicio.
                    sensor_armado = dist_actual > DISTANCIA_CAMBIO_CM

            elif estado_sistema == 'FADE_OUT':
                prog_out = (time.perf_counter() - t_inicio_fade) / DURACION_FADE_NEGRO_SEC
                alfa_out = smootherstep(prog_out)
                frame_final = cv2.addWeighted(frame_compuesto, 1.0 - alfa_out, frame_negro_base, alfa_out, 0)
                if prog_out >= 1.0:
                    en_transicion = False
                    estado_sistema = 'NEGRO'
                    sensor_armado = False       # hay que alejarse (>= 40 cm) antes de poder iniciar otra vez con el sensor
                    print("⬛ Pantalla en negro. Acerca la mano al sensor (<= 30 cm) o presiona P para iniciar de nuevo...")
            else:
                frame_final = frame_compuesto

            if modo_debug:      # solo con la tecla D: una linea de ayuda para calibrar
                poner_texto(frame_final, f"Umbral aleteo x{UMBRAL_ESCALA:.2f} | Pasto {'ON' if modo_pasto else 'OFF'} | "
                            f"Aves {len(boxes_act)} | Cuadro {n_cuadro} | Serial '{msg_raw}'",
                            (28, 104), 18, (140, 255, 140))

        cv2.imshow(NOMBRE_VENTANA, frame_final)

        # Control de FPS de alta precisión
        duracion_frame = 1.0 / fps_target
        while (time.perf_counter() - t_inicio) < duracion_frame:
            restante = duracion_frame - (time.perf_counter() - t_inicio)
            if restante > 0.002:
                time.sleep(0.001)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('p'):
            disparo_inicio_manual = True
        elif key == ord(' ') or key == ord('t'):
            # Simula el sensor: en NEGRO inicia el video; en ACTIVO avanza al siguiente (no cuenta durante el fade-in)
            if estado_sistema == 'NEGRO':
                disparo_inicio_manual = True
            elif estado_sistema == 'ACTIVO':
                disparo_distancia_manual = True
        elif key == ord('n'):
            forzar_negro_manual = True
        elif key == ord('i'):
            imprimir_prueba()
        elif key == ord('c'):
            with lock_dibujos:
                dibujos_overlay.clear()
            print("🧹 Dibujos del iPad borrados de la proyección")
        elif key == ord('d'):
            modo_debug = not modo_debug
        elif key == ord('m'):
            print("🔇 Audio silenciado" if audio.alternar_mute() else "🔊 Audio activado")
        elif key in (ord('+'), ord('=')):
            cambiar_sensibilidad(-0.1)
            print(f"⬆️ Mas sensible al aleteo (umbral x{UMBRAL_ESCALA:.2f})")
        elif key in (ord('-'), ord('_')):
            cambiar_sensibilidad(+0.1)
            print(f"⬇️ Menos sensible al aleteo (umbral x{UMBRAL_ESCALA:.2f})")
        elif key == ord('g'):
            modo_pasto = not modo_pasto
            print("🌱 Pasto oscuro: " + ("ACTIVADO" if modo_pasto else "desactivado"))
        elif key == ord('h'):
            mostrar_mascara_pasto = not mostrar_mascara_pasto
            print("🟥 Mascara del pasto: " + ("visible" if mostrar_mascara_pasto else "oculta"))
        elif key == ord('a'):
            prueba_audio = {None: 'vuelo', 'vuelo': None}.get(prueba_audio)
            if prueba_audio:
                audio.activar()
            print(f"🔈 Test de audio: {prueba_audio or 'apagado'}")
        elif key == ord('q') or key == 27:
            break

finally:
    for cap in capturas_precargadas:
        cap.release()
    cv2.destroyAllWindows()
    audio.cerrar()