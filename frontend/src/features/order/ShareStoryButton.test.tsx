import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ShareStoryButton } from "@/features/order/ShareStoryButton";
import * as storyCard from "@/features/order/story-card";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ShareStoryButton", () => {
  it("вызывает системное меню Поделиться, когда браузер поддерживает canShare(files)", async () => {
    const fakeBlob = new Blob(["png"], { type: "image/png" });
    vi.spyOn(storyCard, "renderStoryCard").mockResolvedValue(fakeBlob);

    const share = vi.fn().mockResolvedValue(undefined);
    const canShare = vi.fn().mockReturnValue(true);
    Object.defineProperty(navigator, "canShare", { value: canShare, configurable: true });
    Object.defineProperty(navigator, "share", { value: share, configurable: true });

    render(
      <ShareStoryButton
        images={["/api/photos/p1/free-preview/image"]}
        faceShapeName="Овал"
        colorTypeName="Светлая весна"
        palette={[{ name: "Персиковый", hex: "#f4b99d" }]}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Поделиться в сторис/ }));

    await waitFor(() => expect(share).toHaveBeenCalledTimes(1));
    expect(canShare).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("Карточка 9:16 готова");
  });

  it("скачивает PNG напрямую, если Web Share Files недоступен", async () => {
    const fakeBlob = new Blob(["png"], { type: "image/png" });
    vi.spyOn(storyCard, "renderStoryCard").mockResolvedValue(fakeBlob);

    Object.defineProperty(navigator, "canShare", { value: undefined, configurable: true });
    Object.defineProperty(navigator, "share", { value: undefined, configurable: true });

    const createObjectURL = vi.fn().mockReturnValue("blob:story");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(
      <ShareStoryButton
        images={["/api/photos/p1/free-preview/image"]}
        faceShapeName="Овал"
        colorTypeName="Светлая весна"
        palette={[{ name: "Персиковый", hex: "#f4b99d" }]}
        label="Карточка 9:16 для сторис"
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Карточка 9:16 для сторис/ }));

    await waitFor(() => expect(clickSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("status")).toHaveTextContent("Карточка 9:16 сохранена");
  });
});
