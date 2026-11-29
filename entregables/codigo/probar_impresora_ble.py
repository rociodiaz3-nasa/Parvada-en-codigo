"""
Prueba de la impresora SC03h por Bluetooth (BLE, protocolo iPrint). Ejecutalo con:   python probar_impresora_ble.py
Antes:
  1) pip install bleak
  2) ENCIENDE la impresora y cierra la app iPrint (y desconectala del celular).
  3) En Windows: Configuracion > Bluetooth y dispositivos > QUITA el emparejamiento de 'SC03h-xxxx' (no hace falta emparejar;
     un emparejamiento viejo puede interferir).
Deberia imprimir un recuadro con una X y la palabra PRUEBA.
"""
import asyncio
import sys
import time

import numpy as np

try:
    from bleak import BleakScanner, BleakClient
except ImportError:
    print("Falta bleak:  pip install bleak")
    sys.exit(1)

PREFIJO = 'SC03h'
UUID_ESC = '0000ae01-0000-1000-8000-00805f9b34fb'
UUID_AVISOS = '0000ae02-0000-1000-8000-00805f9b34fb'


def crc8(datos):
    crc = 0
    for x in datos:
        crc ^= x
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def paquete(op, datos=b''):
    return b'\x51\x78' + bytes([op, 0]) + len(datos).to_bytes(2, 'little') + datos + bytes([crc8(datos)]) + b'\xff'


def imagen_prueba():
    h, w = 160, 384
    m = np.zeros((h, w), bool)
    m[:4, :] = m[-4:, :] = True
    m[:, :4] = m[:, -4:] = True
    for y in range(h):
        x = int(y * w / h)
        m[y, max(0, x - 2):x + 3] = True
        m[y, max(0, w - x - 3):w - x + 2] = True
    try:                                    # texto "PRUEBA" si Pillow esta instalado
        from PIL import Image, ImageDraw
        im = Image.new('L', (w, h), 255)
        d = ImageDraw.Draw(im)
        d.rectangle([110, 55, 274, 105], fill=255)
        d.text((150, 70), "PRUEBA", fill=0)
        m |= (np.array(im) < 128)
    except Exception:
        pass
    return m


def a_bytes(bits):
    filas = np.packbits(bits.astype(np.uint8), axis=1, bitorder='little')
    out = bytearray()
    for op, pl in ((0xA3, b'\x00'), (0xA4, b'\x33'), (0xAF, b'\x88\x13'), (0xBE, b'\x00'), (0xBD, b'\x0a')):
        out += paquete(op, pl)
    for f in filas:
        out += paquete(0xA2, f.tobytes())
    out += paquete(0xBD, b'\x19') + paquete(0xA1, b'\x30\x00') * 2 + paquete(0xA3, b'\x00')
    return bytes(out), len(filas)


async def main():
    print("Buscando dispositivos Bluetooth (8 s)...")
    vistos = await BleakScanner.discover(timeout=8)
    for d in vistos:
        if d.name:
            print(f"   {d.name:24s} {d.address}")
    disp = next((d for d in vistos if d.name and d.name.startswith(PREFIJO)), None)
    if disp is None:
        print(f"\n❌ No aparece ningun dispositivo '{PREFIJO}...'. Enciende la impresora, acercala, desconectala del celular y reintenta.")
        return
    print(f"\n✓ Encontrada: {disp.name} ({disp.address}). Conectando...")
    datos, n = a_bytes(imagen_prueba())
    pausado = [False]

    def aviso(_, data):
        d = bytes(data)
        print("   [impresora]", d.hex(' '))
        if d[:4] == b'\x51\x78\xae\x01' and len(d) >= 7:
            pausado[0] = (d[6] == 0x10)

    async with BleakClient(disp, timeout=20) as cli:
        print("✓ Conectado. Enviando", len(datos), "bytes...")
        try:
            await cli.start_notify(UUID_AVISOS, aviso)
        except Exception as e:
            print("   (sin avisos de la impresora:", e, ")")
        enviados = 0
        for i in range(0, len(datos), 180):
            t0 = time.time()
            while pausado[0] and time.time() - t0 < 8:
                await asyncio.sleep(0.05)
            await cli.write_gatt_char(UUID_ESC, datos[i:i + 180], response=False)
            await asyncio.sleep(0.025)
            enviados += 180
            if enviados % 4096 < 180:
                await asyncio.sleep(0.25)
        await asyncio.sleep(min(40.0, 2.5 + n / 100.0))
    print("\n✓ Listo. ¿Salio el recuadro con la X? Si es asi, el programa principal ya puede imprimir.")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("   Apaga y enciende la impresora, cierra la app iPrint y vuelve a intentar.")
