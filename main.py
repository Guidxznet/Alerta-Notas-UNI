from playwright.sync_api import sync_playwright
import time
import os
import pdfplumber
import requests
import re

# Configuraciones
SESION_FILE = "sesion_uni.json"
URL_LOGIN = "https://alumnos.uni.edu.pe/login"
URL_NOTAS = "https://alumnos.uni.edu.pe/informacion-academica/cursos/notas/reporte/20262"
NOTAS_TXT = "notas_anteriores.txt"

# Firma de navegador real para evitar bloqueos
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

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
            
    # 1. Filtro de fecha y hora que cambia constantemente
    texto_limpio = re.sub(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}', '', texto_completo)
    
    # 2. Filtro de privacidad (Censura nombre y código)
    texto_limpio = re.sub(r'ALUMNO\s*:\s*.*?(\s*ESPECIALIDAD)', r'ALUMNO : XXXXX\1', texto_limpio)
    texto_limpio = re.sub(r'CÓDIGO\s*:\s*.*?(\s*PLAN DE ESTUDIO)', r'CÓDIGO : XXXXX\1', texto_limpio)
    
    return texto_limpio

def realizar_login(page, context):
    print("Iniciando sesión en el portal de la UNI...")
    page.goto(URL_LOGIN, wait_until="networkidle")
    time.sleep(2)

    if page.locator("#txt-codigo").is_visible():
        print("Ingresando credenciales...")
        page.locator("#txt-codigo").fill(USUARIO_UNI) 
        page.locator("#txt-password").fill(CONTRASENA_UNI)
        time.sleep(1)
        
        btn_login = page.locator("button[type='submit']")
        if btn_login.count() > 0 and btn_login.first.is_visible():
            btn_login.first.click()
        else:
            page.keyboard.press("Enter")
            
        page.wait_for_load_state("networkidle")
        time.sleep(3)
        
        context.storage_state(path=SESION_FILE)
        print("Sesión iniciada y guardada correctamente.")

def obtener_pdf_notas(page):
    print(f"Navegando directamente al reporte: {URL_NOTAS}...")
    respuesta = page.goto(URL_NOTAS, wait_until="commit")
    time.sleep(2)
    if respuesta:
        contenido = respuesta.body()
        if contenido.startswith(b"%PDF"):
            return contenido
    return None

def revisar_notas():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-blink-features=AutomationControlled"]
        ) 
        
        if os.path.exists(SESION_FILE):
            context = browser.new_context(storage_state=SESION_FILE, user_agent=USER_AGENT)
        else:
            context = browser.new_context(user_agent=USER_AGENT)

        page = context.new_page()

        try:
            if not os.path.exists(SESION_FILE):
                realizar_login(page, context)

            pdf_bytes = obtener_pdf_notas(page)

            # Si la sesión expira o redirige a login, limpiamos y reintentamos desde cero
            if not pdf_bytes:
                print("Sesión expirada o redirigida. Reintentando login desde cero...")
                if os.path.exists(SESION_FILE):
                    os.remove(SESION_FILE)
                
                context = browser.new_context(user_agent=USER_AGENT)
                page = context.new_page()
                realizar_login(page, context)
                pdf_bytes = obtener_pdf_notas(page)

            if not pdf_bytes:
                raise Exception("El servidor no devolvió el PDF de notas tras el inicio de sesión.")

            ruta_temporal_pdf = "temporal_notas.pdf"
            with open(ruta_temporal_pdf, "wb") as f:
                f.write(pdf_bytes)
                
            texto_nuevo = extraer_texto_pdf(ruta_temporal_pdf)
            
            if not os.path.exists(NOTAS_TXT):
                with open(NOTAS_TXT, "w", encoding="utf-8") as f:
                    f.write(texto_nuevo)
                print("Primera ejecución completada exitosamente.")
                enviar_mensaje_telegram("🤖 Alerta Notas UNI: Sistema activado correctamente para el ciclo 20262.")
            else:
                with open(NOTAS_TXT, "r", encoding="utf-8") as f:
                    texto_viejo = f.read()
                
                if texto_nuevo == texto_viejo:
                    print("=> [ALERTA] No hay cambios en las notas.")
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
