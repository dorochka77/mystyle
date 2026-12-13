import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import faceSketch from "./face-sketch.json";
import { Care, Makeup } from "./StyleBlocks";

const SHAPES = ["oval", "round", "square", "heart", "diamond", "oblong"];
const makeup = {
  goal: "Цель",
  shades: [
    { id: "base", name: "Тон", colors: [{ name: "Беж", hex: "#F3D5BE" }] },
    { id: "blush", name: "Румяна", colors: [{ name: "Персик", hex: "#F28B82" }] },
  ],
  placement: [{ name: "Брови", text: "Дуга" }],
  looks: [],
};
const care = { goal: "g", steps: [{ id: "a", name: "Шаг", note: "n" }], placement: [], routines: [] };

const draw = (shape: string) => {
  const { container } = render(<Makeup makeup={makeup} faceShape={{ id: shape, name: shape }} />);
  const svg = container.querySelector("svg")!;
  return {
    outline: svg.querySelector("path")?.getAttribute("d"),
    zones: [...svg.querySelectorAll("ellipse")].map((e) => e.outerHTML).join(""),
    brows: [...svg.querySelectorAll("path")].map((p) => p.getAttribute("d")).join(""),
  };
};

describe("схема лица в макияже и уходе", () => {
  it("лицо одно и то же для всех форм, а зоны у каждой формы свои", () => {
    const all = SHAPES.map(draw);
    expect(new Set(all.map((d) => d.outline)).size).toBe(1);
    expect(all[0]!.outline).toBe(faceSketch.face.outline);
    expect(new Set(all.map((d) => d.zones + d.brows)).size).toBe(SHAPES.length);
  });

  it("неизвестная форма рисуется как овал", () => {
    expect(draw("nope")).toEqual(draw("oval"));
  });

  it("уход за лицом рисует то же лицо при любой форме", () => {
    const outlines = SHAPES.map((shape) => {
      const { container } = render(<Care care={care} faceShape={{ id: shape, name: shape }} />);
      return [...container.querySelectorAll("svg path")].map((p) => p.getAttribute("d")).join("");
    });
    expect(new Set(outlines).size).toBe(1);
  });
});

describe("карта макияжа на образе", () => {
  it("показывает фото с картой, а если оно не загрузилось, снова схему лица", () => {
    const { container } = render(
      <Makeup makeup={makeup} faceShape={{ id: "oval", name: "Овал" }} mapSrc="/api/map.jpg" />,
    );
    const img = container.querySelector('img[alt="Карта макияжа на вашем образе"]')!;
    expect(img.getAttribute("src")).toBe("/api/map.jpg");
    expect(container.querySelector("svg")).toBeNull();
    fireEvent.error(img);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("без карты рисует схему лица", () => {
    const { container } = render(<Makeup makeup={makeup} faceShape={{ id: "oval", name: "Овал" }} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });
});
