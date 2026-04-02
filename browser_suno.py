import sys
import time
import asyncio
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from suno_constants import *

class BrowserSunoSession:
    """
    Browser-based Suno AI scraping session.
    Uses a SEPARATE Chrome profile (chrome_suno_profile/) so the user
    can manually log into Suno once.
    """

    def __init__(self, headless=False):
        self.options = webdriver.ChromeOptions()
        if headless:
            self.options.add_argument('--headless=new')
        self.options.add_argument('--no-sandbox')
        self.options.add_argument('--disable-dev-shm-usage')
        self.options.add_argument('--disable-gpu')
        self.options.add_argument('--window-size=1920,1080')
        self.options.add_argument('--disable-background-timer-throttling')
        self.options.add_argument('--disable-renderer-backgrounding')
        self.options.add_argument('--disable-backgrounding-occluded-windows')
        self.options.add_argument('--renderer-process-limit=1')
        self.options.add_argument('--log-level=3')
        
        # Anti-detection
        self.options.add_argument('--disable-blink-features=AutomationControlled')
        self.options.add_experimental_option('excludeSwitches', ['enable-automation'])
        self.options.add_experimental_option('useAutomationExtension', False)

        import os
        self.bot_profile_dir = os.path.abspath(
            os.path.join(os.getcwd(), 'chrome_suno_profile')
        )
        self.options.add_argument(f'user-data-dir={self.bot_profile_dir}')

        self.is_ready = False
        self.init_error = None

        print(f'[SUNO] Launching Suno Session (Profile: {self.bot_profile_dir})...', flush=True)
        try:
            self.driver = webdriver.Chrome(options=self.options)
        except Exception as e:
            self.init_error = str(e)
            print(f'[SUNO] Failed to launch: {e}', flush=True)
            return

        self.driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        self.driver.get(BASE_URL)
        time.sleep(5)

        try:
            # Wait for any significant UI element that implies the page loaded
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.TAG_NAME, 'button'))
            )
            print('[SUNO] Suno interface loaded successfully.', flush=True)
            self.is_ready = True
        except TimeoutException:
            print('[SUNO] WARNING: Suno did not load fully in time. Ensure you are logged in.', flush=True)

    def _ensure_custom_mode(self, custom: bool):
        """Toggle custom mode on or off. Suno has a toggle switch."""
        try:
            # Look for the Custom mode toggle. It usually says "Custom" next to a switch.
            toggles = self.driver.find_elements(By.CSS_SELECTOR, "div[role='switch'], button[role='switch']")
            if not toggles:
                # Fallback: look for text "Custom"
                lbls = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Custom')]")
                for lbl in lbls:
                    try:
                        lbl.click()
                        time.sleep(1)
                        break
                    except:
                        pass
                return

            # If we found standard switches, assume the Custom switch is there.
            # In Suno UI, there feels like one main switch for "Custom Mode" and one for "Instrumental".
            # We can use JS to check state.
            for toggle in toggles:
                # naive approach: click if its aria-checked doesn't match
                # Suno's custom toggle might not have a clear label. Let's rely on looking for "Style of Music" input.
                pass
        except Exception as e:
            print(f"[SUNO] Error ensuring custom mode: {e}", flush=True)
    def get_all_songs(self):
        try:
            time.sleep(2)
            rowgroup = self.driver.find_element(By.CSS_SELECTOR, "div[role='rowgroup']")
            children = rowgroup.find_elements(By.XPATH, "./*")
            print("Child count:", len(children), flush=True)
            songs = []
            for el in children:
                try:
                    text = el.text
                    if "v4.5-all" in text:
                        lines = [ln.strip() for ln in text.split('\n') if ln.strip()]
                        if lines:
                            songs.append(lines[0])
                except:
                    pass
            return songs
        except Exception as e:
            print(f"[SUNO] Error getting songs: {e}", flush=True)
            return []

            
        
        
    def download_song(self):
        """Scrape the latest generated song's audio URL."""
        try:
            print("[SUNO] Waiting for new song DOM element with 'v4.5-all' tag...", flush=True)
            for _ in range(15):
                time.sleep(2)
                rowgroup = self.driver.find_element(By.CSS_SELECTOR, "div[role='rowgroup']")
                children = rowgroup.find_elements(By.XPATH, "./*")
                for el in children:
                    try:
                        text = el.text
                        if "v4.5-all" in text:
                            link = el.find_element(By.XPATH, ".//a[contains(@href,'/song/')]")
                            href = link.get_attribute("href")
                            song_id = href.split("/")[-1]
                            url = f"https://cdn1.suno.ai/{song_id}.mp3"
                            return url
                    except:
                        pass
            return ""
        except Exception as e:
            print(f"[SUNO] Error getting songs for download: {e}", flush=True)
            return ""


    def generate_song_sync(self, prompt: str = "", title: str = "", style: str = "", lyrics: str = "", instrumental: bool = False, timeout: int = 300) -> dict:
        """
        Synchronously generates a song on Suno.
        If style/lyrics are provided, tries Custom Flow.
        Otherwise tries normal prompt.
        """
        if not getattr(self, 'is_ready', False):
             return {"error": "Suno session is not authenticated or failed to load."}

        print(f"[SUNO] Generating song: Title: {title}, Style: {style}", flush=True)
        
        try:
            self.driver.current_url
        except:
             return {"error": "Browser closed or crashed."}

        # Navigate to create to reset UI
        self.driver.get(BASE_URL)
        time.sleep(2)

        try:
            
                # Custom Mode
            print("[SUNO] Setting to Custom Mode...", flush=True)
            # Ensure custom mode is clicked using native Selenium interaction to bypass CSP
            try:
                custom_tabs = self.driver.find_elements(By.XPATH, "//*[text()='Custom']")
                for tab in custom_tabs:
                    try:
                        tab.click()
                        break
                    except:
                        pass
            except Exception as e:
                print(f"[SUNO] Error setting custom mode: {e}", flush=True)

            time.sleep(1)

            # Instrumental toggle
            if instrumental:
                try:
                    inst_tabs = self.driver.find_elements(By.XPATH, "//*[text()='Instrumental']")
                    for tab in inst_tabs:
                        if tab.tag_name.lower() != 'style':
                            try:
                                tab.click()
                                break
                            except:
                                pass
                except Exception as e:
                    print(f"[SUNO] Error setting instrumental mode: {e}", flush=True)
                time.sleep(0.5)
            else:
                # Fill lyrics if not instrumental
                if lyrics:
                    try:
                        # Use user-provided constant: Costom_lyrics_textarea (0)
                        textareas = self.driver.find_elements(By.TAG_NAME, 'textarea')
                        if len(textareas) > Costom_lyrics_textarea:
                            txt = textareas[Costom_lyrics_textarea]
                            txt.clear()
                            txt.send_keys(lyrics)
                    except Exception as e:
                        print(f"[SUNO] Error filling lyrics: {e}", flush=True)

            # Fill Style
            if style:
                try:
                    # Use user-provided constant: costom_style_textarea (1)
                    textareas = self.driver.find_elements(By.TAG_NAME, 'textarea')
                    if len(textareas) > costom_style_textarea:
                        txt = textareas[costom_style_textarea]
                        txt.clear()
                        txt.send_keys(style)
                except Exception as e:
                    print(f"[SUNO] Error filling style: {e}", flush=True)
            
            # Fill Title
            if title:
                try:
                    # Use user-provided constant: title_song_box ("input[placeholder='Song Title (Optional)']")
                    title_input = self.driver.find_element(By.CSS_SELECTOR, title_song_box)
                    # self.driver.execute_script("console.log(title_input);")
                    print(title_input)
                    title_input.clear()
                    title_input.send_keys(title)
                except Exception as e:
                    print(f"[SUNO] Error filling title: {e}", flush=True)

            # Click Create
            try:
                # Use user-provided constant: create_button ("button[aria-label='Create Song']")
                btn = self.driver.find_element(By.CSS_SELECTOR, create_button)
                btn.click()
            except Exception as e:
                print(f"[SUNO] Error clicking Create button: {e}", flush=True)
            
            # Wait for audio to be generated
            time.sleep(120)
            audio_url = self.download_song()

            if not audio_url:
                return {"error": "Timeout waiting for song generation or failed to grab URL."}
            
            print(f"[SUNO] Grabbed audio URL: {audio_url}. Waiting for full generation...", flush=True)

            # Download the audio file, ensuring it's fully generated
            audio_bytes = b""
            download_timeout = 180
            dl_start = time.time()
            
            while time.time() - dl_start < download_timeout:
                try:
                    res = requests.get(audio_url, headers={
                        "User-Agent": self.driver.execute_script("return navigator.userAgent;")
                    }, timeout=30)
                    
                    if res.status_code == 200:
                        audio_bytes = res.content
                        size_kb = len(audio_bytes) / 1024
                        print(f"[SUNO] Downloaded {size_kb:.1f} KB...", flush=True)
                        
                        # Suno songs are usually 2+ minutes (2-4 MB). 
                        # If it's very small (< 500KB), it's just the initial buffer/chunk.
                        if size_kb > 500:
                            print(f"[SUNO] File seems complete ({size_kb:.1f} KB).", flush=True)
                            break
                        else:
                            print(f"[SUNO] File too small ({size_kb:.1f} KB), likely still generating. Waiting 10s...", flush=True)
                    else:
                        print(f"[SUNO] Download status {res.status_code}. Waiting 10s...", flush=True)
                except Exception as e:
                    print(f"[SUNO] Download error: {e}. Waiting 10s...", flush=True)
                
                # Check if UI threw an explicit error
                err_check = self.driver.execute_script("return document.body.innerText.includes('generation failed');")
                if err_check:
                    return {"error": "Suno UI reported a generation failure."}

                time.sleep(10)
            else:
                return {"error": "Timeout waiting for the full audio file to be rendered by Suno."}

            return {
                "title": title or "Suno Generated Song",
                "audio_bytes": audio_bytes,
                "url": audio_url
            }

        except Exception as e:
            return {"error": f"Exception during Suno interaction: {e}"}

    async def generate_song_async(self, prompt="", title="", style="", lyrics="", instrumental=False, timeout=300) -> dict:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, lambda: self.generate_song_sync(prompt, title, style, lyrics, instrumental, timeout)
        )

    def close(self):
        try:
            self.driver.quit()
        except:
            pass
