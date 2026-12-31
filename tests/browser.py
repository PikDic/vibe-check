"""Walks through the real pages in Chrome, with a sound file as the microphone.
Usage: python tests/browser.py WAV OUT_DIR   (server on :8010, models installed)"""

import sys
import time

from playwright.sync_api import sync_playwright

WAV, OUT, SITE = sys.argv[1], sys.argv[2], "http://127.0.0.1:8010"
errors = []


def watch(page):
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def fits(page):
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), f"{page.url} scrolls sideways"


def customer_speaks(browser, link):
    phone = browser.new_context(viewport={"width": 390, "height": 780}, permissions=["microphone"])
    page = watch(phone.new_page())
    page.goto(link)
    page.wait_for_selector("#mic")
    start = time.time()
    page.click("#mic")
    page.wait_for_timeout(1700)
    page.screenshot(path=f"{OUT}/live.png")
    page.wait_for_selector("#done:not([hidden])", timeout=15000)
    print(f"tap to thank-you: {time.time() - start:.1f}s")
    page.click("#sharebox")
    page.fill("#phone", "9876543210")
    page.click("#call button")
    page.wait_for_selector("#callok:not(:empty)")
    fits(page)
    page.click("#lang")
    page.screenshot(path=f"{OUT}/hindi.png")


def customer_refuses_the_microphone(browser, link):
    page = watch(browser.new_context(viewport={"width": 360, "height": 640}).new_page())
    page.add_init_script(
        "navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('x', 'NotAllowedError'))"
    )
    page.goto(link)
    page.click("#mic")
    page.wait_for_selector("#problem:not(:empty)")
    fits(page)
    page.screenshot(path=f"{OUT}/refused.png")
    page.click("[data-face=happy]")
    page.wait_for_selector("#done:not([hidden])")


def owner_opens_a_shop(page):
    page.goto(SITE)
    page.fill("#shopname", "Ravi Salon")
    page.fill("#login", f"t{time.time()}")
    page.fill("#pw", "longenough")
    page.click("#go")
    page.wait_for_selector("#spots .sp")
    return page.get_attribute("text=Try it", "href")


def owner_reads_and_acts(page):
    page.click("#nav >> text=Today")
    page.wait_for_selector("#calllist q", timeout=60000)
    print("needs you:", page.text_content("#calllist q"))
    page.click("#crowd button")
    page.fill("#fixdid", "Added a second barber")
    page.click("#fixform button")
    page.wait_for_selector("#fixes .f1")
    page.fill("#calllist input", "Called them")
    page.click("#calllist >> text=Done")
    page.wait_for_selector("#calllist .quiet")
    page.click("#nav >> text=Reviews")
    # A clip must really play.
    page.click("#list .r > button[data-a]")
    page.wait_for_selector("#list .playing", timeout=5000)
    page.click("#list summary >> nth=0")
    page.click("#nav >> text=Ask")
    page.fill("#askname", "Meena")
    page.route("https://wa.me/**", lambda route: route.fulfill(body="whatsapp"))
    page.context.route("https://wa.me/**", lambda route: route.fulfill(body="whatsapp"))
    with page.context.expect_page() as tab:
        page.click("#askform button")
    tab.value.wait_for_url("https://wa.me/**")
    assert "Meena" in tab.value.url
    tab.value.close()
    page.wait_for_selector("#asks .a1")


with sync_playwright() as p:
    chrome = p.chromium.launch(
        executable_path="/usr/bin/google-chrome",
        args=[
            "--no-sandbox",
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={WAV}",
        ],
    )
    owner = watch(chrome.new_context(viewport={"width": 1280, "height": 900}).new_page())
    code = owner_opens_a_shop(owner)
    customer_speaks(chrome, code)
    customer_refuses_the_microphone(chrome, code)
    owner_reads_and_acts(owner)
    owner.set_viewport_size({"width": 390, "height": 844})
    for view in ("home", "reviews", "ask", "praise", "setup"):
        owner.goto(f"{SITE}/#{view}")
        owner.wait_for_timeout(200)
        fits(owner)
    chrome.close()
assert not errors, errors
print("all good")
