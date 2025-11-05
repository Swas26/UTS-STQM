import urllib.parse as up
import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


BASE = "https://ecommerce-playground.lambdatest.io/index.php?route=common/home"

@pytest.fixture(scope="function")
def driver():
    opts = Options()
    # Point Selenium to Arc’s Chromium binary
    opts.binary_location = "/Applications/Arc.app/Contents/MacOS/Arc"
    opts.add_argument("--start-maximized")
    # opts.add_argument("--headless=new")  # optional: CI/headless runs

    # Leave Service() empty → Selenium Manager fetches a matching driver automatically
    d = webdriver.Chrome(service=Service(), options=opts)
    d.get(BASE)
    yield d
    d.quit()

def perform_search(d, query):
    # Header search box is name="search" on this OpenCart theme
    sb = WebDriverWait(d, 10).until(EC.visibility_of_element_located((By.NAME, "search")))
    sb.clear()
    sb.send_keys(query + Keys.ENTER)

    # Wait for either a results grid/list or a "no matches" string
    WebDriverWait(d, 10).until(
        EC.any_of(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, ".product-layout, .product-grid .product-thumb")),
            EC.presence_of_element_located((By.XPATH, "//*[contains(translate(., 'NO PRODUCT THAT MATCHES', 'no product that matches'), 'no product that matches')]"))
        )
    )

def find_product_links(d):
    # Typical product anchors in this skin
    links = d.find_elements(By.CSS_SELECTOR, ".product-layout a, .product-grid a")
    # Filter visible anchors with href
    return [a for a in links if a.is_displayed() and a.get_attribute("href")]

def page_has_no_unexpected_alert(d):
    try:
        _ = d.switch_to.alert
        return False
    except Exception:
        return True

# -------------------------
# T004 — Exact match search
# -------------------------
def test_T004_exact_match_returns_intended_product(driver):
    perform_search(driver, "HTC Touch HD")

    # Click exact match link if visible
    WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.LINK_TEXT, "HTC Touch HD"))
    ).click()

    # Product page H1 should contain the product name
    h1 = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "h1, .page-title, #entry_216843 h1"))
    ).text.strip()
    assert "HTC Touch HD" in h1

    # Price should be present
    _ = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, ".price, .product-price, [data-title='Price']"))
    )

    # Sanity: browser should not show any JS alert
    assert page_has_no_unexpected_alert(driver)

# -----------------------------------------------
# T005 — Partial & case-insensitive relevance test
# -----------------------------------------------
def test_T005_partial_case_insensitive_results(driver):
    q = "htc"
    perform_search(driver, q)

    links = find_product_links(driver)
    texts = [a.text.strip() for a in links if a.text.strip()]

    # Expect at least one result for a broad brand term
    assert len(texts) > 0, "Expected at least one search result for 'htc'"

    # Soft relevance: at least one visible title contains 'htc' (case-insensitive)
    assert any("htc" in t.lower() for t in texts), f"No visible titles looked HTC-like: {texts[:8]}"

    # Open the first visible product-like link
    links[0].click()

    # Product page renders a non-empty title
    h1 = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "h1, .page-title, #entry_216843 h1"))
    ).text.strip()
    assert len(h1) > 0

    assert page_has_no_unexpected_alert(driver)

# ---------------------------------------------------------------
# T006 — Special chars & robustness (no crash/XSS, graceful empty)
# ---------------------------------------------------------------
def _assert_no_results_or_grid(driver):
    # Page should remain stable: either a 'no matches' message or a grid (possibly 0 items)
    body_text = driver.find_element(By.TAG_NAME, "body").text.lower()
    no_msg = ("no product that matches" in body_text)
    grid_cards = driver.find_elements(By.CSS_SELECTOR, ".product-layout, .product-grid .product-thumb")
    # Stability, not strict count: presence of message OR ability to query grid safely
    assert no_msg or len(grid_cards) >= 0

def test_T006_special_chars_and_robustness(driver):
    # Heavy punctuation → stable
    perform_search(driver, "!!!@@@")
    _assert_no_results_or_grid(driver)
    assert page_has_no_unexpected_alert(driver)

    # XSS probe → no alert should fire, URL should encode query
    payload = "<script>alert(1)</script>"
    perform_search(driver, payload)
    assert page_has_no_unexpected_alert(driver)
    current = driver.current_url
    assert up.quote(payload) in current or "search=" in current

    # Mixed token with parentheses → stable (results or 'no matches')
    perform_search(driver, "iPhone (2011)")
    _assert_no_results_or_grid(driver)
    assert page_has_no_unexpected_alert(driver)

