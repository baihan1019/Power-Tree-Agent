import { test, expect } from "vitest";
import example from "../../../examples/tb2.json";
test("示例中的端口都有对应节点", () => {
  const ids = example.tree.nodes.map((n) => n.id);
  for (const e of example.tree.edges) {
    expect(ids).toContain(e.from.nodeId);
    expect(ids).toContain(e.to.nodeId);
  }
});
