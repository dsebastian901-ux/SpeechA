"""Offline DOM check. Browser receives in-memory HTML with outbound access disabled."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=sys.argv[2])
        page=browser.new_page()
        page.context.set_offline(True)
        page.set_content(Path(sys.argv[1]).read_text(encoding='utf8'))
        assert page.locator('article').count()==9
        assert page.locator('article:has(mark)').count()==3
        assert page.evaluate("Array.from(document.links).every(a=>document.getElementById(a.hash.slice(1)))")
        page.locator('mark + a').first.click(timeout=3000)
        assert page.locator(':target').is_visible()
        print('Vínculos comprobados',page.locator('a').count())
        browser.close()
