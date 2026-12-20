// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Sparkline } from "./graficos";

afterEach(cleanup);

describe("Sparkline", () => {
  it("regressão: a ordem dos hooks não muda quando a série passa de 1 para 3 valores", () => {
    const { container, rerender } = render(<Sparkline valores={[1]} />);
    // Saída antecipada: svg vazio, sem viewBox.
    expect(container.querySelector("svg")?.hasAttribute("viewBox")).toBe(false);

    expect(() => rerender(<Sparkline valores={[1, 2, 3]} />)).not.toThrow();
    expect(container.querySelector("svg")?.hasAttribute("viewBox")).toBe(true);
  });

  it("regressão: o useId sobrevive a uma passagem pela saída antecipada (3 → 1 → 3 valores)", () => {
    const { container, rerender } = render(<Sparkline valores={[1, 2, 3]} />);
    const idAntes = container.querySelector("linearGradient")?.id;
    expect(idAntes).toBeTruthy();

    expect(() => rerender(<Sparkline valores={[1]} />)).not.toThrow();
    expect(container.querySelector("svg")?.hasAttribute("viewBox")).toBe(false);
    rerender(<Sparkline valores={[1, 2, 3]} />);

    // Com `useId` depois do return antecipado, o render curto descarta o hook e o
    // retorno aos 3 valores remonta um id novo (o React não lança nesse caso).
    expect(container.querySelector("linearGradient")?.id).toBe(idAntes);
  });
});
