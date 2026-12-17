import { describe, expect, it } from "vitest";

import { formatarMoeda } from "./formatar-moeda";

describe("formatarMoeda", () => {
  it("formata valores em reais a partir de centavos", () => {
    expect(formatarMoeda(12990)).toBe("R$ 129,90");
  });

  it("respeita a moeda informada", () => {
    expect(formatarMoeda(1000, "USD")).toContain("10,00");
  });

  it("formata valor zero", () => {
    expect(formatarMoeda(0)).toBe("R$ 0,00");
  });
});
