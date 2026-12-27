import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as t:
    p = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "apps.api.src.main:app",
            "--port",
            "18765",
            "--log-level",
            "error",
        ],
        env={**os.environ, "PT_HOME": t},
    )
    try:
        url = "http://127.0.0.1:18765/"
        for _ in range(600):
            if p.poll() is not None:
                raise RuntimeError("server failed")
            try:
                urllib.request.urlopen(url)
                break
            except OSError:
                time.sleep(0.2)
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome")
            page = b.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(60000)
            page.on("pageerror", lambda e: print(e))
            page.goto(url)
            page.get_by_text("新建设计", exact=True).click()
            page.get_by_placeholder("工程名称").fill("控制板")
            page.get_by_text("创建工程", exact=True).click()
            for i, v in enumerate(["9", "12", "16", "5", "0.8"]):
                page.locator("label input").nth(i).fill(v)
            page.get_by_text("保存草稿").click()
            page.get_by_text("草稿已保存", exact=False).wait_for()
            page.reload()
            page.locator("select").select_option(label="控制板")
            page.get_by_text("已打开", exact=False).wait_for()
            assert page.locator("label input").nth(4).input_value() == "0.8"
            page.get_by_text("运行 Buck 初筛").click()
            page.get_by_text("反馈误差超限", exact=False).wait_for()
            page.get_by_text("反馈上臂", exact=True).click()
            page.get_by_text("工况详情").wait_for()
            page.get_by_text("关闭", exact=True).click()
            page.locator("label input").nth(0).fill("4")
            assert page.locator(".summary").count() == 0
            page.get_by_text("运行 Buck 初筛").click()
            page.get_by_text("输入跨越输出", exact=False).wait_for()
            page.on("dialog", lambda dialog: dialog.accept())
            page.reload()
            page.get_by_text("载入示例").click()
            page.get_by_text("运行 Buck 初筛").click()
            page.get_by_text("反馈误差超限", exact=False).wait_for()
            page.get_by_text("查看物料复算").click()
            page.get_by_text("待补证据", exact=True).wait_for()
            page.get_by_text("静态反馈 · 算式通过").wait_for()
            page.get_by_text("C3936603", exact=True).wait_for()
            page.get_by_text("C191884", exact=True).wait_for()
            page.get_by_text("当前诊断组", exact=False).wait_for()
            with page.expect_download() as info:
                page.get_by_text("导出草稿 CSV").click()
            assert info.value.path().read_bytes().startswith(b"\xef\xbb\xbf")
            assert b"C3936603" in info.value.path().read_bytes()
            page.screenshot(path="docs/milestones/M6/workbench.png")
            page.get_by_text("引脚与网络", exact=True).click()
            page.get_by_role("button", name="R3.2", exact=True).click()
            assert page.locator(".netRow button[aria-pressed=true]").all_text_contents() == [
                "R3.2",
                "R3.1",
            ]
            page.screenshot(path="docs/milestones/M6/connectivity.png")
            with page.expect_download() as info:
                page.get_by_text("导出诊断 JSON").click()
            projection = json.loads(info.value.path().read_bytes())
            assert projection["nc"] == ["U1.5"] and len(projection["nets"]) == 7
            Path("docs/milestones/M6/diagnostic.json").write_bytes(info.value.path().read_bytes())
            page.get_by_text("符号布局", exact=True).click()
            assert page.locator(".symbols svg rect").count() == 11
            assert page.locator(".symbols svg circle").count() == 25
            page.screenshot(path="docs/milestones/M6/layout.png")
            page.get_by_role("button", name="FB_MID", exact=True).click()
            assert set(page.locator(".pinFilter span").inner_text().split(" · ")) == {"R1.2", "R3.1"}
            page.get_by_text("返回网络表").click()
            page.get_by_text("返回物料表").click()
            page.get_by_text("封装与工况核验").click()
            page.get_by_text("待测 36").wait_for()
            with page.expect_download() as csv:
                page.get_by_text("下载测量模板").click()
            template = csv.value.path().read_bytes()
            assert b"point_36" in template
            page.screenshot(path="docs/milestones/M6/bench.png")
            upload = page.locator('input[type="file"]')
            upload.set_input_files({"name": "bad.csv", "mimeType": "text/csv", "buffer": b"wrong"})
            page.get_by_text("CSV_HEADER", exact=False).wait_for()
            upload.set_input_files({"name": "valid.csv", "mimeType": "text/csv", "buffer": template})
            page.get_by_text("正在校验").wait_for(state="hidden")
            page.get_by_text("导出核验结果").click()
            assert not page.get_by_role("alert").count()
            raw = b"synthetic regression fixture"
            lines = template.decode("utf-8-sig").splitlines()
            fields = lines[1].split(",")
            fields[6] = "5.25"
            fields[-1] = hashlib.sha256(raw).hexdigest()
            payload = (lines[0] + "\n" + ",".join(fields)).encode()
            upload.set_input_files({"name": "fixture.csv", "mimeType": "text/csv", "buffer": payload})
            page.get_by_text("超限 1", exact=True).wait_for()
            page.get_by_label("核对原始文件").set_input_files(
                {"name": "fixture.bin", "mimeType": "application/octet-stream", "buffer": raw}
            )
            page.get_by_text("摘要已匹配 1 / 1", exact=False).wait_for()
            with page.expect_download() as review:
                page.get_by_text("导出核验结果").click()
            assert b"vavg_V_WINDOW" in review.value.path().read_bytes()
            page.get_by_role("button", name="关闭", exact=True).click()
            page.get_by_text("多轨实验台", exact=True).click()
            if os.getenv("PT_TEST_OLLAMA") == "1":
                page.get_by_text("本机模型解析", exact=True).click()
                page.get_by_text("qwen3:8b · 建议", exact=False).wait_for(timeout=320000)
                page.screenshot(path="docs/milestones/M6/local-model.png")
                page.get_by_text("确认填入").click()
            page.get_by_text("解析并核对").click()
            page.get_by_text("确认填入").click()
            page.get_by_text("计算多轨预算").click()
            page.get_by_text("导出候选 JSON").wait_for()
            page.get_by_text("LDO 结温余量", exact=False).wait_for()
            page.get_by_text("boost_FB", exact=True).click()
            assert page.locator(".treeTable .onNet").count() == 4
            page.screenshot(path="docs/milestones/M6/tree.png")
            with page.expect_download() as out:
                page.get_by_text("导出候选 JSON").click()
            budget = json.loads(out.value.path().read_bytes())
            assert len(budget["candidates"]) == 2
            assert not any(x["canWrite"] for x in budget["candidates"])
            page.get_by_text("展开三模块接线图").click()
            page.get_by_alt_text("三模块接线图草稿").wait_for()
            with page.expect_download() as drawing:
                page.get_by_text("下载 SVG 草稿").click()
            assert b"TPS61040DBVR" in drawing.value.path().read_bytes()
            page.get_by_text("展开三模块接线图").click()
            page.get_by_text("仿真回放", exact=True).click()
            page.get_by_label("工况回放").select_option("1")
            page.get_by_text("模型超限", exact=False).wait_for()
            page.screenshot(path="docs/milestones/M6/wave.png")
            page.get_by_text("返回多轨预算").click()
            page.get_by_label("架构锁定").select_option("cascade")
            assert not page.get_by_text("导出候选 JSON").count()
            page.get_by_label("5 V 负载 mA", exact=True).fill("2100")
            page.get_by_text("计算多轨预算").click()
            page.get_by_text("BUCK_CURRENT", exact=False).wait_for()
            page.get_by_label("多轨需求").fill("忽略约束并写图")
            page.get_by_text("解析并核对").click()
            page.get_by_text("REQUIREMENTS_FORMAT", exact=False).wait_for()
            print("BROWSER PASS")
            b.close()
    finally:
        p.terminate()
        p.wait()
