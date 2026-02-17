import time
import platform
import os
import sys
from datetime import datetime, timedelta
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support import expected_conditions as EC

base_dir = os.path.dirname(os.path.abspath(__file__))
env_file_path = os.path.join(base_dir, ".env")

if os.path.exists(env_file_path):
    print(f">>> 📂 Found .env file")
    load_dotenv(dotenv_path=env_file_path, override=True) 
else:
    print(f"!!! ❌ Not found .env file, Plese check your .env file")
    sys.exit(1)

LOGIN_URL = "https://licenseportal.it.chula.ac.th"
BORROW_URL = "https://licenseportal.it.chula.ac.th/Home/Borrow"

USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")
TARGET_SOFTWARE_VALUE = os.getenv("SOFTWARE_ID")
DURATION_DAY = int(os.getenv("DURATION_DAY"))

def get_driver():
    system_name = platform.system()
    print(f">>> 🖥️ OS System: {system_name}")

    chrome_options = Options()
    chrome_options.add_argument("--headless")
    # chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1280,720")
    
    user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    chrome_options.add_argument(f"user-agent={user_agent}")

    service = None

    if system_name == "Windows":
        from webdriver_manager.chrome import ChromeDriverManager
        service = Service(ChromeDriverManager().install())
        
    else:
        chrome_options.binary_location = "/usr/bin/chromium-browser"
        service = Service("/usr/bin/chromedriver")

    return webdriver.Chrome(service=service, options=chrome_options)

def run_automation():
    driver = None
    try:
        print(">>> 🚀 Starting...")
        driver = get_driver()
        wait = WebDriverWait(driver, 20)

        print(">>> 🔐 1. Logging in...")
        driver.get(LOGIN_URL)
        
        wait.until(EC.presence_of_element_located((By.ID, "UserName"))) 
        driver.find_element(By.ID, "UserName").send_keys(USERNAME)
        driver.find_element(By.ID, "Password").send_keys(PASSWORD)
        driver.find_element(By.XPATH, "//button[@type='submit']").click()
        
        wait.until(EC.presence_of_element_located((By.CLASS_NAME, "loading"))) 
        print(f"   -> Login success")
        print(">>> 📦 2. Load borrow page...")
        driver.get(BORROW_URL)
        
        wait.until(EC.presence_of_element_located((By.ID, "ProgramLicenseID")))
        select = Select(driver.find_element(By.ID, "ProgramLicenseID"))
        select.select_by_value(TARGET_SOFTWARE_VALUE)

        today = datetime.now()
        exp = today + timedelta(days=DURATION_DAY - 1)
        str_start = today.strftime("%d/%m/%Y")
        str_end = exp.strftime("%d/%m/%Y")
        
        print(f">>> 📅 3. Enter date: {str_start} - {str_end}")
        start_input = driver.find_element(By.ID, "BorrowDateStr")
        driver.execute_script("arguments[0].removeAttribute('readonly', 0);", start_input)
        driver.execute_script("arguments[0].value = arguments[1];", start_input, str_start)
        driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", start_input)

        end_input = driver.find_element(By.ID, "ExpiryDateStr")
        driver.execute_script("arguments[0].removeAttribute('readonly', 0);", end_input)
        driver.execute_script("arguments[0].value = arguments[1];", end_input, str_end)
        driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", end_input)


        print(">>> 👆 4. Submit...")
        time.sleep(3)
        driver.find_element(By.XPATH, "//button[@type='submit']").click()

        time.sleep(5)
        if (driver.current_url == "https://licenseportal.it.chula.ac.th/Home/Index?code=Success&msg=%E0%B8%9A%E0%B8%B1%E0%B8%99%E0%B8%97%E0%B8%B6%E0%B8%81%E0%B8%82%E0%B9%89%E0%B8%AD%E0%B8%A1%E0%B8%B9%E0%B8%A5%E0%B8%AA%E0%B8%B3%E0%B9%80%E0%B8%A3%E0%B9%87%E0%B8%88") :
            print(f">>> ✅ Borrow success!")
        else :
            raise Exception("Borrow error")


    except Exception as e:
        print(f"!!! ❌ Error: {e}")
        if driver:
            try:
                driver.save_screenshot("error_log.png")
                print(">>> 📸 Screnshot error at error_log.png")
            except:
                pass

    finally:
        if driver:
            driver.quit()
            print(">>> 👋 Close program")

if __name__ == "__main__":
    run_automation()
