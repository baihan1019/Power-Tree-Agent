import {TreeLab} from "./TreeLab";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Group, Panel, Separator } from "react-resizable-panels";
import {
  Workflow,
  PanelLeft,
  PanelRight,
  Save,
  Plus,
  LayoutGrid,
  Lock,
  ChevronDown,
  CheckCircle2,
} from "lucide-react";
import { Dialog } from "radix-ui";
import sample from "../../../examples/tb2.json";
import "./style.css";
import {Inspector} from "./Inspector";
import type { components } from "./generated/api";
type Draft = components["schemas"]["FormDraft"];
type Project = { id: string; name: string; revision: number };
const initial = ["", "", "", "", ""];
const labels = ["最低输入", "标称输入", "最高输入", "目标电压", "连续电流"];
const paths = [
  "/source/voltage/min",
  "/source/voltage/nominal",
  "/source/voltage/max",
  "/loads/0/voltage",
  "/loads/0/continuous",
];
const units = ["V", "V", "V", "V", "A"];
async function api(
  url: string,
  body?: unknown,
  head: Record<string, string> = {},
) {
  const token = body
    ? (await (await fetch("/api/v1/session")).json()).token
    : "";
  const r = await fetch(
    "/api/v1/projects" + url,
    body
      ? {
          method: url ? "PUT" : "POST",
          body: JSON.stringify(body),
          headers: {
            "content-type": "application/json",
            "idempotency-key": crypto.randomUUID(),
            "x-pt-token": token,
            ...head,
          },
        }
      : {},
  );
  if (r.status === 204) return null;
  const v = await r.json();
  if (!r.ok) throw Error(v.message);
  return v;
}
function App() {
  const [list, setList] = useState<Project[]>([]),
    [project, setProject] = useState<Project>(),
    [values, set] = useState(initial),
    [rev, setRev] = useState(0);
  const [name, title] = useState(""),
    [msg, status] = useState("未载入项目"),
    [demo, example] = useState(false),
    [open, modal] = useState(false),
    [selected, select] = useState(1);
  const [left, L] = useState(localStorage.ptLeft !== "false"),
    [right, R] = useState(localStorage.ptRight !== "false"),
    [bottom, B] = useState(localStorage.ptBottom !== "false"),
    [busy, lock] = useState(false);
  const [dirty, edit] = useState(false);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  useEffect(() => {
    localStorage.ptLeft = left;
    localStorage.ptRight = right;
    localStorage.ptBottom = bottom;
  }, [left, right, bottom]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === "s") {
        e.preventDefault();
        if (!busy) save();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function run(f: () => Promise<void>) {
    lock(true);
    f()
      .catch((e) => status("操作失败 · " + e.message))
      .finally(() => lock(false));
  }
  useEffect(() => {
    run(async () => setList((await api("")).items));
  }, []);
  function discard() {
    return !dirty || confirm("放弃未保存的草稿？");
  }
  async function load(p: Project) {
    const d: Draft | null = await api("/" + p.id + "/draft");
    setProject(p);
    setRev(d?.draftRev ?? 0);
    set(
      paths.map(
        (path) =>
          d?.fields.find((v: { path: string }) => v.path === path)?.raw ?? "",
      ),
    );
    example(false);
    edit(false);
    status("已打开 · 本地工程");
  }
  function save() {
    if (!project) return;
    run(async () => {
      const d: Draft = await api(
        "/" + project.id + "/draft",
        {
          baseRevision: project.revision,
          draftRev: rev || 1,
          fields: paths.map((path, i) => ({
            path,
            unit: units[i],
            raw: values[i] || null,
          })),
          notes: null,
        },
        rev ? { "If-Match": '"d' + rev + '"' } : { "If-None-Match": "*" },
      );
      setRev(d.draftRev);
      edit(false);
      status("草稿已保存 · D" + d.draftRev);
    });
  }
  const errors = values.map((v, i) =>
    !v
      ? "待填写"
      : !/^\d+(\.\d+)?$/.test(v) || Number(v) <= 0
        ? "请输入正数"
        : i < 3 && i > 0 && Number(values[i - 1]) > Number(v)
          ? "电压顺序错误"
          : "",
  );
  const stage = demo || project ? "BUCK" : "待规划";
  const rail = values[3] || "—";
  return (
    <>
      <header>
        <Workflow color="var(--pt-brand-primary)" />
        <strong>POWER TREE</strong>
        <select
          aria-label="打开工程"
          disabled={busy}
          value={project?.id ?? ""}
          onChange={(e) => {
            const p = list.find((x) => x.id === e.target.value);
            if (p && discard()) run(() => load(p));
          }}
        >
          <option value="" disabled>
            {demo ? "示例 · TB2" : "打开工程"}
          </option>
          {list.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </select>
        <button title="新建工程" onClick={() => modal(true)}>
          <Plus size={17} />
          新建
        </button>
        <span className="spacer" />
        <button aria-label="需求栏" onClick={() => L(!left)}>
          <PanelLeft size={17} />
        </button>
        <button aria-label="检查器" onClick={() => R(!right)}>
          <PanelRight size={17} />
        </button>
        <TreeLab />
        <button className="primary" disabled={!project || busy} onClick={save}>
          <Save size={16} />
          保存草稿{dirty ? " *" : ""}
        </button>
      </header>
      <Dialog.Root open={open} onOpenChange={modal}>
        <Dialog.Portal>
          <Dialog.Overlay className="overlay" />
          <Dialog.Content className="dialog">
            <Dialog.Title>新建设计</Dialog.Title>
            <Dialog.Description>新工程保存在这台电脑上。</Dialog.Description>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (name.trim() && discard())
                  run(async () => {
                    const p = await api("", { name: name.trim() });
                    setList([p, ...list]);
                    await load(p);
                    title("");
                    modal(false);
                  });
              }}
            >
              <input
                aria-label="工程名称"
                maxLength={100}
                value={name}
                placeholder="工程名称"
                onChange={(e) => title(e.target.value)}
              />
              <button className="primary" disabled={!name.trim() || busy}>
                创建工程
              </button>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      <Group
        orientation="vertical"
        defaultLayout={
          bottom && localStorage.ptRows
            ? JSON.parse(localStorage.ptRows)
            : undefined
        }
        onLayoutChanged={(v) => {
          if (bottom) localStorage.ptRows = JSON.stringify(v);
        }}
      >
        <Panel id="workspace" minSize={240}>
          <Group
            orientation="horizontal"
            defaultLayout={
              left && right && localStorage.ptLayout
                ? JSON.parse(localStorage.ptLayout)
                : undefined
            }
            onLayoutChanged={(v) => {
              if (left && right) localStorage.ptLayout = JSON.stringify(v);
            }}
          >
            {left && (
              <Panel id="left" defaultSize={260} minSize={220} maxSize={360}>
                <aside>
                  <h3>设计需求</h3>
                  <h4>直流输入</h4>
                  {labels.map((label, i) => (
                    <React.Fragment key={label}>
                      {i === 3 && <h4>负载 01</h4>}
                      <label>
                        {label}
                        <input
                          inputMode="decimal"
                          value={values[i]}
                          placeholder="—"
                          disabled={busy || !project}
                          onChange={(e) => {
                            set(
                              values.map((v, j) =>
                                i === j ? e.target.value : v,
                              ),
                            );
                            edit(true);
                          }}
                        />
                        {units[i]}
                      </label>
                      {values[i] && errors[i] && <small>{errors[i]}</small>}
                    </React.Fragment>
                  ))}
                  <p>
                    {demo ? "只读示例 · 未经工程验证" : "M6 · 单路需求草稿"}
                  </p>
                </aside>
              </Panel>
            )}
            {left && <Separator />}
            <Panel id="center" minSize={250}>
              <main>
                <h3>
                  <LayoutGrid size={16} />
                  电源树
                  <span className="spacer" />
                  <small>{demo ? "TB2 · 未验证" : "需求预览"}</small>
                </h3>
                <section>
                  {!project && !demo ? (
                    <div className="welcome">
                      <Workflow size={46} color="var(--pt-action-primary)" />
                      <h2>规划第一条电源轨</h2>
                      <p>建立本地工程，记录输入范围和负载需求。</p>
                      <button className="primary" onClick={() => modal(true)}>
                        新建设计
                      </button>{" "}
                      <button
                        onClick={() => {
                          if (!discard()) return;
                          example(true);
                          edit(false);
                          set(["9", "12", "16", "5", "0.8"]);
                          status("示例 · 未经工程验证");
                        }}
                      >
                        载入示例
                      </button>
                    </div>
                  ) : (
                    <div className="tree">
                      {[
                        ["DC IN", (values[1] || "—") + " V"],
                        [stage, rail + " V"],
                        ["LOAD", (values[4] || "—") + " A"],
                      ].map(([tag, val], i) => (
                        <button
                          key={i}
                          aria-pressed={selected === i}
                          onClick={() => {
                            select(i);
                            R(true);
                          }}
                        >
                          <b>{tag}</b>
                          <strong>{val}</strong>
                        </button>
                      ))}
                    </div>
                  )}
                </section>
              </main>
            </Panel>
            {right && <Separator />}
            {right && (
              <Panel id="right" defaultSize={340} minSize={300} maxSize={480}>
                <aside>
                  <h3>参数检查器</h3>
                  <h4>{["直流输入", stage, "负载 01"][selected]}</h4>
                  <p>
                    {demo
                      ? sample.tree.nodes[selected * 2].label + " · 示例"
                      : "本地需求 · 只读预览"}
                  </p>
                  {selected===1 && (demo||project) ? <Inspector key={JSON.stringify([values,project?.id,demo])} values={values} demo={demo} disabled={busy||errors.some(Boolean)}/> : <dl className="details">
                    {(selected === 0
                      ? [0, 1, 2]
                      : selected === 1
                        ? [1, 3]
                        : [3, 4]
                    ).map((i) => (
                      <div key={i}>
                        <dt>{labels[i]}</dt>
                        <dd>{values[i] ? values[i] + " " + units[i] : "—"}</dd>
                      </div>
                    ))}
                  </dl>}
                  <p>
                    <Lock size={14} /> EDA 写入已锁定
                  </p>
                  <p>离线候选只读复算，禁止采购和落图。</p>
                </aside>
              </Panel>
            )}
          </Group>
        </Panel>
        {bottom && <Separator />}
        {bottom && (
          <Panel id="bottom" defaultSize={260} minSize={160} maxSize={480}>
            <aside>
              <h3>
                需求检查
                <span className="spacer" />
                <button aria-label="收起检查" onClick={() => B(false)}>
                  <ChevronDown size={16} />
                </button>
              </h3>
              {errors.map((v, i) => (
                <div className="row" key={i}>
                  {labels[i]}
                  <span>
                    {v || (
                      <>
                        <CheckCircle2 size={14} /> 已填写
                      </>
                    )}
                  </span>
                </div>
              ))}
            </aside>
          </Panel>
        )}
      </Group>
      <footer role="status">
        <span>{msg}</span>
        <span className="spacer" />
        {!bottom && <button onClick={() => B(true)}>展开检查</button>}
        M6　/　本地草稿
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
