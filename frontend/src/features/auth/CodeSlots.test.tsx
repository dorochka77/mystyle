import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CodeSlots } from "@/features/auth/CodeSlots";

it("shows typed digits in six slots and keeps only digits from a paste", () => {
  const onChange = vi.fn();
  const { container, rerender } = render(
    <>
      <label htmlFor="c">Код</label>
      <CodeSlots id="c" value="" onChange={onChange} />
    </>,
  );
  const input = screen.getByLabelText("Код");
  expect(input).toHaveAttribute("autocomplete", "one-time-code");
  fireEvent.change(input, { target: { value: "36 9-124 7" } });
  expect(onChange).toHaveBeenLastCalledWith("369124");
  rerender(
    <>
      <label htmlFor="c">Код</label>
      <CodeSlots id="c" value="369" onChange={onChange} />
    </>,
  );
  const slots = container.querySelectorAll("[aria-hidden]");
  expect(slots).toHaveLength(6);
  expect([...slots].map((s) => s.textContent).join("")).toBe("369");
});

it("вставка кода из письма с ячейками: все шесть цифр, без обрезки", () => {
  const onChange = vi.fn();
  render(
    <>
      <label htmlFor="c">Код</label>
      <CodeSlots id="c" value="" onChange={onChange} />
    </>,
  );
  const input = screen.getByLabelText("Код");
  expect(input).not.toHaveAttribute("maxlength");
  fireEvent.paste(input, { clipboardData: { getData: () => "4\t8\t1\n5\t9\t2" } });
  expect(onChange).toHaveBeenLastCalledWith("481592");
  fireEvent.paste(input, { clipboardData: { getData: () => "Код входа: 730146" } });
  expect(onChange).toHaveBeenLastCalledWith("730146");
});
