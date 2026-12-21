"""Run inside the application container with the expected Chrome replica count."""

import asyncio
import json
import os
import sys
from urllib.request import urlopen

from testzeus_hercules.engine.remote_browser import cdp_endpoint, egress_problem
from testzeus_hercules.engine.run_graph import PlaywrightLauncher
from testzeus_hercules.kernel.settings import Settings

async def run(count):
    settings = Settings.load()
    endpoint = cdp_endpoint(os.environ)
    assert endpoint and not egress_problem(endpoint, settings.egress.policy, settings.egress.local_hosts)
    with urlopen("http://browser-broker:9222/health", timeout=5) as handle:
        assert json.load(handle)["executors"] == count

    launcher = PlaywrightLauncher(cdp_endpoint=endpoint)
    all_open = asyncio.Barrier(count)

    async def check():
        async with launcher.open(viewport=(800, 600), headless=True) as page:
            await page.goto("data:text/html,<title>Chrome smoke</title><h1>test payload</h1>")
            assert await page.title() == "Chrome smoke"
            assert await page.locator("h1").inner_text() == "test payload"
            profile = await browser_profile(page)
            await all_open.wait()
            return profile

    async with asyncio.timeout(65):
        profiles = await asyncio.gather(*(check() for _ in range(count)))
        assert len(set(profiles)) == count
        assert await check_after_disconnect(launcher) not in profiles
    print(f"{count} concurrent isolated Chromium session(s); fresh browser after disconnect")


async def check_after_disconnect(launcher):
    async with launcher.open(viewport=(800, 600), headless=True) as page:
        return await browser_profile(page)


async def browser_profile(page):
    browser = page.context.browser
    assert browser is not None
    session = await browser.new_browser_cdp_session()
    args = (await session.send("Browser.getBrowserCommandLine"))["arguments"]
    return next(arg for arg in args if arg.startswith("--user-data-dir="))


if __name__ == "__main__":
    asyncio.run(run(int(sys.argv[1])))
