"""Captures d'écran de l'interface pour le rapport (report/images/ihm_*.png).

Lance Streamlit en arrière-plan, ouvre chaque page dans Firefox sans fenêtre
(Selenium + geckodriver), clique sur le bouton de résolution quand il y en a un,
attend la fin du calcul puis enregistre l'image.

Prérequis (hors requirements.txt, seulement pour ce script) :
    pip install selenium      # + Firefox et geckodriver installés
Utilisation :
    python scripts/capturer_ecrans.py              # toutes les pages
    python scripts/capturer_ecrans.py Home Recharge
Firefox installé en snap (Ubuntu) : indiquer le vrai binaire et le pilote snap,
    FIREFOX_BIN=/snap/firefox/current/usr/lib/firefox/firefox \
    GECKODRIVER=/snap/bin/geckodriver python scripts/capturer_ecrans.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "report" / "images"
PORT = 8599
URL = f"http://localhost:{PORT}"

# (nom de l'image, chemin d'URL, texte du bouton à cliquer ou None, secondes max de calcul,
#  [option du 2e menu déroulant à choisir avant de cliquer])
CAPTURES = [
    ("Home", "", "Tout résoudre", 300),
    ("Home_S3", "", "Tout résoudre", 300, "S3"),
    ("Budget", "Budget", "3. Résoudre", 120),
    ("Evacuation", "Evacuation", None, 180),
    ("Capteurs", "Capteurs", None, 120),
    ("Bases", "Bases", None, 180),
    ("Ordonnancement", "Ordonnancement", None, 180),
    ("Energie", "Energie", "3. Résoudre", 60),
    ("Tournees", "Tournees", None, 120),
    ("Recharge", "Recharge", None, 180),
    ("Dashboard", "Dashboard", None, 60),
]


def _attendre_serveur(delai: float = 60) -> None:
    fin = time.time() + delai
    while time.time() < fin:
        try:
            urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("Streamlit n'a pas démarré.")


def _calcul_fini(driver) -> bool:
    """Plus de spinner ni d'indicateur « Running » de Streamlit."""
    occupe = driver.find_elements(By.CSS_SELECTOR, '[data-testid="stSpinner"]')
    statut = driver.find_elements(By.CSS_SELECTOR, '[data-testid="stStatusWidget"]')
    return not occupe and not any("Running" in s.text for s in statut)


def _attendre_calcul(driver, delai: float) -> None:
    time.sleep(2)
    try:
        WebDriverWait(driver, delai, poll_frequency=1).until(_calcul_fini)
    except TimeoutException:
        print("  (calcul encore en cours, capture quand même)")
    time.sleep(8)  # cartes Folium (iframe) et graphiques Plotly


def _choisir(driver, option: str) -> None:
    """Choisit `option` dans le 2e menu déroulant de la page (le scénario sur l'accueil)."""
    menus = driver.find_elements(By.CSS_SELECTOR, '[data-testid="stSelectbox"]')
    menus[1].click()
    time.sleep(1)
    driver.find_element(By.XPATH, f"//*[@role='option'][starts-with(normalize-space(), '{option}')]").click()
    time.sleep(2)


def capturer(driver, nom: str, chemin: str, bouton: str | None, delai: float,
             option: str | None = None) -> Path:
    driver.get(f"{URL}/{chemin}")
    WebDriverWait(driver, 60).until(
        lambda d: d.find_elements(By.CSS_SELECTOR, "h1"))
    _attendre_calcul(driver, delai)
    if option:
        _choisir(driver, option)
    if bouton:
        try:
            driver.find_element(By.XPATH, f"//button[normalize-space()='{bouton}']").click()
            _attendre_calcul(driver, delai)
        except NoSuchElementException:
            print(f"  bouton « {bouton} » introuvable")
    fichier = SORTIE / f"ihm_{nom.lower()}.png"
    driver.save_screenshot(str(fichier))
    return fichier


def main(noms: list[str]) -> None:
    choisies = [c for c in CAPTURES if not noms or c[0] in noms]
    serveur = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(RACINE / "app" / "Home.py"),
         "--server.headless", "true", "--server.port", str(PORT),
         "--browser.gatherUsageStats", "false"],
        cwd=RACINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--width=1600")
    options.add_argument("--height=1500")
    driver = None
    try:
        _attendre_serveur()
        if os.environ.get("FIREFOX_BIN"):
            options.binary_location = os.environ["FIREFOX_BIN"]
        service = Service(os.environ["GECKODRIVER"]) if os.environ.get("GECKODRIVER") else None
        driver = webdriver.Firefox(options=options, service=service)
        driver.set_window_size(1600, 1500)
        for nom, *reste in choisies:
            print(f"{nom}…")
            print(f"  -> {capturer(driver, nom, *reste).relative_to(RACINE)}")
    finally:
        if driver is not None:
            driver.quit()
        serveur.terminate()
        serveur.wait(timeout=10)


if __name__ == "__main__":
    main(sys.argv[1:])
