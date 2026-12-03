import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { FileUpload } from "@/shared/ui/FileUpload";

it("shows Russian text while retaining a labelled, keyboard-focusable native picker", () => {
  const { container } = render(<FileUpload label="Выбрать фото" context="Материалы" accept="image/jpeg" onFiles={vi.fn()} />);
  const picker = screen.getByLabelText("Выбрать фото: Материалы") as HTMLInputElement;
  expect(picker).toHaveAttribute("type", "file");
  expect(picker).toHaveClass("sr-only");
  expect(picker.hidden).toBe(false);
  expect(picker).not.toHaveAttribute("aria-hidden");
  expect(picker.tabIndex).toBe(0);
  picker.focus();
  expect(picker).toHaveFocus();
  const click = vi.fn();
  picker.addEventListener("click", click);
  fireEvent.click(screen.getByText("Выбрать фото"));
  expect(click).toHaveBeenCalledTimes(1);
  expect(container).not.toHaveTextContent(/Choose Files|No file chosen/);
});

it("forwards disabled/error descriptions and refuses disabled file events", () => {
  const onFiles = vi.fn();
  render(<><p id="problem">Ошибка</p><FileUpload label="Загрузить обложку" accept="image/jpeg" disabled invalid describedBy="problem" onFiles={onFiles} /></>);
  const picker = screen.getByLabelText("Загрузить обложку");
  expect(picker).toBeDisabled();
  expect(picker).toHaveAttribute("aria-invalid", "true");
  expect(picker).toHaveAccessibleDescription("Ошибка");
  fireEvent.change(picker, { target: { files: [new File(["a"], "a.jpg")] } });
  expect(onFiles).not.toHaveBeenCalled();
});

it("preserves multiple selection and same-file retry, with cancellation a no-op", () => {
  const onFiles = vi.fn();
  render(<FileUpload label="Выбрать фото" accept="image/jpeg,image/png" multiple onFiles={onFiles} />);
  const picker = screen.getByLabelText("Выбрать фото");
  const files = [new File(["a"], "a.jpg"), new File(["b"], "b.png")];
  expect(picker).toHaveAttribute("multiple");
  expect(picker).toHaveAttribute("accept", "image/jpeg,image/png");
  fireEvent.change(picker, { target: { files } });
  fireEvent.change(picker, { target: { files } });
  fireEvent.change(picker, { target: { files: [] } });
  expect(onFiles.mock.calls).toEqual([[files], [files]]);
  expect(picker).toHaveValue("");
});
