import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { DataTable } from "@/features/admin/DataTable";

it("keeps the horizontal table region keyboard-focusable instead of trapping narrow screens", () => {
  render(<DataTable rows={[{ id: "one" }]} rowKey={(row) => row.id} empty="Пусто" columns={[{ key: "id", label: "Номер заказа", cell: (row) => row.id }]} />);
  const region = screen.getByRole("region", { name: "Таблица с горизонтальной прокруткой" });
  expect(region).toHaveClass("overflow-x-auto");
  region.focus();
  expect(region).toHaveFocus();
  expect(screen.getByRole("columnheader", { name: "Номер заказа" })).toBeInTheDocument();
});
