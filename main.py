from playwright.sync_api import sync_playwright
import time
import os
import pdfplumber
import requests

# Configuraciones
SESION_FILE = "sesion_uni.json"
URL_LOGIN = "https://alumnos.uni.edu.pe/login"
URL_NOTAS = "https://alumnos.uni.edu.pe/informacion-academica/cursos/notas/reporte/20261"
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
            texto_completo += pagina.extract_text()
    return texto_completo

def revisar_notas():
    with sync_playwright() as p:
        # headless=True porque GitHub Actions no tiene pantalla visible
        browser = p.chromium.launch(headless=True) 
        
        if os.path.exists(SESION_FILE):
            context = browser.new_context(storage_state=SESION_FILE)
        else:
            context = browser.new_context()

        page = context.new_page()
        print("Verificando estado de la sesión...")
        
        # 1. Vamos al login primero para evitar el error de "Download is starting"
        page.goto(URL_LOGIN)
        page.wait_for_load_state("networkidle")
        time.sleep(2) 

        # 2. Si el cuadro de código está visible, necesitamos iniciar sesión
        if page.locator("#txt-codigo").is_visible():
            print("Sesión expirada o no existe. Iniciando sesión...")
            page.locator("#txt-codigo").fill(USUARIO_UNI) 
            page.locator("#txt-password").fill(CONTRASENA_UNI)
            page.keyboard.press("Enter")
            page.wait_for_load_state("networkidle")
            time.sleep(3)
            
            # Guardamos la sesión
            context.storage_state(path=SESION_FILE)
        else:
            print("¡Sesión activa detectada!")

        # 3. Descargamos el PDF directamente con una petición en segundo plano
        print("Descargando el PDF directamente desde el enlace...")
        try:
            respuesta = context.request.get(URL_NOTAS)
            ruta_temporal_pdf = "temporal_notas.pdf"
            
            with open(ruta_temporal_pdf, "wb") as f:
                f.write(respuesta.body())
                
            texto_nuevo = extraer_texto_pdf(ruta_temporal_pdf)
            
            if not os.path.exists(NOTAS_TXT):
                with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                    f.write(texto_nuevo)
                print("Primera ejecución. Notas guardadas para futuras comparaciones.")
                enviar_mensaje_telegram("🤖 Alerta Notas UNI: Sistema iniciado correctamente. Te avisaré cuando suban una nota.")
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
