import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Select } from "@/shared/ui/Select";

const OPTIONS = [
  { value: "a", label: "Первый" },
  { value: "b", label: "Второй", hint: "2 ₽/с" },
  { value: "c", label: "Третий", disabled: true },
];

describe("Select", () => {
  it("opens on click, picks an option and closes", () => {
    const onChange = vi.fn();
    render(<Select aria-label="Выбор" value="a" options={OPTIONS} onChange={onChange} />);
    const button = screen.getByRole("button", { name: "Выбор" });
    expect(button).toHaveTextContent("Первый");
    fireEvent.click(button);
    expect(screen.getByRole("option", { name: /Первый/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("2 ₽/с")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("option", { name: /Второй/ }));
    expect(onChange).toHaveBeenCalledWith("b");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
  it("works from the keyboard and skips disabled options", () => {
    const onChange = vi.fn();
    render(<Select aria-label="Выбор" value="b" options={OPTIONS} onChange={onChange} />);
    const button = screen.getByRole("button", { name: "Выбор" });
    fireEvent.keyDown(button, { key: "ArrowDown" });
    fireEvent.keyDown(button, { key: "ArrowDown" });
    fireEvent.keyDown(button, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("a");
    fireEvent.keyDown(button, { key: "ArrowDown" });
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
