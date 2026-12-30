"""Run after web build. Only --create writes a fresh local EDA project."""

import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from zipfile import ZipFile

from playwright.sync_api import sync_playwright


def smoke(create, cascade, reduced=False, ti=False, tree=False):
    ti = ti or tree
    if ti and reduced:
        raise ValueError("TI_BENCH_RANGE")
    with tempfile.TemporaryDirectory() as t:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "apps.api.src.main:app",
                "--port",
                "18767",
                "--log-level",
                "error",
            ],
            env={**os.environ, "PT_HOME": t},
        )
        try:
            url = "http://127.0.0.1:18767/"
            for _ in range(300):
                if server.poll() is not None:
                    raise RuntimeError("SERVER")
                try:
                    urllib.request.urlopen(url, timeout=2).close()
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("STARTUP")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page(viewport={"width": 1550, "height": 980})
                page.set_default_timeout(45000)
                page.on("pageerror", lambda e: print(e))
                page.goto(url)
                page.get_by_text("多轨实验台", exact=True).click()
                if cascade:
                    page.get_by_text("填入级联示例", exact=False).click()
                if reduced:
                    page.get_by_label("5 V 负载 mA", exact=True).fill("680" if cascade else "630")
                page.get_by_text("计算多轨预算").click()
                page.get_by_text("限流与补偿选料").click()
                page.get_by_text("40 个器件" if reduced else "41 个器件", exact=False).wait_for()
                page.get_by_text("C1849463", exact=True).wait_for()
                tree_button = page.get_by_text("三轨官方模型仿真与修正", exact=True)
                assert tree_button.count() == int(not reduced)
                if ti:
                    endpoint = "ti-tree" if tree else "ti"
                    with page.expect_response(
                        "**/api/v1/tree/" + endpoint, timeout=22200000 if tree else 11100000
                    ) as response:
                        if tree:
                            tree_button.click()
                        else:
                            page.get_by_text("TPS54202 官方仿真与修正", exact=True).click()
                    record = response.value.json()
                    print(record.get("trials", record.get("code")), flush=True)
                    assert record.get("draft") and record["trials"][-1]["result"]["passed"]
                    page.get_by_text("下载官方仿真记录", exact=True).wait_for()
                with page.expect_download() as csv:
                    page.get_by_text("下载 BOM.csv").click()
                data = csv.value.path().read_bytes()
                assert b"TPS259570DSGR" in data and b"BUCK_EN" in data
                assert b"C73142" in data and b"KF301-5.0-2P" in data
                assert (b"4=V33" in data) == cascade
                assert data.count(b",C2932477,") == (5 if reduced else 6)
                if ti:
                    assert data == b"\xef\xbb\xbf" + record["draft"]["bomCsv"].encode()
                else:
                    assert data.count(b",C2991172,") == (2 if reduced else 0)
                if create:
                    with page.expect_download(timeout=420000) as package:
                        page.get_by_text("生成限流稿 .eprj3 + BOM").click()
                    with ZipFile(package.value.path()) as archive:
                        assert archive.read("BOM.csv") == data
                        assert any(n.endswith(".eprj3") for n in archive.namelist())
                    print(package.value.suggested_filename)
                page.get_by_text("恢复原始候选").click()
                assert not page.get_by_text("下载 BOM.csv").count()
                browser.close()
                print("PROTECTED_BROWSER_PASS")
        finally:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--cascade", action="store_true")
    parser.add_argument("--reduced", action="store_true")
    parser.add_argument("--ti", action="store_true")
    parser.add_argument("--ti-tree", action="store_true")
    args = parser.parse_args()
    smoke(args.create, args.cascade, args.reduced, args.ti, args.ti_tree)
