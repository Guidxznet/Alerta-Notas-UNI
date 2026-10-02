from playwright.sync_api import sync_playwright
import time
import os
import pdfplumber
import requests
import re  # Esta wea filtra textos bro 0 IA 100 Cerebro

# Configuraciones
SESION_FILE = "sesion_uni.json"
URL_LOGIN = "https://alumnos.uni.edu.pe/login"
URL_NOTAS = "https://alumnos.uni.edu.pe/informacion-academica/cursos/notas/reporte/20262"
NOTAS_TXT = "notas_anteriores.txt"

# === DATOS SEGUROS (Se leerán desde GitHub Secrets) ===
USUARIO_UNI = os.environ.get("USUARIO_UNI")
CONTRASENA_UNI = os.environ.get("CONTRASENA_UNI")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
# ======================================================

def enviar_mensaje_telegram(mensaje):
    """Envía una notificación a tu celular vía Telegram"""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Faltan credenciales de Telegram.")
        return
        
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": mensaje})
        print("¡Notificación enviada a Telegram!")
    except Exception as e:
        print(f"Error al enviar Telegram: {e}")

def extraer_texto_pdf(ruta_pdf):
    texto_completo = ""
    with pdfplumber.open(ruta_pdf) as pdf:
        for pagina in pdf.pages:
            texto_completo += pagina.extract_text() or ""
            
    # 1. Borra las fechas porque eso siempre cambia
    texto_limpio = re.sub(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}', '', texto_completo)
    
    # 2. CENSURA: Oculta tu nombre y código antes de guardar en GitHub
    texto_limpio = re.sub(r'ALUMNO\s*:\s*.*?(\s*ESPECIALIDAD)', r'ALUMNO : XXXXX\1', texto_limpio)
    texto_limpio = re.sub(r'CÓDIGO\s*:\s*.*?(\s*PLAN DE ESTUDIO)', r'CÓDIGO : XXXXX\1', texto_limpio)
    
    return texto_limpio

def realizar_login(page, context):
    print("Iniciando sesión en el portal de la UNI...")
    page.goto(URL_LOGIN)
    page.wait_for_load_state("networkidle")
    time.sleep(2)

    if page.locator("#txt-codigo").is_visible():
        page.locator("#txt-codigo").fill(USUARIO_UNI) 
        page.locator("#txt-password").fill(CONTRASENA_UNI)
        page.keyboard.press("Enter")
        page.wait_for_load_state("networkidle")
        time.sleep(3)
        context.storage_state(path=SESION_FILE)
        print("Sesión iniciada y guardada correctamente.")

def revisar_notas():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True) 
        
        if os.path.exists(SESION_FILE):
            context = browser.new_context(storage_state=SESION_FILE)
        else:
            context = browser.new_context()

        page = context.new_page()
        
        if not os.path.exists(SESION_FILE):
            realizar_login(page, context)

        print("Descargando el PDF directamente desde el enlace...")
        try:
            respuesta = context.request.get(URL_NOTAS)
            contenido = respuesta.body()

            # ESCUDO ANTI-ERROR: Si la UNI devuelve HTML (sesión vencida), renueva la sesión solo
            if not contenido.startswith(b"%PDF"):
                print("La sesión caducó o la UNI devolvió HTML. Eliminando sesión antigua...")
                if os.path.exists(SESION_FILE):
                    os.remove(SESION_FILE)
                
                context = browser.new_context()
                page = context.new_page()
                realizar_login(page, context)
                
                respuesta = context.request.get(URL_NOTAS)
                contenido = respuesta.body()

                if not contenido.startswith(b"%PDF"):
                    raise Exception("El portal de la UNI no devolvió un PDF (posible caída del sistema).")

            ruta_temporal_pdf = "temporal_notas.pdf"
            with open(ruta_temporal_pdf, "wb") as f:
                f.write(contenido)
                
            texto_nuevo = extraer_texto_pdf(ruta_temporal_pdf)
            
            if not os.path.exists(NOTAS_TXT):
                with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                    f.write(texto_nuevo)
                print("Primera ejecución completada exitosamente.")
                enviar_mensaje_telegram("🤖 Alerta Notas UNI: Sistema restablecido, datos censurados y listo para vigilar.")
            else:
                with open(NOTAS_TXT, "r", encoding="utf-8") as f:
                    texto_viejo = f.read()
                
                if texto_nuevo == texto_viejo:
                    print("=> [ALERTA] No hay cambios. Tus notas siguen siendo las mismas.")
                else:
                    print("=> [ALERTA ¡ALTA!] ¡TUS NOTAS SE HAN ACTUALIZADO EN EL SISTEMA!")
                    enviar_mensaje_telegram("🚨 ¡ALERTA! Tus notas de la UNI se han actualizado en el sistema. ¡Entra a revisar!")
                    
                    with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                        f.write(texto_nuevo)
            
            if os.path.exists(ruta_temporal_pdf):
                os.remove(ruta_temporal_pdf)

        except Exception as e:
            print(f"Hubo un problema: {e}")
            enviar_mensaje_telegram(f"⚠️ Error en el sistema de notas: {e}")

        browser.close()

if __name__ == '__main__':
    revisar_notas()
