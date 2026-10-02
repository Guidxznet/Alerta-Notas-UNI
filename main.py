from playwright.sync_api import sync_playwright
import time
import os
import pdfplumber
import requests
import re

SESION_FILE = "sesion_uni.json"
URL_LOGIN = "https://alumnos.uni.edu.pe/login"

# Revisa si la URL con 20262 es la que realmente usas en tu navegador
URL_NOTAS = "https://alumnos.uni.edu.pe/informacion-academica/cursos/notas/reporte/20262"
NOTAS_TXT = "notas_anteriores.txt"

USUARIO_UNI = os.environ.get("USUARIO_UNI")
CONTRASENA_UNI = os.environ.get("CONTRASENA_UNI")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

def enviar_mensaje_telegram(mensaje):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": mensaje})
    except Exception as e:
        print(f"Error Telegram: {e}")

def extraer_texto_pdf(ruta_pdf):
    texto_completo = ""
    with pdfplumber.open(ruta_pdf) as pdf:
        for pagina in pdf.pages:
            texto_completo += pagina.extract_text() or ""
            
    texto_limpio = re.sub(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}', '', texto_completo)
    texto_limpio = re.sub(r'ALUMNO\s*:\s*.*?(\s*ESPECIALIDAD)', r'ALUMNO : XXXXX\1', texto_limpio)
    texto_limpio = re.sub(r'CÓDIGO\s*:\s*.*?(\s*PLAN DE ESTUDIO)', r'CÓDIGO : XXXXX\1', texto_limpio)
    return texto_limpio

def realizar_login(page, context):
    print("Navegando a la página de Login...")
    page.goto(URL_LOGIN)
    page.wait_for_load_state("networkidle")
    time.sleep(2)

    if page.locator("#txt-codigo").is_visible():
        print("Ingresando credenciales...")
        page.locator("#txt-codigo").fill(USUARIO_UNI) 
        page.locator("#txt-password").fill(CONTRASENA_UNI)
        page.keyboard.press("Enter")
        page.wait_for_load_state("networkidle")
        time.sleep(4)
        context.storage_state(path=SESION_FILE)
        print("Sesión guardada.")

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

        print("Solicitando PDF de notas...")
        try:
            respuesta = context.request.get(URL_NOTAS)
            contenido = respuesta.body()

            if not contenido.startswith(b"%PDF"):
                print("⚠️ La respuesta NO es un PDF.")
                print(f"Código de estado HTTP: {respuesta.status}")
                
                # Muestra los primeros 300 caracteres del HTML devuelto para saber qué es
                texto_html = contenido.decode('utf-8', errors='ignore')[:300]
                print(f"Contenido devuelto por la UNI:\n{texto_html}")

                # Intentamos renovar la sesión una vez más
                if os.path.exists(SESION_FILE):
                    os.remove(SESION_FILE)
                
                context = browser.new_context()
                page = context.new_page()
                realizar_login(page, context)
                
                respuesta = context.request.get(URL_NOTAS)
                contenido = respuesta.body()

                if not contenido.startswith(b"%PDF"):
                    html_reintento = contenido.decode('utf-8', errors='ignore')[:200]
                    raise Exception(f"La UNI devolvió HTML (Status {respuesta.status}): {html_reintento}")

            ruta_temporal_pdf = "temporal_notas.pdf"
            with open(ruta_temporal_pdf, "wb") as f:
                f.write(contenido)
                
            texto_nuevo = extraer_texto_pdf(ruta_temporal_pdf)
            
            if not os.path.exists(NOTAS_TXT):
                with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                    f.write(texto_nuevo)
                enviar_mensaje_telegram("🤖 Alerta Notas UNI: Conexión restablecida con éxito.")
            else:
                with open(NOTAS_TXT, "r", encoding="utf-8") as f:
                    texto_viejo = f.read()
                
                if texto_nuevo != texto_viejo:
                    enviar_mensaje_telegram("🚨 ¡ALERTA! Tus notas de la UNI se han actualizado en el sistema.")
                    with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                        f.write(texto_nuevo)
            
            if os.path.exists(ruta_temporal_pdf):
                os.remove(ruta_temporal_pdf)

        except Exception as e:
            print(f"Error detallado: {e}")
            enviar_mensaje_telegram(f"⚠️ Error en el portal de notas: {e}")

        browser.close()

if __name__ == '__main__':
    revisar_notas()
