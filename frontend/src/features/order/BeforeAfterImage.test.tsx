import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BeforeAfterImage } from "@/features/order/BeforeAfterImage";

describe("BeforeAfterImage", () => {
  it("показывает оба фото, двигается с клавиатуры и переключается кнопкой До / После", () => {
    render(
      <BeforeAfterImage
        beforeSrc="/before.jpg"
        afterSrc="/after.jpg"
        afterAlt="Образ после"
      />,
    );

    const slider = screen.getByRole("slider", { name: "Сравнение до и после" });
    expect(slider).toHaveAttribute("aria-valuenow", "50");
    expect(screen.getByAltText("Образ после")).toHaveAttribute("src", "/after.jpg");
    expect(screen.getByAltText("Исходное фото до разбора")).toHaveAttribute("src", "/before.jpg");

    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(slider).toHaveAttribute("aria-valuenow", "60");

    fireEvent.keyDown(slider, { key: "Home" });
    expect(slider).toHaveAttribute("aria-valuenow", "0");

    const toggle = screen.getByRole("button", { name: "Показать фото до" });
    fireEvent.click(toggle);
    expect(slider).toHaveAttribute("aria-valuenow", "100");
    expect(screen.getByRole("button", { name: "Показать образ после" })).toBeInTheDocument();
  });
});
