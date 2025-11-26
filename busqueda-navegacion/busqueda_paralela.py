#!/usr/bin/env python3
"""
🚀 SISTEMA DE BÚSQUEDA PARALELA SINCRONIZADA CON MÉTRICAS V2
Versión: Control Total del Navegador - Máxima Estabilidad
"""

import requests
import time
import random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from pathlib import Path
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import psutil
import threading
from collections import defaultdict
import statistics

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

ADSPOWER_API = "http://localhost:50325"
ADSPOWER_API_KEY = "0cbbd771ae5f6fad7ff4917bc66c95be"

PROFILE_IDS = [
    "k178eks4",
    "k1767b9o",
    "k178dlg9",
    "k178djt6",
    "k178dfk5",
]

SEARCH_QUERY = "mejores smartphones 2025"
MAX_WORKERS = None

# ============================================================================
# SINCRONIZACIÓN GLOBAL
# ============================================================================

class SyncBarrier:
    """Barrera de sincronización dinámica para coordinar navegadores"""
    
    def __init__(self, num_threads):
        self.num_threads = num_threads
        self.counter = 0
        self.lock = threading.Lock()
        self.event = threading.Event()
        self.generation = 0
        self.active_threads = num_threads
        self.failed_threads = set()
    
    def mark_failed(self, thread_id):
        """Marca un thread como fallido y ajusta el contador"""
        with self.lock:
            if thread_id not in self.failed_threads:
                self.failed_threads.add(thread_id)
                self.active_threads -= 1
                # Si estamos esperando y ya no hay suficientes threads, liberar
                if self.counter >= self.active_threads and self.active_threads > 0:
                    self.counter = 0
                    self.generation += 1
                    self.event.set()
    
    def wait(self, timeout=30):
        """Espera hasta que todos los threads activos lleguen a este punto"""
        with self.lock:
            if self.active_threads == 0:
                return False
            
            self.counter += 1
            local_gen = self.generation
            
            if self.counter >= self.active_threads:
                # Último thread activo: libera a todos
                self.counter = 0
                self.generation += 1
                self.event.set()
                return True
        
        # Esperar a que todos lleguen (con timeout más corto)
        start_time = time.time()
        while True:
            if self.event.wait(timeout=0.1):
                with self.lock:
                    if local_gen < self.generation:
                        if self.counter == 0:
                            self.event.clear()
                        return True
            
            if time.time() - start_time > timeout:
                print(f"⚠️ Timeout en barrera - liberando...")
                with self.lock:
                    self.counter = 0
                    self.generation += 1
                    self.event.set()
                return False

# Barreras globales para cada paso
barriers = {}

# ============================================================================
# MÉTRICAS
# ============================================================================

class MetricsCollector:
    def __init__(self):
        self.metrics = defaultdict(dict)
        self.lock = threading.Lock()
        self.resource_samples = []
        self.monitoring_active = False
        self.step_times = defaultdict(list)
        
    def start_monitoring(self):
        self.monitoring_active = True
        self.monitor_thread = threading.Thread(target=self._monitor_resources, daemon=True)
        self.monitor_thread.start()
    
    def stop_monitoring(self):
        self.monitoring_active = False
        if hasattr(self, 'monitor_thread'):
            self.monitor_thread.join(timeout=2)
    
    def _monitor_resources(self):
        process = psutil.Process()
        while self.monitoring_active:
            try:
                cpu_percent = psutil.cpu_percent(interval=0.1)
                memory_info = process.memory_info()
                memory_mb = memory_info.rss / 1024 / 1024
                thread_count = threading.active_count()
                
                sample = {
                    'timestamp': time.time(),
                    'cpu_percent': cpu_percent,
                    'memory_mb': memory_mb,
                    'threads': thread_count
                }
                
                with self.lock:
                    self.resource_samples.append(sample)
                
                time.sleep(1)
            except Exception:
                break
    
    def record_time(self, profile_id, action, duration):
        with self.lock:
            if action not in self.metrics[profile_id]:
                self.metrics[profile_id][action] = []
            self.metrics[profile_id][action].append(duration)
    
    def record_step_start(self, step_name):
        """Registra cuando comienza un paso sincronizado"""
        with self.lock:
            self.step_times[step_name].append(time.time())
    
    def get_sync_stats(self):
        """Calcula estadísticas de sincronización"""
        sync_stats = {}
        with self.lock:
            for step, times in self.step_times.items():
                if len(times) > 1:
                    spread = max(times) - min(times)
                    sync_stats[step] = {
                        'spread_ms': spread * 1000,
                        'count': len(times)
                    }
        return sync_stats
    
    def get_summary(self):
        summary = {
            'per_profile': {},
            'global_stats': {},
            'resource_usage': {},
            'sync_stats': self.get_sync_stats()
        }
        
        # Por perfil
        for profile_id, actions in self.metrics.items():
            summary['per_profile'][profile_id] = {}
            for action, times in actions.items():
                if times:
                    summary['per_profile'][profile_id][action] = {
                        'min': min(times),
                        'max': max(times),
                        'avg': statistics.mean(times),
                        'median': statistics.median(times),
                        'count': len(times)
                    }
        
        # Global
        action_types = set()
        for actions in self.metrics.values():
            action_types.update(actions.keys())
        
        for action in action_types:
            all_times = []
            for profile_actions in self.metrics.values():
                if action in profile_actions:
                    all_times.extend(profile_actions[action])
            
            if all_times:
                summary['global_stats'][action] = {
                    'min': min(all_times),
                    'max': max(all_times),
                    'avg': statistics.mean(all_times),
                    'median': statistics.median(all_times),
                    'total_samples': len(all_times)
                }
        
        # Recursos
        if self.resource_samples:
            cpu_values = [s['cpu_percent'] for s in self.resource_samples]
            memory_values = [s['memory_mb'] for s in self.resource_samples]
            thread_values = [s['threads'] for s in self.resource_samples]
            
            summary['resource_usage'] = {
                'cpu': {
                    'min': min(cpu_values),
                    'max': max(cpu_values),
                    'avg': statistics.mean(cpu_values),
                },
                'memory_mb': {
                    'min': min(memory_values),
                    'max': max(memory_values),
                    'avg': statistics.mean(memory_values),
                },
                'threads': {
                    'min': min(thread_values),
                    'max': max(thread_values),
                    'avg': statistics.mean(thread_values)
                }
            }
        
        return summary

metrics = MetricsCollector()

# ============================================================================
# COMPORTAMIENTO HUMANO
# ============================================================================

class HumanBehavior:
    @staticmethod
    def pause_corta():
        time.sleep(random.uniform(0.5, 1.5))
    
    @staticmethod
    def pause_media():
        time.sleep(random.uniform(1.5, 3.0))
    
    @staticmethod
    def pause_larga():
        time.sleep(random.uniform(3.0, 5.0))
    
    @staticmethod
    def velocidad_escritura():
        return random.uniform(0.05, 0.15)

# ============================================================================
# CHROMEDRIVERS
# ============================================================================

CHROMEDRIVERS = {
    "140": Path.home() / ".chromedriver_versions" / "140" / "chromedriver",
    "141": Path.home() / ".chromedriver_versions" / "141" / "chromedriver",
    "120": Path.home() / ".chromedriver_versions" / "120" / "chromedriver",
}

print("="*80)
print("🚀 SISTEMA DE BÚSQUEDA PARALELA SINCRONIZADA V2 - ROBUSTO")
print("="*80)
print(f"\n📊 Configuración:")
print(f"   Perfiles: {len(PROFILE_IDS)}")
print(f"   Modo: CONTROL TOTAL DEL NAVEGADOR")
print(f"   Query: '{SEARCH_QUERY}'")

available_drivers = []
for version, path in CHROMEDRIVERS.items():
    if path.exists():
        available_drivers.append(version)
        print(f"   ✅ ChromeDriver {version}: Instalado")

if not available_drivers:
    print("\n❌ ERROR: No se encontró ningún ChromeDriver")
    exit(1)

# ============================================================================
# FUNCIONES
# ============================================================================

def open_profile(profile_id):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ADSPOWER_API_KEY}"
    }
    
    try:
        response = requests.get(
            f"{ADSPOWER_API}/api/v1/browser/start",
            params={"user_id": profile_id},
            headers=headers,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            if result.get('code') == 0:
                return result['data']['debug_port']
    except Exception as e:
        print(f"❌ {profile_id}: Error - {str(e)[:50]}")
    
    return None

def connect_selenium(profile_id, port):
    for version in ["141", "140", "120"]:
        path = CHROMEDRIVERS.get(version)
        if not path or not path.exists():
            continue
        
        try:
            options = webdriver.ChromeOptions()
            options.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")
            options.add_argument('--log-level=3')
            
            service = Service(executable_path=str(path), log_path=os.devnull)
            driver = webdriver.Chrome(service=service, options=options)
            _ = driver.current_url
            print(f"✅ {profile_id}: ChromeDriver {version}")
            return driver
        except Exception:
            continue
    
    return None

def prepare_browser_initial_state(driver, profile_id):
    """
    🎯 PREPARACIÓN INICIAL ROBUSTA DEL NAVEGADOR
    
    Esta función toma CONTROL TOTAL del navegador:
    1. Cierra todas las pestañas excepto UNA
    2. Cierra DevTools si está abierto
    3. Navega FORZADAMENTE a Google
    4. Verifica que todo está listo
    
    Returns:
        bool: True si exitoso, False si falló
    """
    try:
        print(f"[{profile_id}] 🔧 PREPARANDO navegador (control total)...")
        
        # PASO 1: Obtener TODAS las pestañas
        all_handles = driver.window_handles
        initial_count = len(all_handles)
        print(f"[{profile_id}]    📂 Pestañas abiertas: {initial_count}")
        
        # PASO 2: Cerrar DevTools si está presente
        devtools_closed = 0
        handles_to_close = []
        
        for handle in list(all_handles):
            try:
                driver.switch_to.window(handle)
                time.sleep(0.2)
                current_url = driver.current_url
                
                # Detectar DevTools
                if "devtools://" in current_url:
                    print(f"[{profile_id}]    🔨 DevTools detectado, marcando para cerrar...")
                    handles_to_close.append(handle)
            except Exception as e:
                print(f"[{profile_id}]    ⚠️ Error revisando pestaña: {str(e)[:40]}")
                continue
        
        # Cerrar DevTools
        for handle in handles_to_close:
            try:
                driver.switch_to.window(handle)
                driver.close()
                devtools_closed += 1
                time.sleep(0.3)
            except:
                pass
        
        if devtools_closed > 0:
            print(f"[{profile_id}]    ✅ DevTools cerrados: {devtools_closed}")
        
        # Actualizar lista de handles
        time.sleep(0.5)
        all_handles = driver.window_handles
        
        # PASO 3: Si no hay pestañas, crear una nueva
        if not all_handles:
            print(f"[{profile_id}]    ⚠️ No hay pestañas, creando una nueva...")
            driver.execute_script("window.open('about:blank');")
            time.sleep(1)
            all_handles = driver.window_handles
        
        # PASO 4: Quedarse SOLO con la PRIMERA pestaña
        if len(all_handles) > 1:
            print(f"[{profile_id}]    🔨 Cerrando {len(all_handles)-1} pestañas extra...")
            
            # Guardar la primera
            keep_handle = all_handles[0]
            
            # Cerrar todas las demás
            for handle in all_handles[1:]:
                try:
                    driver.switch_to.window(handle)
                    time.sleep(0.1)
                    driver.close()
                    time.sleep(0.2)
                except Exception as e:
                    print(f"[{profile_id}]    ⚠️ Error cerrando pestaña: {str(e)[:30]}")
                    continue
            
            # Volver a la que guardamos
            time.sleep(0.5)
            driver.switch_to.window(keep_handle)
            time.sleep(0.3)
            
            print(f"[{profile_id}]    ✅ Todas las pestañas extra cerradas")
        
        # PASO 5: Verificar que tenemos control
        final_handles = driver.window_handles
        if len(final_handles) != 1:
            print(f"[{profile_id}]    ⚠️ Advertencia: Esperaba 1 pestaña, tengo {len(final_handles)}")
        
        current_handle = driver.current_window_handle
        print(f"[{profile_id}]    📍 Handle activo: {current_handle[:8]}...")
        
        # PASO 6: FORZAR navegación a Google (CRÍTICO)
        print(f"[{profile_id}]    🌐 Navegando FORZADAMENTE a Google...")
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Navegar
                driver.get("https://www.google.com")
                
                # Esperar carga
                time.sleep(2)
                
                # Verificar que llegamos
                current_url = driver.current_url
                
                if "google" in current_url.lower():
                    print(f"[{profile_id}]    ✅ Google cargado correctamente")
                    print(f"[{profile_id}]    📍 URL: {current_url[:50]}")
                    break
                else:
                    print(f"[{profile_id}]    ⚠️ No estamos en Google (intento {attempt+1}/{max_retries})")
                    print(f"[{profile_id}]    📍 URL actual: {current_url[:60]}")
                    
                    if attempt < max_retries - 1:
                        time.sleep(1)
                        continue
                    else:
                        print(f"[{profile_id}]    ❌ No se pudo cargar Google después de {max_retries} intentos")
                        return False
                        
            except Exception as e:
                print(f"[{profile_id}]    ❌ Error navegando (intento {attempt+1}): {str(e)[:50]}")
                if attempt < max_retries - 1:
                    time.sleep(1)
                    continue
                else:
                    return False
        
        # PASO 7: Verificación final
        try:
            # Verificar que la ventana sigue existiendo
            _ = driver.current_window_handle
            
            # Verificar que podemos interactuar
            _ = driver.title
            
            print(f"[{profile_id}]    ✅ Navegador listo y verificado")
            print(f"[{profile_id}]    📊 Estado: 1 pestaña | Google cargado | Control total")
            
            return True
            
        except Exception as e:
            print(f"[{profile_id}]    ❌ Verificación final falló: {str(e)[:50]}")
            return False
            
    except Exception as e:
        print(f"[{profile_id}]    ❌ Error en preparación: {str(e)[:80]}")
        import traceback
        traceback.print_exc()
        return False

def synchronized_search(driver, profile_id, query, barrier_dict):
    """Búsqueda sincronizada - todos esperan en cada paso"""
    try:
        behavior = HumanBehavior()
        print(f"🔍 [{profile_id}] Iniciando búsqueda sincronizada")
        
        # YA NO necesitamos preparar pestaña aquí porque lo hicimos en prepare_browser_initial_state
        # El navegador ya está en Google con 1 sola pestaña
        
        # PASO 1: Localizar campo (SINCRONIZADO)
        print(f"[{profile_id}] ⏳ Esperando para localizar campo...")
        if not barrier_dict['locate'].wait():
            print(f"[{profile_id}] ⚠️ Timeout en barrera locate")
            return False
        metrics.record_step_start('locate')
        
        start_time = time.time()
        search_box = None
        
        # Verificar que seguimos en Google
        current_url = driver.current_url
        if "google" not in current_url.lower():
            print(f"[{profile_id}] ⚠️ No estamos en Google: {current_url}")
            return False
        
        # Intentar múltiples selectores
        selectors = [
            ("name", "q"),
            ("css", "textarea[name='q']"),
            ("css", "input[name='q']"),
            ("css", "[aria-label*='Buscar']"),
            ("css", "[aria-label*='Search']"),
        ]
        
        for selector_type, selector_value in selectors:
            try:
                if selector_type == "name":
                    search_box = driver.find_element(By.NAME, selector_value)
                else:
                    search_box = driver.find_element(By.CSS_SELECTOR, selector_value)
                
                if search_box:
                    print(f"[{profile_id}]    Encontrado con: {selector_type}='{selector_value}'")
                    break
            except:
                continue
        
        if not search_box:
            print(f"[{profile_id}] ❌ Campo no encontrado con ningún selector")
            return False
        
        duration = time.time() - start_time
        metrics.record_time(profile_id, 'localizar_campo', duration)
        print(f"[{profile_id}] ✅ Campo localizado ({duration:.3f}s)")
        
        # PASO 2: Click (SINCRONIZADO)
        print(f"[{profile_id}] ⏳ Esperando para hacer click...")
        if not barrier_dict['click'].wait():
            print(f"[{profile_id}] ⚠️ Timeout en barrera click")
            return False
        metrics.record_step_start('click')
        
        start_time = time.time()
        
        try:
            driver.execute_script("""
                arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});
            """, search_box)
            time.sleep(0.5)
            
            is_displayed = search_box.is_displayed()
            print(f"[{profile_id}]    Campo visible: {is_displayed}")
            
            behavior.pause_corta()
            
            # Click con JavaScript (más confiable)
            driver.execute_script("arguments[0].focus();", search_box)
            driver.execute_script("arguments[0].click();", search_box)
            
            behavior.pause_corta()
            
        except Exception as e:
            print(f"[{profile_id}] ⚠️ Error en click: {str(e)[:50]}")
            search_box.click()
            behavior.pause_corta()
        
        duration = time.time() - start_time
        metrics.record_time(profile_id, 'click_campo', duration)
        print(f"[{profile_id}] ✅ Click realizado ({duration:.3f}s)")
        
        # PASO 3: Escribir (SINCRONIZADO)
        print(f"[{profile_id}] ⏳ Esperando para escribir...")
        if not barrier_dict['type'].wait():
            print(f"[{profile_id}] ⚠️ Timeout en barrera type")
            return False
        metrics.record_step_start('type')
        
        start_time = time.time()
        
        # Limpiar campo primero
        try:
            driver.execute_script("arguments[0].value = '';", search_box)
        except:
            pass
        
        # Escribir con velocidad humana
        for i, char in enumerate(query):
            current_text = query[:i+1]
            try:
                driver.execute_script(f"arguments[0].value = '{current_text}';", search_box)
                driver.execute_script("arguments[0].dispatchEvent(new Event('input', { bubbles: true }));", search_box)
            except Exception as e:
                print(f"[{profile_id}] ⚠️ Error escribiendo char {i}: {str(e)[:30]}")
                break
            
            time.sleep(behavior.velocidad_escritura())
            
            if random.random() < 0.1:
                time.sleep(random.uniform(0.3, 0.8))
        
        # Verificar texto
        try:
            current_value = driver.execute_script("return arguments[0].value;", search_box)
            print(f"[{profile_id}]    Texto verificado: '{current_value[:20]}...'")
        except:
            pass
        
        duration = time.time() - start_time
        metrics.record_time(profile_id, 'escribir_query', duration)
        print(f"[{profile_id}] ✅ Query escrita ({duration:.3f}s)")
        
        # PASO 4: Enviar búsqueda (SINCRONIZADO)
        print(f"[{profile_id}] ⏳ Esperando para enviar...")
        if not barrier_dict['submit'].wait():
            print(f"[{profile_id}] ⚠️ Timeout en barrera submit")
            return False
        metrics.record_step_start('submit')
        
        start_time = time.time()
        behavior.pause_corta()
        driver.execute_script("""
            var form = arguments[0].closest('form');
            if (form) { form.submit(); }
        """, search_box)
        behavior.pause_larga()
        duration = time.time() - start_time
        metrics.record_time(profile_id, 'enviar_busqueda', duration)
        print(f"[{profile_id}] ✅ Búsqueda enviada ({duration:.3f}s)")
        
        # PASO 5: Verificar (SINCRONIZADO)
        print(f"[{profile_id}] ⏳ Esperando para verificar...")
        if not barrier_dict['verify'].wait():
            print(f"[{profile_id}] ⚠️ Timeout en barrera verify")
            return False
        metrics.record_step_start('verify')
        
        start_time = time.time()
        current_url = driver.current_url
        if "search" not in current_url and "q=" not in current_url:
            print(f"[{profile_id}] ⚠️ URL no detectada pero continuando")
        duration = time.time() - start_time
        metrics.record_time(profile_id, 'verificar_resultados', duration)
        print(f"[{profile_id}] ✅ Verificado ({duration:.3f}s)")
        
        # Calcular tiempo total
        total = sum(metrics.metrics[profile_id].get(action, [0])[0] 
                   for action in ['localizar_campo', 'click_campo', 'escribir_query',
                                 'enviar_busqueda', 'verificar_resultados'])
        metrics.record_time(profile_id, 'tiempo_total', total)
        
        print(f"[{profile_id}] 🎯 TIEMPO TOTAL: {total:.3f}s")
        print(f"[{profile_id}] ✅ ¡Completado!")
        
        return True
        
    except Exception as e:
        print(f"[{profile_id}] ❌ Error: {str(e)[:100]}")
        import traceback
        traceback.print_exc()
        # Marcar como fallido en todas las barreras
        for barrier in barrier_dict.values():
            barrier.mark_failed(profile_id)
        return False

# ============================================================================
# MAIN
# ============================================================================

def main():
    print(f"\n{'='*80}")
    print("🎬 INICIANDO EJECUCIÓN SINCRONIZADA V2 - ROBUSTO")
    print(f"{'='*80}\n")
    
    metrics.start_monitoring()
    execution_start = time.time()
    
    drivers = {}
    
    # Abrir perfiles
    print(f"{'='*80}")
    print(f"📂 ABRIENDO {len(PROFILE_IDS)} PERFILES")
    print(f"{'='*80}\n")
    
    for i, profile_id in enumerate(PROFILE_IDS, 1):
        print(f"[{i}/{len(PROFILE_IDS)}] {profile_id}...")
        port = open_profile(profile_id)
        if port:
            print(f"✅ Puerto {port}")
            time.sleep(2)
            driver = connect_selenium(profile_id, port)
            if driver:
                # NUEVO: Preparar el navegador ANTES de agregarlo a la lista
                print(f"\n{'='*80}")
                if prepare_browser_initial_state(driver, profile_id):
                    drivers[profile_id] = driver
                    print(f"{'='*80}\n")
                else:
                    print(f"❌ {profile_id}: Falló preparación inicial, se excluirá")
                    print(f"{'='*80}\n")
                    try:
                        driver.quit()
                    except:
                        pass
        time.sleep(1.5)
    
    print(f"\n✅ {len(drivers)}/{len(PROFILE_IDS)} listos y preparados\n")
    
    if not drivers:
        print("❌ Ningún navegador conectado")
        metrics.stop_monitoring()
        return
    
    # Crear barreras para cada paso
    num_browsers = len(drivers)
    barrier_dict = {
        'locate': SyncBarrier(num_browsers),
        'click': SyncBarrier(num_browsers),
        'type': SyncBarrier(num_browsers),
        'submit': SyncBarrier(num_browsers),
        'verify': SyncBarrier(num_browsers),
    }
    
    print(f"{'='*80}")
    print(f"🔥 BÚSQUEDA SINCRONIZADA: '{SEARCH_QUERY}'")
    print(f"⚡ {num_browsers} navegadores ejecutándose simétricamente")
    print(f"{'='*80}\n")
    
    parallel_start = time.time()
    results = {}
    
    with ThreadPoolExecutor(max_workers=num_browsers) as executor:
        future_to_profile = {
            executor.submit(synchronized_search, driver, profile_id, SEARCH_QUERY, barrier_dict): profile_id
            for profile_id, driver in drivers.items()
        }
        
        for future in as_completed(future_to_profile):
            profile_id = future_to_profile[future]
            try:
                success = future.result(timeout=120)
                results[profile_id] = success
                status = "✅" if success else "❌"
                print(f"\n{status} [{profile_id}] Terminado")
            except Exception as e:
                print(f"\n❌ [{profile_id}] Excepción: {str(e)[:50]}")
                results[profile_id] = False
                # Marcar como fallido en todas las barreras
                for barrier in barrier_dict.values():
                    barrier.mark_failed(profile_id)
    
    parallel_duration = time.time() - parallel_start
    total_execution = time.time() - execution_start
    
    metrics.stop_monitoring()
    
    print_detailed_report(results, parallel_duration, total_execution)
    
    print(f"\n{'='*80}")
    print("⏸️ Navegadores abiertos - Enter para cerrar...")
    print(f"{'='*80}")
    input()
    
    for driver in drivers.values():
        try:
            driver.quit()
        except:
            pass
    
    print("✅ Completado\n")

def print_detailed_report(results, parallel_duration, total_execution):
    print(f"\n{'='*80}")
    print("📊 REPORTE DE RENDIMIENTO SINCRONIZADO")
    print(f"{'='*80}\n")
    
    summary = metrics.get_summary()
    
    successful = sum(1 for s in results.values() if s)
    percentage = (successful/len(results)*100) if results else 0
    
    print("🎯 RESUMEN:")
    print(f"   Exitosos: {successful}/{len(results)} ({percentage:.1f}%)")
    print(f"   Tiempo paralelo: {parallel_duration:.2f}s")
    print(f"   Tiempo total: {total_execution:.2f}s")
    
    # Sincronización
    if 'sync_stats' in summary:
        print(f"\n{'='*80}")
        print("⚡ ANÁLISIS DE SINCRONIZACIÓN:")
        print(f"{'='*80}")
        for step, stats in summary['sync_stats'].items():
            print(f"\n{step}:")
            print(f"   Dispersión temporal: {stats['spread_ms']:.1f}ms")
            print(f"   (diferencia entre primero y último en ejecutar)")
    
    # Tiempos promedio
    if 'global_stats' in summary:
        print(f"\n{'='*80}")
        print("⏱️ TIEMPOS PROMEDIO:")
        print(f"{'='*80}")
        
        actions = {
            'localizar_campo': 'Localizar campo',
            'click_campo': 'Click',
            'escribir_query': 'Escribir',
            'enviar_busqueda': 'Enviar',
            'verificar_resultados': 'Verificar',
            'tiempo_total': 'TOTAL'
        }
        
        for key, name in actions.items():
            if key in summary['global_stats']:
                stats = summary['global_stats'][key]
                print(f"\n📌 {name}:")
                print(f"   Promedio: {stats['avg']:.3f}s")
                print(f"   Rango: {stats['min']:.3f}s - {stats['max']:.3f}s")
    
    # Recursos
    if 'resource_usage' in summary:
        print(f"\n{'='*80}")
        print("💻 RECURSOS:")
        print(f"{'='*80}")
        
        cpu = summary['resource_usage']['cpu']
        mem = summary['resource_usage']['memory_mb']
        
        print(f"\nCPU: {cpu['avg']:.1f}% (máx: {cpu['max']:.1f}%)")
        print(f"RAM: {mem['avg']:.1f}MB (máx: {mem['max']:.1f}MB)")
    
    # Por perfil
    print(f"\n{'='*80}")
    print("📋 POR PERFIL:")
    print(f"{'='*80}")
    
    for profile_id, actions in summary['per_profile'].items():
        status = "✅" if results.get(profile_id) else "❌"
        print(f"\n{status} {profile_id}:")
        if 'tiempo_total' in actions:
            print(f"   Total: {actions['tiempo_total']['avg']:.3f}s")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Interrumpido")
        metrics.stop_monitoring()
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        metrics.stop_monitoring()