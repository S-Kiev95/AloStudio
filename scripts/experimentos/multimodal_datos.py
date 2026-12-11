"""Datos de prueba sintéticos para medir EmbeddingGemma 2 multimodal (F8/F9).

Notas de voz: texto inventado, leído por Piper (voz es_AR), pasado a 16 kHz
mono y guardado como OGG/Opus, el formato de las notas de voz de WhatsApp.
Imágenes: comprobantes, facturas y otros documentos dibujados con PIL.
Nada sale de clientes reales.
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

BASE = Path.home() / "pruebas/multimodal"
AUD = BASE / "audios"
IMG = BASE / "imagenes"
VOCES = BASE / "voces"
AUD.mkdir(parents=True, exist_ok=True)
IMG.mkdir(parents=True, exist_ok=True)
PY = sys.executable

AUDIOS = {
    "cuotas": "Hola, ¿cómo andás? Quería saber si el curso se puede pagar en cuotas con tarjeta, porque de una sola vez se me complica bastante.",
    "envio": "Buenas, compré el lunes y todavía no me llegó el paquete. ¿Me podrán decir por dónde anda o cuándo me lo traen?",
    "baja": "Hola, quiero dar de baja la suscripción. El mes que viene ya no la voy a seguir usando, así que no me la renueven por favor.",
    "doble_cobro": "Me cobraron dos veces este mes en la tarjeta de crédito. Necesito que me devuelvan uno de los dos pagos, gracias.",
    "horario": "¿Hasta qué hora atienden los sábados? Quería pasar a retirar un pedido después del mediodía.",
    "talle": "La campera que me mandaron me quedó chica. ¿La puedo cambiar por un talle más grande o tengo que hacer otra compra?",
    "acceso": "No puedo entrar a la plataforma. Me dice que la contraseña es incorrecta y ya la cambié dos veces, no sé qué más hacer.",
    "becas": "Una consulta, ¿tienen becas o algún descuento para estudiantes? Estoy terminando el liceo y me interesa mucho el curso.",
    "direccion": "Te paso la dirección para el envío: Avenida Rivera mil doscientos treinta y cuatro, apartamento tres, entre Soca y Ellauri.",
    "queja": "Estoy muy molesta, hace tres días que escribo y nadie me responde. Es la tercera vez que pregunto lo mismo.",
    "saludo": "Dale, perfecto, muchas gracias por todo. Que tengas un muy buen día.",
    # Largo, con el tema en el medio: la prueba difícil.
    "largo_cuotas": (
        "Hola, buen día, perdón la hora. Te cuento que estuve hablando con mi hermana, que hizo el curso el año pasado "
        "y le encantó, por eso me decidí a escribirles. Ella me dijo que los profesores son muy buenos y que las clases "
        "se pueden ver grabadas, que para mí es importante porque trabajo de tarde. Lo que no sé es el tema del pago: "
        "¿se puede financiar en varias cuotas sin recargo, o hay que pagarlo todo junto? Si es en cuotas me anoto ya. "
        "Ah, y otra cosa, ¿el certificado lo mandan por correo o se retira en persona? Bueno, espero tu respuesta, "
        "muchas gracias y disculpá el audio tan largo, es que me cuesta escribir desde el celular mientras manejo."
    ),
}

QUERIES_AUDIO = {
    "pago en cuotas": ["cuotas", "largo_cuotas"],
    "dónde está mi pedido": ["envio"],
    "cancelar el servicio": ["baja"],
    "cobro duplicado en la tarjeta": ["doble_cobro"],
    "horarios de atención": ["horario"],
    "cambio de talle": ["talle"],
    "problema para iniciar sesión": ["acceso"],
    "descuentos para estudiantes": ["becas"],
    "reclamo porque no responden": ["queja"],
}


def voz(nombre: str, texto: str) -> None:
    wav = AUD / f"{nombre}.wav"
    subprocess.run(
        [PY, "-m", "piper", "-m", "es_AR-daniela-high", "--data-dir", str(VOCES), "-f", str(wav)],
        input=texto.encode(), check=True, capture_output=True,
    )
    data, rate = sf.read(wav)
    if data.ndim > 1:
        data = data.mean(axis=1)
    # 22 050 Hz → 16 kHz, interpolación lineal (alcanza para voz).
    n = int(len(data) * 16000 / rate)
    data16 = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data).astype(np.float32)
    sf.write(AUD / f"{nombre}.ogg", data16, 16000, format="OGG", subtype="OPUS")
    wav.unlink()


FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def documento(nombre: str, titulo: str, lineas: list[str], color=(20, 20, 20)) -> None:
    im = Image.new("RGB", (720, 960), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 720, 110], fill=color)
    d.text((36, 30), titulo, font=ImageFont.truetype(BOLD, 40), fill="white")
    f = ImageFont.truetype(FONT, 28)
    y = 170
    for linea in lineas:
        d.text((36, y), linea, font=f, fill=(30, 30, 30))
        y += 56
    im.save(IMG / f"{nombre}.jpg", quality=88)


def dibujo(nombre: str, pinta) -> None:
    im = Image.new("RGB", (720, 720), (235, 235, 230))
    pinta(ImageDraw.Draw(im))
    im.save(IMG / f"{nombre}.jpg", quality=88)


IMAGENES_QUERIES = {
    "comprobante de transferencia bancaria": ["transferencia_1", "transferencia_2"],
    "factura de compra": ["factura_1", "factura_2"],
    "menú de un restaurante": ["menu"],
    "entrada para un recital": ["entrada"],
    "zapato rojo": ["zapato_rojo"],
}

if __name__ == "__main__":
    for nombre, texto in AUDIOS.items():
        voz(nombre, texto)
    documento("transferencia_1", "Banco República", ["Transferencia realizada", "Importe: $ 12.400", "Destino: Instituto Acme", "Cuenta: 001234567-00001", "Fecha: 12/11/2026 10:42", "Comprobante N° 88431"], (0, 70, 140))
    documento("transferencia_2", "Itaú", ["Transferencia exitosa", "Monto: U$S 250,00", "Para: María Gómez", "Cuenta destino: 3029112", "13/11/2026 18:05", "Referencia: alquiler noviembre"], (236, 112, 0))
    documento("factura_1", "FACTURA A", ["Ferretería El Tornillo", "RUT 21 456789 0012", "2 x Taladro percutor   $ 7.980", "1 x Juego de mechas   $ 1.250", "IVA 22%               $ 2.031", "TOTAL                 $ 11.261"])
    documento("factura_2", "e-Ticket", ["Supermercado Disco", "Leche 1L x3          $ 147", "Pan flauta           $ 89", "Yerba 1kg            $ 312", "Subtotal             $ 548", "TOTAL                $ 548"])
    documento("menu", "Menú del día", ["Entrada: sopa de calabaza", "Principal: milanesa con puré", "Opción veggie: risotto de hongos", "Postre: flan con dulce de leche", "Bebida incluida", "$ 490"], (120, 40, 20))
    documento("entrada", "ENTRADA GENERAL", ["No Te Va Gustar en vivo", "Estadio Centenario", "Sábado 20 de diciembre, 21 h", "Puerta 7 — Sector Talud", "Precio: $ 1.800", "Código: NTVG-2026-00417"], (90, 0, 110))
    dibujo("zapato_rojo", lambda d: (d.polygon([(120, 470), (520, 470), (600, 540), (600, 600), (120, 600)], fill=(200, 20, 30)), d.rectangle([120, 330, 300, 480], fill=(200, 20, 30)), d.rectangle([110, 600, 610, 630], fill=(40, 40, 40))))
    dibujo("remera_azul", lambda d: (d.polygon([(220, 160), (500, 160), (620, 260), (560, 320), (520, 290), (520, 600), (200, 600), (200, 290), (160, 320), (100, 260)], fill=(30, 70, 200))))
    meta = {"audios": AUDIOS, "queries_audio": QUERIES_AUDIO, "queries_imagen": IMAGENES_QUERIES}
    (BASE / "datos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print("audios:", len(list(AUD.glob("*.ogg"))), "imágenes:", len(list(IMG.glob("*.jpg"))))
