import { useState } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PhotoFieldInput } from "@/features/order/PhotoFieldInput";
import { uploadPhoto } from "@/features/order/photos";
vi.mock("@/features/order/photos", async (original) => ({
  ...(await original<typeof import("@/features/order/photos")>()),
  uploadPhoto: vi.fn(),
}));
afterEach(() => vi.resetAllMocks());
const field = {
  type: "photo" as const,
  key: "sources",
  label: "Материалы",
  count: 2,
};
const image = new File(["a"], "a.jpg", { type: "image/jpeg" });
it("partial upload failure keeps accepted sources and permits replacing only the failed one", async () => {
  const busy = vi.fn();
  vi.mocked(uploadPhoto)
    .mockResolvedValueOnce({
      ok: true,
      photo: { id: "first", status: "checked", width: 800, height: 600, crop: null },
    })
    .mockResolvedValueOnce({ ok: false, message: "Ошибка загрузки" });
  function Form() {
    const [ids, setIds] = useState<string[]>([]);
    return (
      <PhotoFieldInput
        field={field}
        value={ids}
        onChange={setIds}
        onBusy={busy}
      />
    );
  }
  render(<Form />);
  fireEvent.change(screen.getByLabelText("Выбрать фото: Материалы"), {
    target: { files: [image, image] },
  });
  expect(await screen.findByRole("alert")).toHaveTextContent("Ошибка загрузки");
  expect(screen.getByAltText("Материалы, фото 1")).toHaveAttribute(
    "src",
    "/api/photos/first/image",
  );
  expect(busy.mock.calls).toEqual([[true], [false]]);
  expect(screen.getByLabelText("Выбрать фото: Материалы")).toBeEnabled();
  vi.mocked(uploadPhoto).mockResolvedValueOnce({
    ok: true,
    photo: { id: "retry", status: "checked", width: 800, height: 600, crop: null },
  });
  fireEvent.change(screen.getByLabelText("Выбрать фото: Материалы"), {
    target: { files: [image] },
  });
  await screen.findByAltText("Материалы, фото 2");
  expect(uploadPhoto).toHaveBeenCalledTimes(3);
  await waitFor(() =>
    expect(screen.getByLabelText("Выбрать фото: Материалы")).toBeDisabled(),
  );
});
it("excess count is rejected before upload, not truncated", () => {
  render(<PhotoFieldInput field={field} value={[]} onChange={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Выбрать фото: Материалы"), {
    target: { files: [image, image, image] },
  });
  expect(screen.getByRole("alert")).toHaveTextContent("2 фото");
  expect(uploadPhoto).not.toHaveBeenCalled();
});

it("explains photo order without model terminology and associates validation with the picker", () => {
  render(<PhotoFieldInput field={field} value={[]} onChange={vi.fn()} />);
  const picker = screen.getByLabelText("Выбрать фото: Материалы");
  expect(screen.getByRole("status")).toHaveTextContent("0 / 2 фото");
  expect(picker).toHaveAccessibleDescription(/Фото будут использованы по порядку номеров/);
  expect(screen.queryByText(/входов модели/)).not.toBeInTheDocument();
  fireEvent.change(picker, { target: { files: [new File(["a"], "a.gif", { type: "image/gif" })] } });
  expect(picker).toHaveAttribute("aria-invalid", "true");
  expect(picker).toHaveAccessibleDescription(/JPG, PNG, WEBP и HEIC/);
  expect(uploadPhoto).not.toHaveBeenCalled();
});

it("preserves source order, boundary buttons, removal and the live counter", () => {
  function Form() {
    const [ids, setIds] = useState(["first", "second"]);
    return <PhotoFieldInput field={field} value={ids} onChange={setIds} />;
  }
  render(<Form />);
  expect(screen.getByLabelText("Поднять фото 1 Материалы")).toBeDisabled();
  expect(screen.getByLabelText("Опустить фото 2 Материалы")).toBeDisabled();
  fireEvent.click(screen.getByLabelText("Поднять фото 2 Материалы"));
  expect(screen.getByAltText("Материалы, фото 1")).toHaveAttribute("src", "/api/photos/second/image");
  fireEvent.click(screen.getByLabelText("Удалить фото 1 Материалы"));
  expect(screen.getByAltText("Материалы, фото 1")).toHaveAttribute("src", "/api/photos/first/image");
  expect(screen.getByRole("status")).toHaveTextContent("1 / 2 фото");
  expect(screen.getByLabelText("Выбрать фото: Материалы")).toBeEnabled();
});

it("blocks the picker/reorder/removal during upload and releases them on failure", async () => {
  let complete!: (result: Awaited<ReturnType<typeof uploadPhoto>>) => void;
  vi.mocked(uploadPhoto).mockReturnValue(new Promise((resolve) => { complete = resolve; }));
  render(<PhotoFieldInput field={field} value={["first"]} onChange={vi.fn()} />);
  const picker = screen.getByLabelText("Выбрать фото: Материалы");
  fireEvent.change(picker, { target: { files: [image] } });
  expect(picker).toBeDisabled();
  expect(screen.getByLabelText("Удалить фото 1 Материалы")).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent("Загружаем");
  await act(async () => complete({ ok: false, message: "Нет связи" }));
  expect(picker).toBeEnabled();
  expect(picker).toHaveAccessibleDescription(/Нет связи/);
});

it("single-photo fields do not show irrelevant ordering instructions or enable multiple", () => {
  render(<PhotoFieldInput field={{ ...field, count: 1 }} value={[]} onChange={vi.fn()} />);
  expect(screen.getByLabelText("Выбрать фото: Материалы")).not.toHaveAttribute("multiple");
  expect(screen.queryByText(/Меняйте порядок/)).not.toBeInTheDocument();
});

it("фото, которое принял сервер, браузер больше не перепроверяет и принимает", async () => {
  const onChange = vi.fn();
  vi.mocked(uploadPhoto).mockResolvedValueOnce({
    ok: true,
    photo: { id: "face", status: "checked", width: 800, height: 600, crop: null },
  });
  render(<PhotoFieldInput field={field} value={[]} onChange={onChange} />);
  fireEvent.change(screen.getByLabelText("Выбрать фото: Материалы"), {
    target: { files: [image] },
  });
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(["face"]));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("при проверке одного фото остаётся только пилюля с живой фразой, без надписи «Проверяем лицо…»", async () => {
  let complete!: (result: Awaited<ReturnType<typeof uploadPhoto>>) => void;
  vi.mocked(uploadPhoto).mockReturnValue(new Promise((resolve) => { complete = resolve; }));
  render(<PhotoFieldInput field={{ ...field, count: 1 }} value={[]} onChange={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Выбрать фото: Материалы"), { target: { files: [image] } });
  const phrase = await screen.findByText(/Смотрим освещение|Находим черты|Проверяем чёткость/);
  expect(screen.queryByText("Проверяем лицо…")).not.toBeInTheDocument();
  const overlay = phrase.closest(".absolute");
  expect(overlay?.className).toContain("bg-card");
  expect(overlay?.className).not.toContain("bg-paper/90");
  await act(async () => complete({ ok: true, photo: { id: "face", status: "checked", width: 800, height: 600, crop: null } }));
});
